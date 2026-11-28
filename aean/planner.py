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


def _dev(model) -> torch.device:
    return next(model.parameters()).device


def plan(model, env, horizon: int = 12, gamma: float = 0.95,
         escalate_uncertainty: float = 1.5,
         escalate_margin: float = 0.02,
         candidates: list | None = None) -> PlanResult:
    """Score every candidate action by rollout; return the argmax plan.

    The environment is restored afterwards -- planning consumes no real
    time. Worst case per call: len(candidates) x horizon env steps.
    """
    obs = env.obs_tokens().to(_dev(model))
    with torch.no_grad():
        out = model(obs)
    beliefs_mean = out["belief_mean"][0].tolist()
    beliefs_var = out["belief_logvar"][0].exp().tolist()
    uncertainty = out["uncertainty"].item()

    snap = env.snapshot()
    cands = candidates or action_grid(env)
    scores = []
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
            o = model(env.obs_tokens().to(_dev(model)))
            with torch.no_grad():
                if not o["action_logits"].isfinite().all()                         or not o["action_params"].isfinite().all():
                    bad = True
                    break
                na = o["action_logits"].argmax(-1).item()
                np_ = o["action_params"][0, na].tolist()
            _, r, done, info = env.step(na, np_)
            total += disc * r
        if bad:
            scores.append(float("nan"))
            continue
        # terminal estimate from the value head
        with torch.no_grad():
            v_end = model(env.obs_tokens().to(_dev(model)))["value"].item()
        scores.append(total + (disc * gamma) * v_end)

    env.restore(copy.deepcopy(snap))

    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    best, second = order[0], order[1]
    margin = scores[best] - scores[second]
    escalate, why = False, ""
    if not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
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
    s, r, done, info = env.step(pr.action_idx, list(pr.params))
    return {"plan": pr, "reward": r, "done": done, "info": info}


# ================= learned world-model substrate =================
# The honest test of the design: rollouts run inside the model's own
# next-state predictions instead of the true env. Fidelity is bounded by
# Stage-1 world-model quality; the machinery is identical.

def wm_step(model, obs: torch.Tensor, action_idx: int,
            params: list | None = None) -> tuple:
    """One imagined step: [obs | action | params] -> predicted next-state
    tokens, value, dead, predicted reward (learned reward head)."""
    with torch.no_grad():
        out = model(with_action(obs, action_idx, params))
    if not out["wm_logits"].isfinite().all():
        raise UnmeasurableFutures(
            "non-finite wm_logits — cannot imagine a next state")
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
    def score(t, out=None):
        if reward == "fields":
            return imagined_valuation(t)
        with torch.no_grad():
            return model(t)["value"].item()
    def score_both(t):
        with torch.no_grad():
            v = model(t)["value"].item()
        return v, imagined_valuation(t)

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
                    total += disc * model(nxt)["value"].item()
                break
            with torch.no_grad():
                o = model(nxt)
                a = o["action_logits"].argmax(-1).item()
                p = o["action_params"][0, a].tolist()
            cur = nxt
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
            boot = model(nxt)["value"].item()
            total += disc * boot
            if reward == "both":
                total_f += disc * imagined_valuation(nxt)
            break
        with torch.no_grad():
            o = model(nxt)
            if not o["action_logits"].isfinite().all():
                raise UnmeasurableFutures(
                    "non-finite action_logits — cannot imagine a "
                    "policy for this state")
            a = o["action_logits"].argmax(-1).item()
            if not o["action_params"][0, a].isfinite().all():
                raise UnmeasurableFutures(
                    "non-finite action_params — cannot imagine "
                    "parameters for this action")
            ap = o["action_params"][0, a].tolist()
        cur = nxt
        nxt, _, dead, _ = wm_step(model, cur, a, ap)
    return (total, total_f) if reward == "both" else total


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
    if obs is None:
        obs = env.obs_tokens()
    obs = obs.to(_dev(model))
    with torch.no_grad():
        out = model(obs)
    beliefs_mean = out["belief_mean"][0].tolist()
    beliefs_var = out["belief_logvar"][0].exp().tolist()
    uncertainty = out["uncertainty"].item()

    cands = action_grid(env) if env is not None else [
        (a, [0.2] * 4) for a in range(11)]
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
            o = model(env.obs_tokens().to(_dev(model)))
            if not o["action_logits"].isfinite().all()                     or not o["action_params"].isfinite().all():
                return float("nan")
            na = o["action_logits"].argmax(-1).item()
            _, r, done, info = env.step(na, o["action_params"][0, na].tolist())
            total += disc * r
        with torch.no_grad():
            total += (disc * gamma *
                      model(env.obs_tokens().to(_dev(model)))["value"].item())
        return total

    # initialize each arm once, then UCB-select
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

    if substrate == "env" and env is not None:
        env.restore(copy.deepcopy(snap))

    scores = [s / v for s, v in zip(scores_sum, visits)]
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    best, second = order[0], order[1]
    margin = scores[best] - scores[second]
    escalate, why = False, ""
    # Non-finite gate quantities are unmeasurable, not passed: NaN
    # fails every > comparison, which would read as a confident plan.
    if not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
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
    with torch.inference_mode():
        out = model(with_action(obs, action_idx, params))
    nxt = (obs.clone() if transition is None
           else transition.next_tokens(obs, action_idx,
                                       params or [0.0] * 4))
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


def puct_plan(model, obs: torch.Tensor, candidates: list,
              n_sims: int = 32, depth: int = 2, c_puct: float = 1.5,
              gamma: float = 0.95,
              escalate_uncertainty: float = 1.5,
              escalate_margin: float = 0.02,
              step_fn=None, memo_edges: bool = False) -> PlanResult:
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
    if not candidates or n_sims < 1 or depth < 1:
        raise ValueError("PUCT needs candidates, simulations and depth")
    if step_fn is None:
        step_fn = wm_step
    if memo_edges:
        # exact memoization of a deterministic edge evaluation: PUCT
        # re-traverses the same (state, action) edge in almost every
        # simulation, and the edge cost dominates. Bitwise-identical
        # results; only valid because the step fn is deterministic.
        _edge_cache = {}
        _base_step = step_fn

        def step_fn(model, cur, a, params, _base=_base_step,
                    _cache=_edge_cache):
            key = (tuple(cur[0].tolist()), a, tuple(params or ()))
            if key not in _cache:
                _cache[key] = _base(model, cur, a, params)
            return _cache[key]
    obs = obs.to(_dev(model))
    with torch.inference_mode():
        root_out = model(obs)
    uncertainty = root_out["uncertainty"].item()
    counts = {a: sum(ca == a for ca, _ in candidates)
              for a, _ in candidates}

    def children(out):
        prior = torch.softmax(out["action_logits"][0], -1)
        weights = [prior[a].item() / counts[a] for a, _ in candidates]
        norm = sum(weights)
        if not math.isfinite(norm) or norm <= 0:
            # unmeasurable policy head — the search cannot price these
            # edges; seed NaN so every score stays unmeasurable and the
            # escalate gate fires instead of picking dict-order-first
            return {i: {"N": 0, "W": float("nan"), "prior": 0.0}
                    for i in range(len(candidates))}
        return {i: {"N": 0, "W": 0.0, "prior": weights[i] / norm}
                for i in range(len(candidates))}

    root = {"N": 0, "children": children(root_out)}
    table = {}                        # token-tuple -> expanded node

    def expand(o):
        key = tuple(o[0].tolist())
        if key in table:
            return table[key]
        with torch.inference_mode():
            out = model(o)
        node = {"N": 0, "children": children(out),
                "V": out["value"].item()}
        table[key] = node
        return node

    for _ in range(n_sims):
        node, cur, path = root, obs, []
        for _d in range(depth):
            tot = math.sqrt(max(1, node["N"]))
            i = max(node["children"],
                    key=lambda k: node["children"][k]["W"] /
                                  max(1, node["children"][k]["N"]) +
                                  c_puct * node["children"][k]["prior"] *
                                  tot / (1 + node["children"][k]["N"]))
            a, params = candidates[i]
            nxt, _, dead, r_pred = step_fn(model, cur, a, params)
            path.append((node, i, r_pred.item()))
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
    if not math.isfinite(uncertainty) or uncertainty > escalate_uncertainty:
        esc, why = (True, f"uncertainty {uncertainty:.2f}"
                    if math.isfinite(uncertainty) else
                    "uncertainty non-finite")
    elif not math.isfinite(scores[best]) or not math.isfinite(margin):
        esc, why = True, "score/margin non-finite"
    elif visits[best] - visits[second] < 2 or margin <= escalate_margin:
        esc, why = True, f"visit margin {visits[best] - visits[second]}"
    a, params = candidates[best]
    return PlanResult(
        action_idx=a, params=list(params), scores=scores,
        belief_mean=root_out["belief_mean"][0].tolist(),
        belief_var=root_out["belief_logvar"][0].exp().tolist(),
        value=scores[best],
        regret_est=(max(0.0, scores[second] - scores[best])
                    if math.isfinite(scores[best]) and
                    math.isfinite(scores[second]) else float("nan")),
        uncertainty=uncertainty, escalate=esc, escalate_reason=why)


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
    from aean.actions import ACTION_NAMES
    s = env.state
    beliefs = "  ".join(
        f"{n}={m:.2f}+/-{v:.2f}"
        for n, m, v in zip(BELIEF_NAMES, pr.belief_mean[:4],
                           pr.belief_var[:4]))
    runway = s.cash / max(s.burn, 1e-3)
    top = sorted(range(len(pr.scores)), key=lambda i: pr.scores[i],
                 reverse=True)[:3]
    lines = [
        f"month {s.month} | cash {s.cash:.2f} | runway {runway:.1f}mo | "
        f"regime {env.regime}",
        f"DECISION: {ACTION_NAMES[pr.action_idx]} {[round(x,2) for x in pr.params]}"
        f"  (score {pr.scores[top[0]]:.3f})",
        f"runner-up: action {top[1]} (score {pr.scores[top[1]]:.3f}); "
        f"margin {pr.scores[top[0]] - pr.scores[top[1]]:.4f}",
        f"beliefs: {beliefs}",
        f"uncertainty {pr.uncertainty:.3f} | est. regret-if-wrong "
        f"{pr.regret_est:.3f}",
    ]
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
