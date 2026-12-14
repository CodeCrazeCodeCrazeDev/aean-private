"""scientific-discovery-v1 — controlled entrepreneurial experiments (03).

Generates competing hypotheses for a strategy claim, designs a preregistered
two-arm experiment sized for power, detects invalid results and rejects
strategies the evidence does not support. Pure, stdlib only.

Invariants:
- A strategy claim always competes with a null and with measurement and
  selection explanations; it is never tested alone.
- Designs are hash-locked before results; any post-lock change invalidates.
- Sample size comes from the shared power-v1 two-proportion planning
  calculation using the design's preregistered directional one-sided test;
  an unaffordable design is reported as such, never silently shrunk.
- Results must be ``observed``; simulated/counterfactual/proxy counts are
  invalid as support. Results recorded before the lock are invalid.
- Sample-ratio mismatch, impossible counts or a metric switch -> invalid.
- Only ``supported`` admits a strategy; ``rejected``, ``inconclusive`` and
  ``invalid`` all keep it out.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping

from ops.power import required_n_two_proportions

PROTOCOL = "scientific-discovery-v1"
VERDICTS = ("supported", "rejected", "inconclusive", "invalid")
SRM_P_THRESHOLD = 0.001


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def _rate(v, name):
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v) or not 0 <= v <= 1:
        raise ValueError(f"{name} must be in [0,1]")
    return float(v)


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def generate_hypotheses(claim: Mapping[str, Any]) -> list[dict]:
    strategy = claim.get("strategy")
    metric = claim.get("metric")
    if not isinstance(strategy, str) or not strategy.strip() or \
            not isinstance(metric, str) or not metric.strip():
        raise ValueError("strategy and metric are required")
    effect = _rate(claim.get("min_effect"), "min_effect")
    if effect <= 0:
        raise ValueError("min_effect must be positive")
    base = {"metric": metric, "strategy": strategy}
    return [
        {**base, "id": "H1_strategy_effect", "claim":
         f"{strategy} raises {metric} by >= {effect}",
         "falsifier": "treatment - control < min_effect at preregistered n"},
        {**base, "id": "H0_null", "claim": f"{strategy} has no effect on "
         f"{metric}", "falsifier": "one-sided p < alpha with effect >= "
         "min_effect"},
        {**base, "id": "H2_measurement_artifact", "claim": f"apparent change"
         f" in {metric} comes from instrumentation, not behaviour",
         "falsifier": "same instrumentation in both arms; SRM check passes"},
        {**base, "id": "H3_selection_or_novelty", "claim": "apparent effect "
         "comes from who was exposed or novelty, not the strategy",
         "falsifier": "randomized allocation; effect persists to horizon"},
    ]


def _required_n(p0, effect, alpha, power) -> int:
    """Two-proportion normal-approximation n per arm for this protocol's
    preregistered directional one-sided analysis, delegated to the shared
    power-v1 implementation so alpha/power cannot diverge."""
    return required_n_two_proportions(p0, effect, alpha=alpha, power=power,
                                      sides=1)


def design_experiment(hypothesis: Mapping[str, Any], *, baseline_rate: float,
                      min_effect: float, max_units: int, locked_at: float,
                      alpha: float = 0.05, power: float = 0.8) -> dict:
    p0 = _rate(baseline_rate, "baseline_rate")
    eff = _rate(min_effect, "min_effect")
    if eff <= 0:
        raise ValueError("min_effect must be positive")
    if type(max_units) is not int or max_units <= 0:
        raise ValueError("max_units must be a positive integer")
    for v, name in ((alpha, "alpha"), (power, "power")):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or \
                not 0 < v < 1:
            raise ValueError(f"{name} must be in (0,1)")
    n = _required_n(p0, eff, alpha, power)
    design = {"protocol": PROTOCOL, "hypothesis_id": hypothesis["id"],
              "strategy": hypothesis["strategy"],
              "claim": hypothesis["claim"],
              "metric": hypothesis["metric"], "baseline_rate": p0,
              "min_effect": eff, "alpha": alpha, "power": power,
              "required_n_per_arm": n, "allocation": 0.5,
              "max_units": max_units, "locked_at": float(locked_at),
              "stop_rule": "analyze once at required_n per arm; no peeking",
              "feasible": 2 * n <= max_units}
    design["design_hash"] = _h(design)
    return design


def analyze(design: Mapping[str, Any], result: Mapping[str, Any]) -> dict:
    reasons = []
    body = {k: v for k, v in design.items() if k != "design_hash"}
    if _h(body) != design.get("design_hash"):
        reasons.append("design_changed_after_lock")
    if result.get("design_hash") != design.get("design_hash"):
        reasons.append("result_not_bound_to_design")
    if result.get("metric") != design.get("metric"):
        reasons.append("metric_switched")
    if result.get("provenance") != "observed":
        reasons.append("result_not_observed")
    if not isinstance(result.get("recorded_at"), (int, float)) or \
            result["recorded_at"] < design.get("locked_at", math.inf):
        reasons.append("result_precedes_preregistration")
    arms = {}
    for arm in ("control", "treatment"):
        a = result.get(arm) or {}
        n, k = a.get("n"), a.get("conversions")
        if type(n) is not int or type(k) is not int or n <= 0 or \
                not 0 <= k <= n:
            reasons.append(f"impossible_counts:{arm}")
        else:
            arms[arm] = (n, k)
    out = {"protocol": PROTOCOL, "design_hash": design.get("design_hash"),
           "invalid_reasons": reasons}
    if len(arms) == 2:
        (nc, kc), (nt, kt) = arms["control"], arms["treatment"]
        total = nc + nt
        exp = total / 2
        chi = ((nc - exp) ** 2 + (nt - exp) ** 2) / exp
        srm_p = math.erfc(math.sqrt(chi / 2))
        out["srm_p"] = srm_p
        if srm_p < SRM_P_THRESHOLD:
            reasons.append("sample_ratio_mismatch")
        pc, pt = kc / nc, kt / nt
        pool = (kc + kt) / total
        se = math.sqrt(pool * (1 - pool) * (1 / nc + 1 / nt))
        z = (pt - pc) / se if se > 0 else 0.0
        out.update(effect=pt - pc, z=z, p_value=1 - _phi(z))
    if reasons:
        verdict = "invalid"
    elif min(arms["control"][0], arms["treatment"][0]) < \
            design["required_n_per_arm"]:
        verdict = "inconclusive"
        out["inconclusive_reason"] = "below_preregistered_n"
    elif out["p_value"] < design["alpha"] and \
            out["effect"] >= design["min_effect"] - 1e-12:
        verdict = "supported"
    else:
        verdict = "rejected"
    out["verdict"] = verdict
    out["strategy_admissible"] = verdict == "supported"
    return out
