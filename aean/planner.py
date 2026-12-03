"""Inference-time planner: search over futures instead of sampling once.

plan() evaluates each candidate action by rolling the *environment* forward
(env.snapshot/restore) -- in production these rollouts run inside the
learned world model head; here the true env stands in as the perfect-model
ceiling. Score = discounted rewards + value-head terminal estimate.

Also implements: belief emission before acting, escalation when the model
is uncertain or the decision is knife-edge, and the advisor-mode decoder.
"""

import copy
import math
from dataclasses import dataclass, field

import torch

from env.economy import (with_action, N_STATE_FIELDS, BINS_PER_FIELD,
                         valuation_formula)
from env.trace import action_grid

# belief dims 0-3 are trained to track these hidden unknowns (see training/loop.py)
BELIEF_NAMES = ["market_size", "price_sensitivity", "competitor_strength",
                "base_growth"]


def _positive_int(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _nonnegative_int(value, name: str, *, allow_none: bool = False):
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def _finite_number(value, name: str) -> float:
    if (isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f"{name} must be finite")
    return float(value)


def _validate_candidates(candidates):
    if not isinstance(candidates, (list, tuple)) or not candidates:
        raise ValueError("candidates must be a nonempty list")
    normalized = []
    for i, candidate in enumerate(candidates):
        if (not isinstance(candidate, (list, tuple))
                or len(candidate) != 2):
            raise ValueError(f"candidate {i} must be an (action, params) pair")
        action, params = candidate
        if (isinstance(action, bool) or not isinstance(action, int)
                or not 0 <= action < 16):
            raise ValueError(
                f"candidate {i} action must be an integer in [0,16)")
        if not isinstance(params, (list, tuple)) or len(params) > 4:
            raise ValueError(
                f"candidate {i} params must be a list of at most four values")
        clean = []
        for value in params:
            if (isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or not 0 <= value <= 1):
                raise ValueError(
                    f"candidate {i} params must be finite values in [0,1]")
            clean.append(float(value))
        normalized.append((action, clean))
    return normalized


def _validate_obs(obs: torch.Tensor) -> None:
    if (not isinstance(obs, torch.Tensor) or obs.ndim != 2
            or obs.shape[0] < 1 or obs.shape[1] < 1):
        raise ValueError("obs must be a nonempty 2-D tensor")
    if obs.is_floating_point():
        if not torch.isfinite(obs).all():
            raise ValueError("obs contains non-finite values")
    elif (obs.is_complex() or obs.dtype == torch.bool
          or (obs < 0).any()):
        raise ValueError("obs token ids must be nonnegative integers")


def _belief_stats(out):
    try:
        mean = out["belief_mean"][0].tolist()
        var = out["belief_logvar"][0].exp().tolist()
    except (KeyError, TypeError, IndexError, RuntimeError):
        return [], [], False
    finite = (all(isinstance(v, (int, float)) and math.isfinite(v)
                  for v in mean)
              and all(isinstance(v, (int, float)) and math.isfinite(v)
                      for v in var))
    return mean, var, finite


def _uncertainty(out) -> float:
    try:
        return float(out["uncertainty"].item())
    except (KeyError, TypeError, AttributeError, RuntimeError, ValueError):
        return float("nan")


def _finite_tensor(value) -> bool:
    return (isinstance(value, torch.Tensor)
            and torch.isfinite(value).all().item())


def _policy_action(model, state) -> tuple[int, list]:
    try:
        with torch.no_grad():
            out = model(state)
        if not _finite_tensor(out.get("action_logits")):
            raise ValueError("non-finite action_logits")
        action = out["action_logits"].argmax(-1).item()
        params = out["action_params"][0, action].tolist()
        return _validate_candidates([(action, params)])[0]
    except (KeyError, IndexError, RuntimeError, TypeError, ValueError) as exc:
        raise UnmeasurableFutures(
            "model proposed an unmeasurable action") from exc


@dataclass
class PlanResult:
    action_idx: int
    params: list
    scores: list          # per-candidate rollout scores
    belief_mean: list
    belief_var: list
    value: float
    regret_est: float
    uncertainty: float
    escalate: bool
    escalate_reason: str
    # DCA-01 eligibility contract (populated when selection="eligibility_v1")
    status: str = "legacy"          # qualified | deferred | invalid | legacy
    n_visited: int = 0              # candidates with >=1 successful backup
    n_eligible: int = 0             # candidates eligible for selection
    coverage: float = 0.0           # visited / total candidates
    edge_stats: dict = None         # stochastic-semantics accounting
    config_id: str = ""             # versioned planner configuration receipt


@dataclass(frozen=True)
class PlannerConfig:
    """Versioned, immutable planner configuration (DCA-01 Task 1).

    Replaces the mutable puct_plan.coverage_aware shim: planner behavior
    is fully determined by an explicit config object carried into every
    decision receipt. LEGACY_V0 preserves the defective historical
    selection (unvisited-zero-score eligible) for reproduction only;
    it must never be used in a decision path.
    """
    config_id: str
    selection: str = "eligibility_v1"   # eligibility_v1 | legacy
    n_sims: int = 32
    depth: int = 2
    c_puct: float = 1.5
    gamma: float = 0.95
    escalate_uncertainty: float = 1.5
    escalate_margin: float = 0.02
    memo_edges: bool = False
    edge_semantics: str = "deterministic"
    min_coverage: float = 0.0           # below this, result is deferred


PUCT_LEGACY_V0 = PlannerConfig(config_id="puct-legacy-v0-defective",
                               selection="legacy", n_sims=8)
PUCT_ELIGIBILITY_V1 = PlannerConfig(config_id="puct-eligibility-v1",
                                    selection="eligibility_v1", n_sims=32)


def _dev(model) -> torch.device:
    try:
        return next(model.parameters()).device
    except (AttributeError, StopIteration, TypeError):
        return torch.device("cpu")


def plan(model, env, horizon: int = 12, gamma: float = 0.95,
         escalate_uncertainty: float = 1.5,
         escalate_margin: float = 0.02,
         candidates: list | None = None) -> PlanResult:
    """Score every candidate action by rollout; return the argmax plan.

    The environment is restored afterwards -- planning consumes no real
    time. Worst case per call: len(candidates) x horizon env steps.
    """
    if not callable(model):
        raise ValueError("model must be callable")
    for method in ("obs_tokens", "snapshot", "restore", "step"):
        if not callable(getattr(env, method, None)):
            raise ValueError(f"env must provide {method}")
    horizon = _positive_int(horizon, "horizon")
    gamma = _finite_number(gamma, "gamma")
    if not 0.0 <= gamma <= 1.0:
        raise ValueError("gamma must be in [0,1]")
    _finite_number(escalate_uncertainty, "escalate_uncertainty")
    _finite_number(escalate_margin, "escalate_margin")
    cands = _validate_candidates(
        action_grid(env) if candidates is None else candidates)

    obs = env.obs_tokens().to(_dev(model))
    _validate_obs(obs)
    try:
        with torch.no_grad():
            out = model(obs)
    except Exception:
        out = {}
    beliefs_mean, beliefs_var, beliefs_finite = _belief_stats(out)
    uncertainty = _uncertainty(out)

    snap = env.snapshot()
    scores = []
    try:
        for a, p in cands:
            env.restore(copy.deepcopy(snap))
            total, disc, done = 0.0, 1.0, False
            bad = False
            _, r, done, info = env.step(a, list(p))
            total += disc * r
            for _ in range(horizon - 1):
                if done:
                    break
                disc *= gamma
                try:
                    with torch.no_grad():
                        o = model(env.obs_tokens().to(_dev(model)))
                    if (not _finite_tensor(o.get("action_logits"))
                            or not _finite_tensor(o.get("action_params"))):
                        bad = True
                        break
                    na = o["action_logits"].argmax(-1).item()
                    np_ = o["action_params"][0, na].tolist()
                except (KeyError, IndexError, RuntimeError, TypeError,
                        ValueError):
                    bad = True
                    break
                _, r, done, info = env.step(na, np_)
                total += disc * r
            if bad:
                scores.append(float("nan"))
                continue
            # terminal estimate from the value head
            try:
                with torch.no_grad():
                    v_end = model(
                        env.obs_tokens().to(_dev(model)))["value"].item()
            except (KeyError, TypeError, AttributeError, RuntimeError,
                    ValueError):
                v_end = float("nan")
            scores.append(total + (disc * gamma) * v_end
                          if math.isfinite(total) and math.isfinite(v_end)
                          else float("nan"))
    finally:
        env.restore(copy.deepcopy(snap))

    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    best = order[0]
    second = order[1] if len(order) > 1 else order[0]
    margin = scores[best] - scores[second]
    escalate, why = False, ""
    if not beliefs_finite:
        escalate, why = True, "belief statistics non-finite"
    elif not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
        escalate, why = (True, f"uncertainty {uncertainty:.2f} > {escalate_uncertainty}"
                         if math.isfinite(uncertainty) else
                         "uncertainty non-finite")
    elif not math.isfinite(margin) or margin < escalate_margin:
        escalate, why = (True, f"decision margin {margin:.4f} < {escalate_margin}"
                         if math.isfinite(margin) else
                         "decision margin non-finite")

    a, p = cands[best]
    return PlanResult(
        action_idx=a, params=list(p), scores=scores,
        belief_mean=beliefs_mean, belief_var=beliefs_var,
        value=scores[best],
        regret_est=(max(0.0, scores[second] - scores[best])
                    if math.isfinite(scores[best]) and
                    math.isfinite(scores[second]) else float("nan")),
        uncertainty=uncertainty, escalate=escalate, escalate_reason=why)


def act_planned(model, env, **kw) -> dict:
    """plan() -> apply the chosen action to the real env."""
    pr = plan(model, env, **kw)
    if pr.escalate:
        return {"plan": pr, "executed": False,
                "reason": pr.escalate_reason}
    s, r, done, info = env.step(pr.action_idx, list(pr.params))
    return {"plan": pr, "executed": True,
            "reward": r, "done": done, "info": info}


# ================= learned world-model substrate =================
# The honest test of the design: rollouts run inside the model's own
# next-state predictions instead of the true env. Fidelity is bounded by
# Stage-1 world-model quality; the machinery is identical.

def wm_step(model, obs: torch.Tensor, action_idx: int,
            params: list | None = None) -> tuple:
    """One imagined step: [obs | action | params] -> predicted next-state
    tokens, value, dead, predicted reward (learned reward head)."""
    _validate_obs(obs)
    params = _validate_candidates([(action_idx, params or [])])[0][1]
    with torch.no_grad():
        out = model(with_action(obs, action_idx, params))
    if not _finite_tensor(out.get("wm_logits")):
        raise UnmeasurableFutures(
            "non-finite wm_logits — cannot imagine a next state")
    if (not _finite_tensor(out.get("value"))
            or not _finite_tensor(out.get("reward_pred"))):
        raise UnmeasurableFutures(
            "non-finite value/reward — cannot score an imagined state")
    bins = out["wm_logits"][0].argmax(-1)                   # (F,) predicted bins
    nxt = (torch.arange(N_STATE_FIELDS, device=obs.device)
           * BINS_PER_FIELD + bins).unsqueeze(0)            # (1,F) tokens
    dead = (nxt[0, 0] == 0).item()                          # cash field bin 0
    return nxt, out["value"], dead, out["reward_pred"]


# approximate un-binning: field f's bin b decodes to (b+0.5)/BINS * scale
# scales come from the world-state schema -- one source of truth so the
# token layout and its decode can never drift apart
from .worldstate import FIELD_SCHEMA, UnmeasurableFutures
FIELD_SCALES = [scale for _, _, _, scale in FIELD_SCHEMA]


def decode_state(tokens: torch.Tensor) -> dict:
    """Predicted state tokens -> approximate float fields (bin centers).
    Decodes however many field tokens are present -- callers may pass
    shorter inputs than the full field layout."""
    t = tokens[0].tolist()
    return {f: ((t[f] - f * BINS_PER_FIELD) + 0.5) / BINS_PER_FIELD
            * FIELD_SCALES[f]
            for f in range(min(N_STATE_FIELDS, len(t)))}


def imagined_valuation(tokens: torch.Tensor) -> float:
    """White-box imagined reward: the env's valuation formula applied to
    decoded predicted fields. Independent of value-head quality -- an
    honest second opinion next to the learned V. Shared arithmetic with
    EconomyEnv._valuation via valuation_formula."""
    d = decode_state(tokens)
    cash, rev, burn = d[0], d[6], d[7]
    return valuation_formula(
        rev, min(2.0, d[12]), d[1], d[11],
        max(0.0, rev - burn), d[15], cash / max(burn, 1e-3) / 12)


def wm_rollout(model, obs: torch.Tensor, first_action: int,
               params: list, horizon: int, gamma: float,
               reward: str = "value", depth: int | None = None) -> float:
    """Imagine a trajectory: take first_action, then follow the argmax
    policy inside the world model.

    reward="value":  learned return proxy -- change in the value head.
    reward="fields": white-box proxy -- env valuation formula applied to
                     the decoded predicted state each step.
    reward="both":   one rollout, both scores -> (value_score, field_score)
    reward="learned": MuZero-style -- sum of predicted immediate rewards
                     (reward head) + terminal V bootstrap.

    depth: imagined steps before bootstrapping the terminal value head
    and stopping. Measured fidelity at toy scale: the imagined ranking
    correlates with true-env ranking at 1 step (rho ~ +0.18) and
    decorrelates immediately after -- so shallow-depth + bootstrap is
    not a compromise, it is the correct rollout depth under model error.
    """
    _validate_obs(obs)
    params = _validate_candidates([(first_action, params)])[0][1]
    horizon = _positive_int(horizon, "horizon")
    gamma = _finite_number(gamma, "gamma")
    if not 0.0 <= gamma <= 1.0:
        raise ValueError("gamma must be in [0,1]")
    depth = _nonnegative_int(depth, "depth", allow_none=True)
    if reward not in ("value", "fields", "both", "learned"):
        raise ValueError("reward must be value|fields|both|learned")

    def score(t, out=None):
        if reward == "fields":
            try:
                value = imagined_valuation(t)
            except (KeyError, TypeError, AttributeError, RuntimeError,
                    ValueError):
                value = float("nan")
        else:
            try:
                with torch.no_grad():
                    value = model(t)["value"].item()
            except (KeyError, TypeError, AttributeError, RuntimeError,
                    ValueError):
                value = float("nan")
        if not math.isfinite(value):
            raise UnmeasurableFutures(
                "non-finite rollout value — cannot score imagined state")
        return value

    def score_both(t):
        try:
            with torch.no_grad():
                v = model(t)["value"].item()
            fields = imagined_valuation(t)
        except (KeyError, TypeError, AttributeError, RuntimeError,
                ValueError):
            v = fields = float("nan")
        if not math.isfinite(v) or not math.isfinite(fields):
            raise UnmeasurableFutures(
                "non-finite rollout value — cannot score imagined state")
        return v, fields

    if reward == "learned":
        # MuZero-style: accumulate predicted immediate rewards along the
        # imagined trajectory, then bootstrap V at the depth frontier.
        cur, total, disc = obs, 0.0, 1.0
        a, p = first_action, params
        for step_i in range(horizon):
            nxt, _, dead, r_pred = wm_step(model, cur, a, p)
            total += disc * r_pred.item()
            disc *= gamma
            if dead:
                total += disc * -1.0
                break
            if depth is not None and step_i + 1 >= depth:
                with torch.no_grad():
                    boot = model(nxt)["value"].item()
                if not math.isfinite(boot):
                    raise UnmeasurableFutures(
                        "non-finite terminal value — cannot bootstrap")
                total += disc * boot
                break
            a, p = _policy_action(model, nxt)
            cur = nxt
        if not math.isfinite(total):
            raise UnmeasurableFutures(
                "non-finite rollout return — cannot score imagined state")
        return total

    cur = obs
    prev_v = score_both(cur) if reward == "both" else score(cur)
    total, total_f, disc = 0.0, 0.0, 1.0
    nxt, v, dead, _ = wm_step(model, cur, first_action, params)
    for step_i in range(horizon):
        if reward == "both":
            v_next, f_next = score_both(nxt)
            total += disc * (v_next - prev_v[0])
            total_f += disc * (f_next - prev_v[1])
            prev_v = (v_next, f_next)
        else:
            v_next = score(nxt)
            total += disc * (v_next - prev_v)               # imagined delta-val
            prev_v = v_next
        disc *= gamma
        if dead:
            total += disc * -1.0                            # death penalty
            if reward == "both":
                total_f += disc * -1.0
            break
        if depth is not None and step_i + 1 >= depth:
            # depth-limited: bootstrap terminal value at the fidelity
            # frontier instead of compounding model error further
            with torch.no_grad():
                boot = model(nxt)["value"].item()
            field_boot = imagined_valuation(nxt)
            if not math.isfinite(boot) or not math.isfinite(field_boot):
                raise UnmeasurableFutures(
                    "non-finite terminal value — cannot bootstrap")
            total += disc * boot
            if reward == "both":
                total_f += disc * field_boot
            break
        a, ap = _policy_action(model, nxt)
        cur = nxt
        nxt, _, dead, _ = wm_step(model, cur, a, ap)
    if reward == "both":
        if not math.isfinite(total) or not math.isfinite(total_f):
            raise UnmeasurableFutures(
                "non-finite rollout return — cannot score imagined state")
        return total, total_f
    if not math.isfinite(total):
        raise UnmeasurableFutures(
            "non-finite rollout return — cannot score imagined state")
    return total


def mcts_plan(model, env=None, obs: torch.Tensor | None = None,
              iterations: int = 24, horizon: int = 8, gamma: float = 0.95,
              ucb_c: float = 1.4, substrate: str = "worldmodel",
              reward: str = "fields", depth: int | None = 1,
              escalate_uncertainty: float = 1.5,
              escalate_margin: float = 0.02) -> PlanResult:
    """Flat UCB search at the root + rollouts in the chosen substrate.

    substrate="worldmodel": rollouts inside the model's own predictions
      (requires only obs tokens -- usable without any env).
    substrate="env": rollouts in the true env via snapshot/restore
      (the perfect-model ceiling; equivalent to plan()).
    depth: imagined steps before value-head bootstrap (default 1 --
      the measured fidelity frontier at toy scale; raise as the world
      model improves, measure before trusting).
    """
    if not callable(model):
        raise ValueError("model must be callable")
    if obs is None:
        if env is None:
            raise ValueError("mcts_plan needs obs or an env")
        obs = env.obs_tokens()
    obs = obs.to(_dev(model))
    _validate_obs(obs)
    iterations = _positive_int(iterations, "iterations")
    horizon = _positive_int(horizon, "horizon")
    gamma = _finite_number(gamma, "gamma")
    if not 0.0 <= gamma <= 1.0:
        raise ValueError("gamma must be in [0,1]")
    ucb_c = _finite_number(ucb_c, "ucb_c")
    if ucb_c < 0:
        raise ValueError("ucb_c must be nonnegative")
    if substrate not in ("worldmodel", "env"):
        raise ValueError("substrate must be worldmodel|env")
    if substrate == "env" and env is None:
        raise ValueError("env substrate requires an env")
    if substrate == "env":
        for method in ("obs_tokens", "snapshot", "restore", "step"):
            if not callable(getattr(env, method, None)):
                raise ValueError(f"env must provide {method}")
    if reward not in ("value", "fields", "both", "learned"):
        raise ValueError("reward must be value|fields|both|learned")
    depth = _nonnegative_int(depth, "depth", allow_none=True)
    _finite_number(escalate_uncertainty, "escalate_uncertainty")
    _finite_number(escalate_margin, "escalate_margin")
    try:
        with torch.no_grad():
            out = model(obs)
    except Exception:
        out = {}
    beliefs_mean, beliefs_var, beliefs_finite = _belief_stats(out)
    uncertainty = _uncertainty(out)

    cands = _validate_candidates(
        action_grid(env) if env is not None else
        [(a, [0.2] * 4) for a in range(11)])
    n = len(cands)
    scores_sum = [0.0] * n
    visits = [0] * n

    if substrate == "env":
        snap = env.snapshot() if env is not None else None

    def rollout(ci):
        a, p = cands[ci]
        if substrate == "worldmodel":
            try:
                return wm_rollout(model, obs, a, p, horizon, gamma,
                                  reward=reward, depth=depth)
            except UnmeasurableFutures:
                # no measurable rollout exists for this candidate --
                # the NaN score escalates below, never a confident pick
                return float("nan")
        env.restore(copy.deepcopy(snap))
        total, disc, done = 0.0, 1.0, False
        _, r, done, info = env.step(a, list(p))
        total += disc * r
        for _ in range(horizon - 1):
            if done:
                break
            disc *= gamma
            try:
                with torch.no_grad():
                    o = model(env.obs_tokens().to(_dev(model)))
                if (not _finite_tensor(o.get("action_logits"))
                        or not _finite_tensor(o.get("action_params"))):
                    return float("nan")
                na = o["action_logits"].argmax(-1).item()
                _, r, done, info = env.step(
                    na, o["action_params"][0, na].tolist())
                total += disc * r
            except (KeyError, IndexError, RuntimeError, TypeError,
                    ValueError):
                return float("nan")
        try:
            with torch.no_grad():
                v_end = model(
                    env.obs_tokens().to(_dev(model)))["value"].item()
        except (KeyError, TypeError, AttributeError, RuntimeError,
                ValueError):
            v_end = float("nan")
        total += disc * gamma * v_end
        return total if math.isfinite(total) else float("nan")

    # initialize each arm once, then UCB-select
    try:
        for i in range(n):
            scores_sum[i] = rollout(i)
            visits[i] = 1
        for it in range(iterations - n):
            t = sum(visits)
            ucb = [scores_sum[i] / visits[i] +
                   ucb_c * math.sqrt(math.log(t) / visits[i])
                   for i in range(n)]
            i = max(range(n), key=lambda j: ucb[j])
            scores_sum[i] += rollout(i)
            visits[i] += 1
    finally:
        if substrate == "env" and env is not None:
            env.restore(copy.deepcopy(snap))

    scores = [s / v for s, v in zip(scores_sum, visits)]
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    best = order[0]
    second = order[1] if len(order) > 1 else order[0]
    margin = scores[best] - scores[second]
    escalate, why = False, ""
    # Non-finite gate quantities are unmeasurable, not passed: NaN
    # fails every > comparison, which would read as a confident plan.
    if not beliefs_finite:
        escalate, why = True, "belief statistics non-finite"
    elif not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
        escalate, why = (True, f"uncertainty {uncertainty:.2f}"
                         if math.isfinite(uncertainty) else
                         "uncertainty non-finite")
    elif not math.isfinite(margin) or margin < escalate_margin:
        escalate, why = (True, f"margin {margin:.4f}"
                         if math.isfinite(margin) else
                         "margin non-finite")

    a, p = cands[best]
    return PlanResult(
        action_idx=a, params=list(p), scores=scores,
        belief_mean=beliefs_mean, belief_var=beliefs_var,
        value=scores[best],
        regret_est=(max(0.0, scores[second] - scores[best])
                    if math.isfinite(scores[best]) and
                    math.isfinite(scores[second]) else float("nan")),
        uncertainty=uncertainty, escalate=escalate, escalate_reason=why)


def persist_step(model, obs: torch.Tensor, action_idx: int,
                 params: list | None = None,
                 transition=None) -> tuple:
    """wm_step with a deterministic transition: the reward/value heads
    still score the model's imagination, but the next state comes from a
    fitted non-neural transition (identity or ridge), not wm_logits.
    E1: does the neural WM contribute anything beyond its heads?"""
    _validate_obs(obs)
    params = _validate_candidates([(action_idx, params or [])])[0][1]
    if transition is not None and not hasattr(transition, "next_tokens"):
        raise ValueError("transition must provide next_tokens")
    with torch.inference_mode():
        out = model(with_action(obs, action_idx, params))
    if (not _finite_tensor(out.get("value"))
            or not _finite_tensor(out.get("reward_pred"))):
        raise UnmeasurableFutures(
            "non-finite value/reward — cannot score persisted state")
    if transition is None:
        nxt = obs.clone()
    elif obs.is_floating_point() and hasattr(transition, "next_cont"):
        # continuous imagination substrate: recursion carries normalized
        # features at full precision; quantization never enters the loop
        nxt = transition.next_cont(obs, action_idx, params or [0.0] * 4)
    else:
        nxt = transition.next_tokens(obs, action_idx,
                                     params or [0.0] * 4)
    if not isinstance(nxt, torch.Tensor) or nxt.ndim != 2:
        raise UnmeasurableFutures(
            "transition returned malformed next-state tokens")
    if nxt.is_floating_point() and not torch.isfinite(nxt).all():
        raise UnmeasurableFutures(
            "transition returned non-finite next-state values")
    # dead = the LAST frame's cash field. Windowed obs (k*F positions)
    # put the current state at the tail -- reading position 0 would
    # judge life/death from the oldest frame. One boundary for BOTH
    # substrates: "below the smallest cash a token can represent as
    # alive" (token bin 0 = cash/5 < 1/16). Token obs can't tell
    # dead-from-tiny, so rollouts must not either -- otherwise the two
    # obs substrates terminate firms at different cash and imagined
    # trajectories become incomparable.
    last_cash = nxt[0, -N_STATE_FIELDS]
    dead = (last_cash == 0).item() if nxt.dtype == torch.long \
        else (last_cash < 1.0 / BINS_PER_FIELD).item()
    return nxt, out["value"], dead, out["reward_pred"]


def persist_step_unc(model, obs: torch.Tensor, action_idx: int,
                     params: list | None = None,
                     transition=None, unc_weight: float = 1.0) -> tuple:
    """persist_step with uncertainty-penalized edge rewards:
    r_eff = r_pred - unc_weight * unc, where unc is the model's OWN
    reward-error estimate in reward units (trained on realized absolute
    reward error). Principled untuned default unc_weight=1.0: distrust
    each imagined reward by exactly its expected error magnitude.

    Mechanistic justification [MEASURED]: planner exploitation scales
    with search precision/depth precisely because the planner trusts
    imagination where it is least accurate (depth-3 retest: citizens
    collapse with return inflation in fast regimes). The penalty makes
    exploit-seeking trajectories - which wander off the training
    manifold where reward error is highest - cost their expected error.
    """
    nxt, value, dead, r_pred = persist_step(model, obs, action_idx,
                                            params, transition)
    with torch.inference_mode():
        out = model(with_action(obs, action_idx, params or [0.0] * 4))
    unc = out.get("uncertainty")
    if not _finite_tensor(unc):
        raise UnmeasurableFutures(
            "non-finite uncertainty - cannot penalize edge reward")
    return nxt, value, dead, r_pred - unc_weight * unc


def puct_plan(model, obs: torch.Tensor, candidates: list,
              n_sims: int = 32, depth: int = 2, c_puct: float = 1.5,
              gamma: float = 0.95,
              escalate_uncertainty: float = 1.5,
              escalate_margin: float = 0.02,
              step_fn=None, memo_edges: bool = False,
              selection: str = "legacy",
              edge_semantics: str = "deterministic",
              min_coverage: float = 0.0,
              config: PlannerConfig = None) -> PlanResult:
    """AlphaZero/MuZero-style PUCT tree search inside the world model.

    Unlike flat-UCB mcts_plan (arms scored independently at the root),
    this expands a real search tree:
      - edge prior from the policy head (action_logits)
      - edge reward from the learned reward head
      - leaf value bootstrapped from the value head
      - transposition table: identical imagined states share statistics
      - PUCT selection: Q + c * prior * sqrt(N_parent) / (1 + N_child)
    Depth stays shallow -- the fidelity frontier is where imagination is
    informative, not where the tree is tall.
    """
    if config is not None:
        # versioned config is authoritative: scalar kwargs are overridden
        selection = config.selection
        n_sims, depth, c_puct, gamma = (config.n_sims, config.depth,
                                        config.c_puct, config.gamma)
        escalate_uncertainty = config.escalate_uncertainty
        escalate_margin = config.escalate_margin
        memo_edges = config.memo_edges
        edge_semantics = config.edge_semantics
        min_coverage = config.min_coverage
    _validate_obs(obs)
    candidates = _validate_candidates(candidates)
    n_sims = _positive_int(n_sims, "n_sims")
    depth = _positive_int(depth, "depth")
    c_puct = _finite_number(c_puct, "c_puct")
    if c_puct < 0:
        raise ValueError("c_puct must be nonnegative")
    gamma = _finite_number(gamma, "gamma")
    if not 0.0 <= gamma <= 1.0:
        raise ValueError("gamma must be in [0,1]")
    _finite_number(escalate_uncertainty, "escalate_uncertainty")
    _finite_number(escalate_margin, "escalate_margin")
    if not isinstance(memo_edges, bool):
        raise ValueError("memo_edges must be a boolean")
    if step_fn is None:
        step_fn = wm_step
    if not callable(step_fn):
        raise ValueError("step_fn must be callable")
    _stats = {"unique_edges": 0, "cache_hits": 0, "draws": 0,
              "edge_semantics": edge_semantics}
    if edge_semantics not in ("deterministic", "fixed_draw", "monte_carlo"):
        raise ValueError("edge_semantics must be deterministic|fixed_draw|monte_carlo")
    if memo_edges and edge_semantics != "monte_carlo":
        # memoization of edge evaluation: valid without qualification only
        # for deterministic transitions. fixed_draw is an explicit protocol
        # choice: the first stochastic draw is replayed per edge - a single
        # fixed draw stream, NOT independent Monte Carlo samples
        # [independent audit: cached stochastic draws were silently
        # treated as independent evidence]. monte_carlo never memoizes.
        _edge_cache = {}
        _base_step = step_fn

        def step_fn(model, cur, a, params, _base=_base_step,
                    _cache=_edge_cache, _st=_stats):
            key = (tuple(cur[0].tolist()), a, tuple(params or ()))
            if key not in _cache:
                _cache[key] = _base(model, cur, a, params)
                _st["unique_edges"] += 1
                _st["draws"] += 1
            else:
                _st["cache_hits"] += 1
            return _cache[key]
    elif edge_semantics == "monte_carlo":
        _base_step = step_fn

        def step_fn(model, cur, a, params, _base=_base_step, _st=_stats):
            _st["draws"] += 1
            return _base(model, cur, a, params)
    obs = obs.to(_dev(model))
    try:
        with torch.inference_mode():
            root_out = model(obs)
    except Exception:
        root_out = {}
    uncertainty = _uncertainty(root_out)
    belief_mean, belief_var, beliefs_finite = _belief_stats(root_out)
    counts = {a: sum(ca == a for ca, _ in candidates)
              for a, _ in candidates}

    def children(out):
        def unmeasurable():
            return {i: {"N": 0, "W": float("nan"), "prior": 0.0}
                    for i in range(len(candidates))}
        logits = out.get("action_logits")
        if (not isinstance(logits, torch.Tensor) or logits.ndim != 2
                or logits.shape[0] < 1
                or not logits.isfinite().all()):
            return unmeasurable()
        prior = torch.softmax(logits[0], -1)
        if any(a >= prior.shape[0] for a, _ in candidates):
            return unmeasurable()
        weights = [prior[a].item() / counts[a] for a, _ in candidates]
        norm = sum(weights)
        if not math.isfinite(norm) or norm <= 0:
            # unmeasurable policy head — the search cannot price these
            # edges; seed NaN so every score stays unmeasurable and the
            # escalate gate fires instead of picking dict-order-first
            return unmeasurable()
        return {i: {"N": 0, "W": 0.0, "prior": weights[i] / norm}
                for i in range(len(candidates))}

    root = {"N": 0, "children": children(root_out)}
    table = {}                        # token-tuple -> expanded node
    root_measurable = any(
        math.isfinite(edge["W"]) for edge in root["children"].values())

    def expand(o):
        key = tuple(o[0].tolist())
        if key in table:
            return table[key]
        try:
            with torch.inference_mode():
                out = model(o)
            value = out["value"].item()
            node = {"N": 0, "children": children(out), "V": value}
        except Exception:
            node = {"N": 0,
                    "children": {i: {"N": 0, "W": float("nan"),
                                     "prior": 0.0}
                                 for i in range(len(candidates))},
                    "V": float("nan")}
        table[key] = node
        return node

    for _ in range(n_sims if root_measurable else 0):
        node, cur, path = root, obs, []
        for _d in range(depth):
            tot = math.sqrt(max(1, node["N"]))
            choices = [k for k, edge in node["children"].items()
                       if math.isfinite(edge["W"])]
            if not choices:
                leaf = float("nan")
                break
            if selection == "eligibility_v1":
                def _selkey(k, node=node, tot=tot):
                    edge = node["children"][k]
                    q = (edge["W"] / max(1, edge["N"]) +
                         c_puct * edge["prior"] * tot / (1 + edge["N"]))
                    # canonical order-invariant tiebreak: numerically larger
                    # for lexicographically SMALLER (action, params) so max()
                    # prefers them independent of candidate list position
                    ca, cp = candidates[k]
                    cpk = tuple(-float(x) for x in (cp or []))
                    return (q, -ca, cpk)
                i = max(choices, key=_selkey)
            else:
                i = max(choices,
                        key=lambda k: node["children"][k]["W"] /
                                      max(1, node["children"][k]["N"]) +
                                      c_puct * node["children"][k]["prior"] *
                                      tot / (1 + node["children"][k]["N"]))
            a, params = candidates[i]
            try:
                nxt, _, dead, r_pred = step_fn(model, cur, a, params)
                reward_value = r_pred.item()
                if not math.isfinite(reward_value):
                    raise UnmeasurableFutures(
                        "non-finite edge reward — cannot value path")
                path.append((node, i, reward_value))
            except (UnmeasurableFutures, ValueError, RuntimeError):
                node["children"][i]["W"] = float("nan")
                leaf = float("nan")
                break
            if dead:
                leaf = -1.0
                break
            node = expand(nxt)
            cur = nxt
            leaf = node["V"]
        G = leaf
        for node_, i, r_ in reversed(path):
            G = r_ + gamma * G
            ch = node_["children"][i]
            ch["N"] += 1
            ch["W"] += G
            node_["N"] += 1

    visits = {i: root["children"][i]["N"]
              for i in root["children"]}
    _stats["visits"] = dict(visits)
    if selection == "eligibility_v1":
        # DCA-01 corrected contract (independently audited defects PD1/PD3):
        #  - unvisited candidates (zero successful backups) carry no value
        #    estimate: W/max(1,N) manufactures an artificial 0.0 that
        #    outranks genuinely evaluated negative actions [reproduced]
        #  - non-finite evaluations are invalid, never eligible
        #  - ranking tiebreak is canonical (action_idx, normalized params),
        #    NOT list position: resolved decisions are permutation
        #    invariant [order-dependence reproduced by independent review]
        #  - zero eligible candidates -> invalid result, never an
        #    actionable tuple manufactured from nothing
        raw = []
        for i in range(len(candidates)):
            ch = root["children"][i]
            if ch["N"] > 0 and math.isfinite(ch["W"]):
                raw.append(ch["W"] / ch["N"])
            elif ch["N"] > 0:
                raw.append(float("nan"))     # visited but broken eval
            else:
                raw.append(None)             # never evaluated - no estimate
        scores = [(s if s is not None else float("-inf")) for s in raw]
        eligible = [i for i in range(len(candidates))
                    if raw[i] is not None and math.isfinite(raw[i])]
        n_visited = sum(1 for i in range(len(candidates))
                        if root["children"][i]["N"] > 0)

        def canon(i):
            a, p = candidates[i]
            return (a, tuple(round(float(x), 6) for x in (p or [])))

        order = sorted(eligible,
                       key=lambda i: (-scores[i], canon(i)))
        if not order:
            # no successful backups at all: nothing is evaluable
            best = second = 0
            margin = float("nan")
        else:
            best = order[0]
            second = order[1] if len(order) > 1 else order[0]
            margin = scores[best] - scores[second]
    elif getattr(puct_plan, "coverage_aware", False):
        # mutable module state is forbidden as a behavior channel (DCA-01
        # Task 1): use an explicit PlannerConfig instead. The defective
        # historical selection remains available as selection="legacy"
        # for reproduction only.
        raise RuntimeError(
            "puct_plan.coverage_aware shim removed: pass an explicit "
            "PlannerConfig (PUCT_ELIGIBILITY_V1) or selection=")
    else:
        scores = [root["children"][i]["W"] / max(1, root["children"][i]["N"])
                  for i in range(len(candidates))]
        # commit to the best VALUE estimate, not the most-visited arm: visits
        # measure exploration effort, and under PUCT's prior term a dominant
        # arm can be under-visited (early exploration eats the budget)
        order = sorted(range(len(candidates)), key=lambda i: scores[i],
                       reverse=True)
        best, second = order[0], (order[1] if len(order) > 1 else order[0])
        margin = scores[best] - scores[second]
    # Non-finite gate quantities are unmeasurable, not passed: NaN
    # fails every > comparison, which would read as a confident plan.
    esc, why = False, ""
    if not beliefs_finite:
        esc, why = True, "belief statistics non-finite"
    elif not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
        esc, why = (True, f"uncertainty {uncertainty:.2f}"
                    if math.isfinite(uncertainty) else
                    "uncertainty non-finite")
    elif not math.isfinite(scores[best]) or not math.isfinite(margin):
        esc, why = True, "score/margin non-finite"
    elif visits[best] - visits[second] < 2:
        esc, why = True, f"visit margin {visits[best] - visits[second]} < 2"
    elif margin <= escalate_margin:
        esc, why = True, (f"score margin {margin:.4f} <= {escalate_margin}"
                          f" (best {scores[best]:.4f} second {scores[second]:.4f})")
    a, params = candidates[best]
    status = "legacy"
    n_vis = 0
    n_elig = 0
    cov = 0.0
    if selection == "eligibility_v1":
        n_vis = sum(1 for i in range(len(candidates))
                    if root["children"][i]["N"] > 0)
        n_elig = len(order)
        cov = n_vis / max(1, len(candidates))
        if not order:
            # zero successful backups: no candidate carries any evaluation;
            # the payload returned is inert placeholder data and MUST NOT
            # be executed - callers are required to honor status
            status = "invalid"
            esc, why = True, (why + ";" if why else "") + "zero eligible candidates"
        elif cov < min_coverage:
            status = "deferred"
            esc, why = True, ((why + ";" if why else "") +
                              f"insufficient coverage {cov:.2f} < {min_coverage}")
        elif esc:
            status = "deferred"
        else:
            status = "qualified"
    return PlanResult(
        action_idx=a, params=list(params), scores=scores,
        belief_mean=belief_mean,
        belief_var=belief_var,
        value=scores[best],
        regret_est=(max(0.0, scores[second] - scores[best])
                    if math.isfinite(scores[best]) and
                    math.isfinite(scores[second]) else float("nan")),
        uncertainty=uncertainty, escalate=esc, escalate_reason=why,
        status=status, n_visited=n_vis, n_eligible=n_elig, coverage=cov,
        edge_stats=dict(_stats),
        config_id=(config.config_id if config is not None
                   else f"adhoc-{selection}"))


def retrieval_query(env) -> str:
    """Build the fact-retrieval query from the current state: what would a
    founder need to *know* here rather than infer? Market comps, sector
    dynamics, financing terms."""
    s = env.state
    parts = ["saas" if s.team > 5 else "startup",
             "market" if s.revenue > 0 else "pre-revenue"]
    parts.append("bear market fundraising" if env.regime == 0 else
                 "fundraising terms" if env.regime == 2 else
                 "market conditions")
    return " ".join(parts)


def advisor_report(pr: PlanResult, env, retriever=None,
                   basis: str = "realized-env") -> str:
    """Advisor-mode rendering: decision + rationale + beliefs +
    what-would-change-my-mind. With a retriever, factual context is
    attached with citations -- facts come from the corpus, not weights.

    basis: where the scores came from -- "realized-env" (true env
    rollouts) or "simulated" (learned world model). Simulated evidence is
    ALWAYS labeled; it is a hypothesis, not an observation.
    """
    if basis not in ("realized-env", "simulated"):
        raise ValueError("basis must be realized-env|simulated")
    from aean.actions import ACTION_NAMES
    s = env.state
    beliefs = "  ".join(
        f"{n}={m:.2f}+/-{v:.2f}"
        for n, m, v in zip(BELIEF_NAMES, pr.belief_mean[:4],
                           pr.belief_var[:4]))
    runway = s.cash / max(s.burn, 1e-3)
    top = sorted(range(len(pr.scores)), key=lambda i: pr.scores[i],
                 reverse=True)[:3]
    score = pr.scores[top[0]] if top else float("nan")
    score_text = f"{score:.3f}" if math.isfinite(score) else "unmeasurable"
    decision_label = ("CANDIDATE (deferred)" if pr.escalate else "DECISION")
    lines = [
        f"month {s.month} | cash {s.cash:.2f} | runway {runway:.1f}mo | "
        f"regime {env.regime}",
        f"{decision_label}: {ACTION_NAMES[pr.action_idx]} "
        f"{[round(x,2) for x in pr.params]}  (score {score_text})",
    ]
    if len(top) > 1:
        runner = pr.scores[top[1]]
        runner_text = (f"{runner:.3f}" if math.isfinite(runner)
                       else "unmeasurable")
        margin = score - runner
        margin_text = (f"{margin:.4f}" if math.isfinite(margin)
                       else "unmeasurable")
        lines.append(f"runner-up: action {top[1]} (score {runner_text}); "
                     f"margin {margin_text}")
    lines.extend([
        f"beliefs: {beliefs}",
        f"uncertainty {pr.uncertainty:.3f} | est. regret-if-wrong "
        f"{pr.regret_est:.3f}",
    ])
    if retriever is not None:
        docs = retriever.retrieve(retrieval_query(env), k=2)
        for i, d in enumerate(docs):
            src = d["meta"].get("source", f"doc-{i}")
            lines.append(f"evidence[{i}] ({src}, score {d['score']:.2f}): "
                         f"{d['text'][:140]}")
    if basis != "realized-env":
        lines.append(f"[BASIS: {basis} -- scores are SIMULATED futures "
                     "from the world model, not observed outcomes]")
    lines.append("what would change my mind: observed demand, competitor "
                 "price response, or fundraising terms inconsistent with "
                 "the beliefs above")
    if pr.escalate:
        lines.append(f"ESCALATE -> larger model / human ({pr.escalate_reason})")
    return "\n".join(lines)
