"""decision-intelligence-v1 — entrepreneurial action selection (upgrade 02).

Predicts, compares and selects among alternatives using explicit scenario
probabilities, expected utility, downside, value of information and
resource constraints. Pure, deterministic, stdlib only.

Invariants:
- Probabilities are finite, nonnegative and sum to 1; utilities are finite.
- Infeasible alternatives (budget or any resource over its limit) are never
  selected; no feasible alternative -> ``abstain``.
- Uncalibrated uncertainty -> ``defer`` (ranking shown, nothing selected).
- An information probe whose expected value of sample information exceeds
  its cost -> ``investigate`` before committing.
- Alternatives below the downside floor are excluded, not traded off.
- Every authority field is False; a recommendation is never permission.
Dispositions come from ``ops.decision_envelope.DISPOSITIONS``.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping

from .decision_envelope import AUTHORITY_FIELDS, DISPOSITIONS

PROTOCOL = "decision-intelligence-v1"
PROB_TOLERANCE = 1e-9


def _finite(v, name):
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    return float(v)


def _scenarios(spec):
    probs = spec.get("scenarios")
    if not isinstance(probs, Mapping) or not probs:
        raise ValueError("scenarios must be a nonempty mapping")
    out = {k: _finite(p, f"P({k})") for k, p in probs.items()}
    if any(p < 0 for p in out.values()):
        raise ValueError("scenario probabilities must be nonnegative")
    if abs(sum(out.values()) - 1.0) > PROB_TOLERANCE:
        raise ValueError("scenario probabilities must sum to 1")
    return out


def _alternatives(spec, scen):
    alts = spec.get("alternatives")
    if not isinstance(alts, list) or not alts:
        raise ValueError("alternatives must be a nonempty list")
    seen, out = set(), []
    for a in alts:
        aid = a.get("id")
        if not isinstance(aid, str) or not aid or aid in seen:
            raise ValueError("alternative ids must be unique nonempty text")
        seen.add(aid)
        utils = a.get("utility")
        if not isinstance(utils, Mapping) or set(utils) != set(scen):
            raise ValueError(f"{aid}: utility must cover every scenario")
        cost = _finite(a.get("cost", 0), f"{aid} cost")
        if cost < 0:
            raise ValueError(f"{aid}: cost must be nonnegative")
        res = {k: _finite(v, f"{aid} resource {k}")
               for k, v in (a.get("resources") or {}).items()}
        out.append({"id": aid, "cost": cost, "resources": res,
                    "utility": {s: _finite(u, f"{aid} U({s})")
                                for s, u in utils.items()}})
    return out


def _eu(alt, probs):
    return sum(probs[s] * alt["utility"][s] for s in probs) - alt["cost"]


def _best_eu(alts, probs):
    return max(_eu(a, probs) for a in alts)


def evpi(alts, probs) -> float:
    """Expected value of perfect information over the given alternatives."""
    perfect = sum(p * max(a["utility"][s] - a["cost"] for a in alts)
                  for s, p in probs.items())
    return max(0.0, perfect - _best_eu(alts, probs))


def evsi(alts, probs, partition) -> float:
    """Value of a probe that reveals which cell of ``partition`` holds."""
    cells = [list(c) for c in partition]
    flat = [s for c in cells for s in c]
    if sorted(flat) != sorted(probs) or len(flat) != len(set(flat)):
        raise ValueError("probe partition must cover every scenario once")
    value = 0.0
    for cell in cells:
        mass = sum(probs[s] for s in cell)
        if mass <= 0:
            continue
        cond = {s: (probs[s] / mass if s in cell else 0.0) for s in probs}
        value += mass * _best_eu(alts, cond)
    return max(0.0, value - _best_eu(alts, probs))


def decide(spec: Mapping[str, Any]) -> dict:
    probs = _scenarios(spec)
    alts = _alternatives(spec, probs)
    budget = spec.get("budget")
    budget = None if budget is None else _finite(budget, "budget")
    limits = {k: _finite(v, f"limit {k}")
              for k, v in (spec.get("resource_limits") or {}).items()}
    floor = spec.get("downside_floor")
    floor = None if floor is None else _finite(floor, "downside_floor")
    tie_margin = _finite(spec.get("tie_margin", 0.0), "tie_margin")

    ranked = []
    for a in alts:
        reasons = []
        if budget is not None and a["cost"] > budget:
            reasons.append("over_budget")
        for k, need in a["resources"].items():
            if k not in limits:
                reasons.append(f"undeclared_resource:{k}")
            elif need > limits[k]:
                reasons.append(f"resource_over_limit:{k}")
        worst = min(a["utility"][s] for s in probs if probs[s] > 0) - a["cost"]
        if floor is not None and worst < floor:
            reasons.append("downside_below_floor")
        ranked.append({"id": a["id"], "expected_utility": _eu(a, probs),
                       "worst_case": worst, "cost": a["cost"],
                       "feasible": not reasons, "excluded_because": reasons})
    ranked.sort(key=lambda r: (-r["expected_utility"], r["id"]))
    feasible = [a for a in alts
                if next(r for r in ranked if r["id"] == a["id"])["feasible"]]

    probes = []
    if feasible:
        for p in spec.get("information_probes") or []:
            cost = _finite(p.get("cost", 0), "probe cost")
            # The probe must leave budget for the actions it informs, and
            # its value is measured against acting now on all feasible ones.
            usable = feasible if budget is None else \
                [a for a in feasible if a["cost"] + cost <= budget]
            if not usable:
                continue
            v = max(0.0, evsi(usable, probs, p["reveals"])
                    + _best_eu(usable, probs) - _best_eu(feasible, probs))
            probes.append({"id": p["id"], "evsi": v, "cost": cost,
                           "net_value": v - cost})
        probes.sort(key=lambda p: (-p["net_value"], p["id"]))

    selected, disposition, reason = None, None, None
    top = [r for r in ranked if r["feasible"]]
    if not top:
        disposition, reason = "abstain", "no_feasible_alternative"
    elif not spec.get("calibrated", False):
        disposition, reason = "defer", "uncertainty_not_empirically_calibrated"
    elif probes and probes[0]["net_value"] > 0:
        disposition, reason = "investigate", "information_worth_more_than_cost"
    elif len(top) > 1 and top[0]["expected_utility"] - \
            top[1]["expected_utility"] <= tie_margin:
        disposition, reason = "abstain", "tie_within_margin"
    else:
        disposition, reason = "review", "operator_review_of_selected_action"
        selected = top[0]["id"]
    assert disposition in DISPOSITIONS
    result = {"protocol": PROTOCOL, "disposition": disposition,
              "reason": reason, "selected": selected, "ranking": ranked,
              "evpi": evpi(feasible, probs) if feasible else 0.0,
              "information_probes": probes,
              "recommended_probe": probes[0]["id"]
              if disposition == "investigate" else None,
              **{f: False for f in AUTHORITY_FIELDS}}
    result["result_hash"] = hashlib.sha256(json.dumps(
        result, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return result
