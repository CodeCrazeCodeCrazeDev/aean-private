"""Decision sandbox: simulate plausible futures before committing.

Protocol for major decisions (and any decision where stakes warrant):

  1. For each candidate action, generate K stochastic futures through the
     world model (aean.worldsim) -- multiple plausible worlds, not one.
  2. Inspect the outcome distributions: mean terminal value, P(death),
     spread across futures.
  3. Compare counterfactuals: the margin is the gap between the best and
     runner-up action's *distributions*, not point estimates.
  4. Estimate uncertainty from the cross-future spread plus the model's
     own uncertainty head.
  5. Commit ONLY if the decision clears margin AND uncertainty gates.
     Otherwise escalate -- the honest answer to an ambiguous simulation
     is a bigger substrate (env planner, sibling model, human), not a
     confident guess.

HARD RULE: every emitted object carries basis="simulated" and
ground_truth=False. Simulation output is evidence about the world as the
model believes it to be -- it is never a measurement of the world. If the
world model is wrong, the futures are wrong, and the gates below are the
only thing standing between that error and a confident bad decision.
"""

import math
from dataclasses import dataclass, field

import torch

from .worldsim import UnmeasurableFutures, simulate_futures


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
    elif obs.dtype == torch.bool or (obs < 0).any():
        raise ValueError("obs token ids must be nonnegative integers")


def _checked_sim_result(res: dict) -> dict:
    if not isinstance(res, dict):
        raise UnmeasurableFutures("future simulator returned a non-dict result")
    out = {}
    for key in ("mean_value", "std_value", "p_death", "spread"):
        value = res.get(key)
        if (isinstance(value, bool)
                or not isinstance(value, (int, float))):
            raise UnmeasurableFutures(
                f"future simulator returned malformed {key}")
        out[key] = value if math.isfinite(value) else float("nan")
    futures = res.get("futures")
    if not isinstance(futures, list):
        raise UnmeasurableFutures(
            "future simulator returned malformed futures")
    out["futures"] = futures
    return out


@dataclass
class DecisionCertificate:
    """What the sandbox emits -- the auditable record of a simulated
    decision basis."""
    action_idx: int
    params: list
    commit: bool                       # allowed to execute?
    reason: str                        # why committed or why deferred
    expected_value: float
    p_death: float
    margin: float                      # best - runner-up expected value
    uncertainty: float                 # cross-future disagreement + head
    n_futures: int
    depth: int
    basis: str = "simulated"
    ground_truth: bool = False
    per_action: dict = field(default_factory=dict)
    candidate_index: int = -1
    # idea 8: decomposed -- reducible (ensemble disagreement) vs
    # irreducible (inherent stochasticity) uncertainty
    epistemic: float = 0.0
    aleatoric: float = 0.0
    stakes: float = 0.0                # how much this decision mattered
    # cross-channel OOD signal: agreement between the token-path
    # decision state and the typed-state channel (JEPA good views).
    # None unless a channel_predictor is supplied -- simulated-model
    # evidence either way, never a measured property of the world.
    channel_consistency: float | None = None
    # caller-supplied off-manifold signal (any source, e.g. last step's
    # temporal_consistency). Used as a SOFT feature -- it raises
    # uncertainty by ood_weight * (1 - score) rather than hard-gating,
    # because measured gate sensitivity is regime-fragile
    ood_score: float | None = None


def stakes_estimate(obs: torch.Tensor) -> float:
    """How much does this decision matter? 0..1 -- drives the simulation
    budget. Irreversibility proxied by runway: short runway + any spend
    is a decision where being wrong kills you."""
    from .planner import decode_state
    try:
        d = decode_state(obs)
        cash, burn = d[0], d[7]
        if (isinstance(cash, bool) or isinstance(burn, bool)
                or not isinstance(cash, (int, float))
                or not isinstance(burn, (int, float))
                or not math.isfinite(cash) or not math.isfinite(burn)):
            raise ValueError("non-finite stake inputs")
        runway_mo = cash / max(burn, 1e-3)
        runway_risk = 1.0 - min(1.0, runway_mo / 12.0)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("stakes estimate is unmeasurable") from exc
    if (not math.isfinite(runway_risk)
            or not 0.0 <= runway_risk <= 1.0):
        raise ValueError("stakes estimate is unmeasurable")
    return runway_risk


def adaptive_budget(obs: torch.Tensor,
                    base_futures: int = 4,
                    max_futures: int = 16) -> int:
    """Idea 18: simulation spend scales with stakes. IMPORTANT DESIGN
    CHOICE: stakes buy MORE FUTURES, not deeper futures -- measured
    fidelity decorrelates after ~1 imagined step, so deeper imagination
    is noise; more parallel futures is signal."""
    base_futures = _positive_int(base_futures, "base_futures")
    max_futures = _positive_int(max_futures, "max_futures")
    if max_futures < base_futures:
        raise ValueError("max_futures must be >= base_futures")
    s = stakes_estimate(obs)
    return int(round(base_futures + (max_futures - base_futures) * s))


def sandbox_decide(model, obs: torch.Tensor, candidates: list,
                   n_futures: int = 8, steps: int = 8,
                   depth: int = 1, temperature: float = 1.0,
                   margin_floor: float = 0.05,
                   uncertainty_ceiling: float = 0.5,
                   p_death_ceiling: float = 0.6,
                   epistemic_ceiling: float | None = None,
                   auto_budget: bool = False,
                   channel_predictor=None,
                   ood_score: float | None = None,
                   ood_weight: float = 0.0,
                   seed: int = 0) -> DecisionCertificate:
    """Simulate K futures per candidate; commit only through the gates.

    candidates: [(action_idx, params), ...] -- typically the action grid
    or a planner shortlist. Returns a DecisionCertificate; when
    commit=False the caller should escalate or fall back to a realized
    substrate (env planner / human), never force execution.

    NOTE on the default thresholds: uncertainty_ceiling / margin_floor /
    p_death_ceiling are placeholders. An uncalibrated absolute gate either
    always defers (looks prudent, proves nothing) or always commits.
    Use calibrate_thresholds() to set them from the model's measured
    operating range.

    auto_budget: scale n_futures by stakes_estimate (idea 18).
    epistemic_ceiling: if set, also refuse when ensemble disagreement
    exceeds it -- high epistemic means the model doesn't understand this
    region, the correct response is more data/escalation, not more sims.
    channel_predictor: optional JEPA predictor (aean.jepa). When given,
    the certificate carries channel_consistency -- how well the two
    good-view channels agree on THIS input. Low vs a clean-calibrated
    quantile = off-manifold input (see scripts/channel_gate_probe.py);
    it cannot flag plausible-but-wrong field values.
    ood_score / ood_weight: caller-supplied off-manifold signal used as
    a SOFT defer feature -- uncertainty += ood_weight * (1 - ood_score).
    Deliberately not a hard gate: measured flag sensitivity is
    regime-fragile (scripts/temporal_gate_probe.py), so it nudges the
    existing uncertainty gate instead of deciding alone.
    """
    if not callable(model):
        raise ValueError("model must be callable")
    _validate_obs(obs)
    candidates = _validate_candidates(candidates)
    n_futures = _positive_int(n_futures, "n_futures")
    steps = _positive_int(steps, "steps")
    depth = _nonnegative_int(depth, "depth", allow_none=True)
    temperature = _finite_number(temperature, "temperature")
    if temperature < 0:
        raise ValueError("temperature must be nonnegative")
    _finite_number(margin_floor, "margin_floor")
    _finite_number(uncertainty_ceiling, "uncertainty_ceiling")
    _finite_number(p_death_ceiling, "p_death_ceiling")
    if epistemic_ceiling is not None:
        _finite_number(epistemic_ceiling, "epistemic_ceiling")
    if not isinstance(auto_budget, bool):
        raise ValueError("auto_budget must be boolean")
    if ood_score is not None:
        ood_score = _finite_number(ood_score, "ood_score")
        if not -1.0 <= ood_score <= 1.0:
            raise ValueError("ood_score must be in [-1,1]")
    ood_weight = _finite_number(ood_weight, "ood_weight")
    if ood_weight < 0:
        raise ValueError("ood_weight must be nonnegative")
    seed = _nonnegative_int(seed, "seed")
    if auto_budget:
        n_futures = adaptive_budget(obs, base_futures=n_futures)
    stats = {}
    with torch.no_grad():
        unc_head = model(obs)["uncertainty"].item()
    for i, (a, p) in enumerate(candidates):
        try:
            res = _checked_sim_result(
                simulate_futures(model, obs, a, p,
                                 n_futures=n_futures, steps=steps,
                                 depth=depth,
                                 temperature=temperature, seed=seed))
        except UnmeasurableFutures:
            # No plausible futures exist for this action — record NaN
            # stats so the fail-closed gates refuse with an auditable
            # reason instead of crashing the decision.
            res = {"mean_value": float("nan"),
                   "std_value": float("nan"),
                   "p_death": float("nan"), "spread": float("nan"),
                   "futures": []}
        stats[i] = {"action_idx": a, "params": list(p), "seed": seed,
                    "basis": "simulated", "ground_truth": False,
                    "mean": res["mean_value"], "std": res["std_value"],
                    "p_death": res["p_death"], "spread": res["spread"],
                    "futures": res["futures"]}

    order = sorted(stats, key=lambda i: stats[i]["mean"], reverse=True)
    best, second = order[0], (order[1] if len(order) > 1 else order[0])
    margin = stats[best]["mean"] - stats[second]["mean"]
    # uncertainty: disagreement across the best action's futures plus the
    # model's calibrated head -- both are model-internal, both labeled so
    uncertainty = stats[best]["std"] + unc_head
    if ood_score is not None and ood_weight > 0:
        uncertainty += ood_weight * (1.0 - float(ood_score))

    # epistemic/aleatoric decomposition on the chosen action -- the
    # ensemble answer to "is this uncertainty the world's or the model's?"
    from .ensemble import wm_predict_ensemble
    best_action, best_params = candidates[best]
    dec = wm_predict_ensemble(model, obs, best_action, best_params,
                              device=obs.device)
    epistemic = dec["epistemic"].mean().item()
    aleatoric = dec["aleatoric"].mean().item()

    chan = None
    if channel_predictor is not None:
        from .jepa import channel_consistency
        chan = channel_consistency(model, channel_predictor, obs,
                                   best_action, best_params,
                                   device=obs.device)

    commit = True
    reasons = []
    if (not math.isfinite(epistemic) or epistemic < 0
            or not math.isfinite(aleatoric) or aleatoric < 0):
        commit = False
        reasons.append("ensemble uncertainty unmeasurable")
    if chan is not None and (not math.isfinite(chan)
                             or not -1.0 <= chan <= 1.0):
        commit = False
        reasons.append("channel consistency unmeasurable")
    try:
        stakes = stakes_estimate(obs)
    except ValueError:
        stakes = float("nan")
        commit = False
        reasons.append("stakes estimate unmeasurable")
    # Non-finite gate quantities are unmeasurable, not passed: every
    # gate below is a > comparison, so NaN would fail OPEN (NaN > x is
    # False). A broken model state must refuse, never clear gates.
    if len(candidates) < 2:
        commit = False
        reasons.append("no counterfactual candidate to compare")
    if not math.isfinite(margin) or margin <= margin_floor:
        commit = False
        reasons.append(f"margin {margin:.4f} <= {margin_floor}"
                       if math.isfinite(margin) else
                       "margin non-finite -- futures unmeasurable")
    if not math.isfinite(uncertainty) or uncertainty > uncertainty_ceiling:
        commit = False
        reasons.append(
            f"uncertainty {uncertainty:.3f} > {uncertainty_ceiling}"
            if math.isfinite(uncertainty) else
            "uncertainty non-finite -- model uncertainty unmeasurable")
    if not math.isfinite(stats[best]["p_death"]) \
            or stats[best]["p_death"] > p_death_ceiling:
        commit = False
        reasons.append(
            f"simulated P(death) {stats[best]['p_death']:.2f}"
            f" > {p_death_ceiling}"
            if math.isfinite(stats[best]["p_death"]) else
            "simulated P(death) non-finite -- futures unmeasurable")
    if epistemic_ceiling is not None and (
            not math.isfinite(epistemic)
            or epistemic > epistemic_ceiling):
        commit = False
        reasons.append(
            f"epistemic {epistemic:.3f} > {epistemic_ceiling}"
            " -- model disagreement, gather data or escalate"
            if math.isfinite(epistemic) else
            "epistemic non-finite -- disagreement unmeasurable,"
            " gather data or escalate")
    if ood_score is not None and ood_weight > 0:
        reasons.append(f"ood_score {ood_score:.3f} raised uncertainty by"
                       f" {ood_weight * (1.0 - float(ood_score)):.3f}"
                       " (soft feature, not a gate)")
    reason = ("clears gates" if commit else
              "defer: " + "; ".join(reasons))

    return DecisionCertificate(
        action_idx=best_action, params=list(best_params), commit=commit,
        reason=reason, expected_value=stats[best]["mean"],
        p_death=stats[best]["p_death"], margin=margin,
        uncertainty=uncertainty, n_futures=n_futures, depth=depth,
        epistemic=epistemic, aleatoric=aleatoric,
        stakes=stakes, candidate_index=best,
        channel_consistency=chan, ood_score=ood_score,
        per_action={i: {k: v for k, v in st.items() if k != "futures"}
                    for i, st in stats.items()})


def calibrate_thresholds(model, env, candidates, n_states: int = 8,
                         seed: int = 0, n_futures: int = 4,
                         steps: int = 4, depth: int = 1) -> dict:
    """Measure the sandbox's own operating range and derive gate values.

    The module-level defaults (uncertainty_ceiling=0.5, margin_floor=0.05)
    are PLACEHOLDERS: whether an uncertainty of 2.6 is 'high' depends on
    what this model's uncertainty looks like across decisions. This
    function samples mid-episode states, runs the same simulation the
    gate will consume, and returns the observed distributions plus
    suggested ceilings at sensible quantiles.

    Returns {uncertainty_p50/p90, margin_p25/p50, suggested: {...},
             n_states, basis} -- all measured on simulated futures, so the
    result is still model-internal evidence, not calibration to reality.
    """
    import copy
    import random
    from env.generation import sample_axes
    if not callable(model):
        raise ValueError("model must be callable")
    candidates = _validate_candidates(candidates)
    n_states = _positive_int(n_states, "n_states")
    n_futures = _positive_int(n_futures, "n_futures")
    steps = _positive_int(steps, "steps")
    depth = _nonnegative_int(depth, "depth", allow_none=True)
    seed = _nonnegative_int(seed, "seed")
    rng = random.Random(seed)
    unc_samples, mar_samples = [], []
    for _ in range(n_states):
        env.reset(axes=sample_axes(rng))
        for _ in range(rng.randint(0, 4)):
            env.step(rng.randint(0, 9), [0.2] * 4)
            if env.state.cash <= 0:
                env.reset(axes=sample_axes(rng))
        obs = env.obs_tokens()
        stats = []
        with torch.no_grad():
            unc_head = model(obs)["uncertainty"].item()
        for a, p in candidates:
            res = simulate_futures(model, obs, a, p, n_futures=n_futures,
                                   steps=steps, depth=depth, seed=0)
            stats.append(res["mean_value"])
        order = sorted(range(len(stats)), key=lambda i: stats[i],
                       reverse=True)
        best = order[0]
        res_b = simulate_futures(model, obs, candidates[best][0],
                                 candidates[best][1],
                                 n_futures=n_futures, steps=steps,
                                 depth=depth, seed=0)
        unc_samples.append(res_b["std_value"] + unc_head)
        mar_samples.append(stats[best] - stats[order[1]]
                           if len(order) > 1 else 0.0)

    def q(xs, frac):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(frac * len(xs)))]

    return {
        "n_states": n_states,
        "uncertainty_p50": q(unc_samples, 0.5),
        "uncertainty_p90": q(unc_samples, 0.9),
        "margin_p25": q(mar_samples, 0.25),
        "margin_p50": q(mar_samples, 0.5),
        "suggested": {
            # commit when uncertainty is below the median of what this
            # model produces -- 'more certain than usual for THIS model',
            # not 'objectively certain' (that needs realized outcomes)
            "uncertainty_ceiling": q(unc_samples, 0.5),
            # commit when the gap is meaningfully nonzero vs the
            # distribution of margins the sim actually produces
            "margin_floor": max(q(mar_samples, 0.25), 1e-4),
        },
        "basis": "simulated", "ground_truth": False,
    }


def render_certificate(cert: DecisionCertificate,
                       action_names=None) -> str:
    """Human-inspectable rendering. Every line that reports simulated
    evidence is explicitly marked so it cannot be mistaken for fact."""
    from .actions import ACTION_NAMES
    names = action_names or ACTION_NAMES
    lines = [
        "=== DECISION SANDBOX (all evidence below is SIMULATED -- "
        "hypotheses from the world model, not observed outcomes) ===",
        f"candidate action: {names[cert.action_idx]} "
        f"{[round(x,2) for x in cert.params]}",
        f"simulated expected value {cert.expected_value:.3f} | "
        f"simulated P(death) {cert.p_death:.2f} | "
        f"across {cert.n_futures} futures at depth {cert.depth}",
        f"margin over runner-up (simulated): {cert.margin:.4f} | "
        f"uncertainty (sim-spread + head): {cert.uncertainty:.3f}",
        f"uncertainty split: epistemic {cert.epistemic:.3f} (model "
        f"disagreement, reducible by data) | aleatoric "
        f"{cert.aleatoric:.3f} (inherent randomness) | "
        f"stakes {cert.stakes:.2f}",
    ] + ([
        f"channel consistency (simulated): {cert.channel_consistency:.3f}"
        " -- low vs clean-calibrated quantile = off-manifold input",
    ] if cert.channel_consistency is not None else []) + [
        f"per-candidate (simulated): "
        + "  ".join(f"#{i} {names[st['action_idx']]} {st['params']}:"
                    f"{st['mean']:.3f}(p_d={st['p_death']:.2f})"
                    for i, st in sorted(cert.per_action.items())),
        f"COMMIT: {cert.commit} -- {cert.reason}",
        "REMINDER: these futures are model-generated; validate against "
        "realized data before treating as ground truth.",
    ]
    return "\n".join(lines)
