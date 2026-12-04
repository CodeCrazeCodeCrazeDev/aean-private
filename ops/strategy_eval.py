"""WS5: recommendation-quality evaluation against frozen unseen business cases.

Compares the composed workflow (objective pipeline generation) against the
trivial deterministic baseline (single generic candidate, no decomposition).
Structural scoring only — no semantic judgment, no real outcomes claimed.
Cases in eval/business_cases_v1.json are frozen: first-run results are the
honest evidence; tuning against them is prohibited.
"""

import json
import hashlib
import os

from ops.objective_pipeline import run_pipeline

CASESET = "BUSINESS-CASES-V1"


def load_cases(path="eval/business_cases_v1.json"):
    data = json.load(open(path, encoding="utf-8"))
    assert data["caseset"] == CASESET
    return data


def caseset_hash(path="eval/business_cases_v1.json"):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def trivial_baseline(objective: str) -> dict:
    """The pre-generation deterministic baseline: one generic candidate, no
    decomposition, no hypotheses, no evidence requirements."""
    return {"candidates": [{"kind": "investigate", "params": {}}],
            "hypotheses": [], "evidence_requirements": [],
            "problem_decomposition": [], "alternatives_count": 1}


def specificity_score(pipeline_result: dict, markers: list[str]) -> dict:
    """Fraction of sector markers appearing in the generated decomposition,
    research questions or hypotheses. Structural, case-specific."""
    if not markers:
        return {"applicable": False, "score": None, "hits": []}
    haystack = json.dumps(pipeline_result).lower()
    hits = [m for m in markers if m.lower() in haystack]
    return {"applicable": True, "score": len(hits) / len(markers), "hits": hits}


def diversity_score(alternatives: list[dict]) -> dict:
    """Genuinely competing alternatives: distinct kind/action pairs."""
    sigs = {(c.get("kind"), c.get("action")) for c in alternatives}
    return {"candidates": len(alternatives), "distinct": len(sigs),
            "diverse": len(sigs) == len(alternatives) and len(alternatives) >= 2}


def falsifiability_score(hypotheses: list[dict]) -> dict:
    if not hypotheses:
        return {"hypotheses": 0, "with_falsifier": 0, "fraction": 0.0}
    with_f = sum(1 for h in hypotheses if h.get("falsifiers"))
    return {"hypotheses": len(hypotheses), "with_falsifier": with_f,
            "fraction": with_f / len(hypotheses)}


def provenance_clean(pipeline_result: dict) -> bool:
    """No generated claim may be labelled observed."""
    for hyp in pipeline_result.get("hypotheses", []):
        if hyp.get("evidence_class") == "observed":
            return False
    return True


def evaluate_case(case: dict) -> dict:
    result = run_pipeline(case["objective"], venture_id=case["case_id"])
    baseline = trivial_baseline(case["objective"])
    spec = specificity_score(result, case["sector_markers"])
    div = diversity_score(result.get("alternatives", []))
    fals = falsifiability_score(result.get("hypotheses", []))
    # structure comparison: generation vs trivial baseline
    structure_generated = (len(result.get("evidence_requirements", []))
                           + len(result.get("hypotheses", []))
                           + len(result.get("structured_problem", [])))
    structure_baseline = (len(baseline["evidence_requirements"])
                          + len(baseline["hypotheses"])
                          + len(baseline["problem_decomposition"]))
    verdict = {
        "case_id": case["case_id"],
        "pipeline_status": result.get("status"),
        "specificity": spec,
        "diversity": div,
        "falsifiability": fals,
        "provenance_clean": provenance_clean(result),
        "structure_generated": structure_generated,
        "structure_baseline": structure_baseline,
        "beats_baseline_structure": structure_generated > structure_baseline,
    }
    if case.get("expect_abstention_or_weak"):
        verdict["abstention_correct"] = (
            result.get("status") == "abstained"
            or spec["score"] in (None, 0.0) or not spec["hits"])
    return verdict


def run_evaluation(path="eval/business_cases_v1.json") -> dict:
    data = load_cases(path)
    verdicts = [evaluate_case(c) for c in data["cases"]]
    substantive = [v for v in verdicts if v["specificity"]["applicable"]]
    return {"caseset": CASESET, "caseset_sha256": caseset_hash(path),
            "evaluated_at": "first-run",
            "cases": verdicts,
            "aggregate": {
                "cases": len(verdicts),
                "beats_baseline_structure": sum(v["beats_baseline_structure"] for v in verdicts),
                "provenance_clean": sum(1 for v in verdicts if v["provenance_clean"]),
                "mean_specificity": round(sum(v["specificity"]["score"] or 0 for v in substantive)
                                          / max(len(substantive), 1), 3),
                "fully_falsified_hypotheses": sum(1 for v in verdicts
                                                  if v["falsifiability"]["fraction"] == 1.0
                                                  and v["falsifiability"]["hypotheses"] > 0),
                "diverse_alternatives": sum(1 for v in verdicts if v["diversity"]["diverse"]),
            },
            "honesty": "structural evaluation only — no real outcomes, no semantic quality judgment; "
                       "independent review of usefulness remains external"}
