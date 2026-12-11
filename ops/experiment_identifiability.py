"""Mandatory pre-experiment identifiability gate.

The gate does not prove that a model will learn a target. It requires a
predeclared, machine-readable argument that the target is measurable from the
information available to the model, plus explicit leakage, discretization,
sample-support and train/eval structure checks. Any missing or failed required
section blocks the experiment before compute is spent.
"""
from __future__ import annotations

IDENTIFIABILITY_GATE_SCHEMA = "experiment-identifiability-gate-v1"
REQUIRED_SECTIONS = {
    "target_definition": "exact target, horizon and unit of prediction",
    "observable_input_definition": "all inputs available to the model and their timestamps",
    "hidden_mechanism_analysis": "what is hidden and whether observations can identify it",
    "oracle_manipulation_check": "minimal deterministic or oracle probe showing the mechanism is present/detectable",
    "leakage_analysis": "post-target or unavailable information exclusion",
    "discretization_analysis": "binning/rounding sensitivity and baseline dominance risk",
    "sample_size_analysis": "rows, independent clusters and parameter/support comparison",
    "train_eval_structure_analysis": "structural equality or explicit distribution shift",
    "baseline_analysis": "simple baselines and what improvement would mean",
    "acceptance_criteria": "frozen criteria declared before results",
}
STATUSES = {"pass", "warn", "fail"}


def evaluate_identifiability_gate(report: dict) -> dict:
    if not isinstance(report, dict):
        raise TypeError("identifiability report must be a mapping")
    missing = []
    failed = []
    warnings = []
    section_results = {}
    for section, description in sorted(REQUIRED_SECTIONS.items()):
        value = report.get(section)
        if not isinstance(value, dict):
            missing.append(section)
            section_results[section] = {"status": "fail", "reason": "missing"}
            continue
        status = value.get("status")
        if status not in STATUSES:
            failed.append(section)
            section_results[section] = {"status": "fail", "reason": "invalid status"}
        else:
            section_results[section] = {k: v for k, v in value.items() if k != "measurements"}
            if status == "fail":
                failed.append(section)
            elif status == "warn":
                warnings.append(section)
    if missing or failed:
        verdict = "BLOCKED_BY_IDENTIFIABILITY_GATE"
    elif warnings:
        verdict = "PASS_WITH_WARNINGS"
    else:
        verdict = "PASS"
    return {
        "schema": IDENTIFIABILITY_GATE_SCHEMA,
        "verdict": verdict,
        "missing_sections": missing,
        "failed_sections": sorted(set(failed)),
        "warning_sections": sorted(set(warnings)),
        "section_results": section_results,
        "required_sections": REQUIRED_SECTIONS,
    }
