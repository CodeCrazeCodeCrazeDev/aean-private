"""metric-power-audit-v1 — planning-precision screen for metric registries.

The venture registry's ``min_n`` is historically a minimum count chosen by
the experiment author, not a derived power number. This module computes a
small, explicit diagnostic: at the preregistered predicted rate, would the
planning Wilson interval at ``min_n`` be narrower than the separation
between the support and weaken thresholds?

The width/span comparison is a coarse screening heuristic: exceeding the
span is strong evidence of low planning resolution, while fitting within
the span is neither necessary nor sufficient for exact decision resolution
because interval location relative to each threshold also matters. The
module therefore also reports the planning half-width against the nearer
threshold distance. Neither diagnostic is statistical adequacy, power,
evidence of an effect, or permission to close or act. Live preregistered
values are never rewritten here.
"""
from __future__ import annotations

import math

from ops.power import n_for_wilson_width, wilson_width_at_rate

CONTRACT = "metric-power-audit-v1"
INTERPRETATION = (
    "coarse planning-precision screening heuristic only; width within the "
    "threshold span is neither necessary nor sufficient for exact decision "
    "resolution and is not power, statistical adequacy approval, evidence "
    "of an effect, or permission to act")


def _finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def assess_metric_precision(spec: dict, predicted_value=None,
                            z: float = 1.96) -> dict:
    """Assess one registry entry without mutating it. Invalid or missing
    inputs produce a ``not_assessable_*``/``invalid_*`` status rather than
    an exception because audit output must remain available for legacy
    preregistrations."""
    metric = spec.get("id") if isinstance(spec, dict) else None
    proposal_id = spec.get("proposal_id") if isinstance(spec, dict) else None
    out = {
        "contract": CONTRACT,
        "metric": metric,
        "proposal_id": proposal_id,
        "min_n_semantics": "registered_minimum_count_not_derived_power",
        "interpretation": INTERPRETATION,
        "method": {
            "power_contract": "power-v1",
            "z": (float(z) if _finite_number(z) and z > 0 else None),
            "planning_rate": "preregistered_predicted_value",
            "width_target": "support_above_minus_weaken_below",
            "location_diagnostic": "halfwidth_vs_nearest_threshold_distance",
        },
    }
    if not isinstance(spec, dict):
        out["status"] = "not_assessable_invalid_spec"
        return out
    if not _finite_number(z) or z <= 0:
        out["status"] = "not_assessable_invalid_z"
        return out
    z = float(z)
    out["denominator_missing"] = spec.get("denominator") is None
    if _finite_number(spec.get("support_above")):
        out["support_above"] = float(spec["support_above"])
    if _finite_number(spec.get("weaken_below")):
        out["weaken_below"] = float(spec["weaken_below"])
    if type(spec.get("min_n")) is int and not isinstance(spec.get("min_n"), bool):
        out["min_n"] = spec["min_n"]
    if _finite_number(predicted_value) and 0 <= predicted_value <= 1:
        out["predicted_value"] = float(predicted_value)
    if spec.get("denominator") is None:
        out["status"] = "not_assessable_no_rate_denominator"
        return out
    support = spec.get("support_above")
    weaken = spec.get("weaken_below")
    min_n = spec.get("min_n")
    if not _finite_number(support) or not _finite_number(weaken):
        out["status"] = "not_assessable_thresholds_missing"
        return out
    out["support_above"] = float(support)
    out["weaken_below"] = float(weaken)
    if not support > weaken:
        out["status"] = "invalid_threshold_order"
        return out
    if not 0 <= weaken <= 1 or not 0 <= support <= 1:
        out["status"] = "invalid_threshold_range"
        return out
    span = float(support) - float(weaken)
    out["threshold_span"] = span
    if isinstance(min_n, bool) or type(min_n) is not int or min_n <= 0:
        out["status"] = "not_assessable_invalid_min_n"
        return out
    out["min_n"] = min_n
    if not _finite_number(predicted_value) or not 0 <= predicted_value <= 1:
        out["status"] = "not_assessable_no_valid_prediction"
        return out
    pred = float(predicted_value)
    width = wilson_width_at_rate(pred, min_n, z)
    out["predicted_value"] = pred
    out["wilson_width_at_min_n"] = width
    out["wilson_halfwidth_at_min_n"] = width / 2.0
    out["width_to_threshold_span_ratio"] = width / span
    try:
        out["n_for_wilson_width_lte_threshold_span"] = n_for_wilson_width(
            pred, span, z)
    except ValueError:
        out["n_for_wilson_width_lte_threshold_span"] = None
        out["precision_target_note"] = "threshold-span width target unattainable within max_n"
    distance_to_weaken = pred - float(weaken)
    distance_to_support = float(support) - pred
    nearest = min(distance_to_weaken, distance_to_support)
    halfwidth = width / 2.0
    out["distance_to_weaken_below"] = distance_to_weaken
    out["distance_to_support_above"] = distance_to_support
    out["nearest_threshold_distance"] = nearest
    out["halfwidth_to_nearest_threshold_ratio"] = (
        halfwidth / nearest if nearest > 0 else None)
    out["halfwidth_within_nearest_threshold_distance"] = (
        nearest > 0 and halfwidth <= nearest)
    if nearest > 0:
        try:
            out["n_for_halfwidth_lte_nearest_threshold_distance"] = (
                n_for_wilson_width(pred, 2.0 * nearest, z))
        except ValueError:
            out["n_for_halfwidth_lte_nearest_threshold_distance"] = None
    else:
        out["n_for_halfwidth_lte_nearest_threshold_distance"] = None
    out["status"] = ("width_within_threshold_span"
                     if width <= span else "width_exceeds_threshold_span")
    return out
