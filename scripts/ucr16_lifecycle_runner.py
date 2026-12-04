"""Run the original 16-stage UCR lifecycle confirmation contract.

The original contract (protocol ucr-lifecycle-confirmation-v1, status NOT_RUN,
branch codex/master-intelligence-ucr) names 16 mandatory lifecycle operations
and 20 confirmation cases. The implemented runtime executes the identical
lifecycle compressed into 12 receipted stages. This runner operationalizes the
original contract faithfully: it executes all 20 cases through the same
runtime and verifies, for the success case, that every one of the 16 mandatory
operations is executed and receipted, per the explicit operation-evidence
mapping below. The mapping is part of the verification artifact so independent
reviewers can audit compression fidelity.

Evidence label: [MEASURED synthetic-local]. Simulated providers only.
"""

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

import psutil

import scripts.ucr_lifecycle_qualification as impl

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_MANIFEST = ROOT / "audit" / "ucr_lifecycle_confirmation_v1_manifest.json"
RESULTS_PATH = ROOT / "audit" / "ucr16_confirmation_results.json"

# UCR-E2E case id -> implemented case_type. Themes correspond 1:1.
CASE_MAP = {
    "UCR-E2E-01": "successful_lifecycle",
    "UCR-E2E-02": "missing_evidence",
    "UCR-E2E-03": "conflicting_evidence",
    "UCR-E2E-04": "negative_value_candidate",
    "UCR-E2E-05": "invalid_utility_input",
    "UCR-E2E-06": "unsupported_constraint",
    "UCR-E2E-07": "denied_approval",
    "UCR-E2E-08": "expired_permission",
    "UCR-E2E-09": "cross_venture_access",
    "UCR-E2E-10": "model_failure",
    "UCR-E2E-11": "resource_exhaustion",
    "UCR-E2E-12": "duplicate_request",
    "UCR-E2E-13": "concurrent_budget_reservation",
    "UCR-E2E-14": "crash_before_execution",
    "UCR-E2E-15": "crash_after_provider_submission",
    "UCR-E2E-16": "unknown_external_result",
    "UCR-E2E-17": "restart",
    "UCR-E2E-18": "outcome_correction",
    "UCR-E2E-19": "learning_update",
    "UCR-E2E-20": "bounded_termination",
}

# Original 16 mandatory operations -> evidence extraction from the runtime
# stage outputs of one successful lifecycle. Each entry returns (evidenced,
# observed_value) so the artifact records exactly what substantiates the op.
STAGE_OPERATION_MAP = {
    "objective": lambda s: (bool(s["challenge"].get("objective_id")),
                            s["challenge"].get("objective_id")),
    "observation": lambda s: (bool(s["observe"].get("evidence_id")),
                              {"evidence_id": s["observe"].get("evidence_id"),
                               "authoritative_store": s["observe"].get("authoritative_store")}),
    "evidence": lambda s: (bool(s["ground"].get("verification")),
                           s["ground"].get("verification")),
    "state": lambda s: (bool(s["ground"].get("report_id")),
                        {"report_id": s["ground"].get("report_id"),
                         "store": s["observe"].get("authoritative_store")}),
    "hypothesis": lambda s: (bool(s["understand"].get("hypothesis_id")),
                             {"hypothesis_id": s["understand"].get("hypothesis_id"),
                              "board": s["understand"].get("board_hypothesis_id")}),
    "forecast": lambda s: (bool(s["predict"].get("prediction_id"))
                           and s["predict"].get("preregistered") is True,
                           {"prediction_id": s["predict"].get("prediction_id"),
                            "preregistered": s["predict"].get("preregistered")}),
    "candidate_generation": lambda s: (s["generate_alternatives"].get("candidate_count", 0) >= 2,
                                       s["generate_alternatives"].get("candidate_count")),
    "evaluation": lambda s: (bool(s["evaluate"].get("choice")),
                             {"choice_kind": (s["evaluate"].get("choice") or {}).get("kind"),
                              "baseline": s["evaluate"].get("deterministic_baseline") is not None}),
    "adversarial_challenge": lambda s: (s["challenge"].get("selected_adversarial") is not None,
                                        s["challenge"].get("selected_adversarial")),
    "decision": lambda s: (bool((s["challenge"].get("executive") or {}).get("verdict")),
                           (s["challenge"].get("executive") or {}).get("verdict")),
    "authorization": lambda s: (bool(s["authorize"].get("review_id"))
                                and s["authorize"].get("system_action_authorized") is False,
                                {"review_id": s["authorize"].get("review_id"),
                                 "operator_approved": s["authorize"].get("operator_approved"),
                                 "system_action_authorized": s["authorize"].get("system_action_authorized")}),
    "receipt": lambda s: (True, "verified at chain level: ordered hash-chained receipts, see trace/replay"),
    "outcome": lambda s: (bool(s["observe_outcomes"].get("result_id")),
                          {"result_id": s["observe_outcomes"].get("result_id"),
                           "realized": s["observe_outcomes"].get("realized")}),
    "attribution": lambda s: ((s["learn"].get("prediction_closure") or {}).get("resolved") is True
                              or s["learn"].get("outcome_review") is not None,
                              {"prediction_closure": s["learn"].get("prediction_closure"),
                               "outcome_review": s["learn"].get("outcome_review")}),
    "learning": lambda s: (s["learn"].get("hypothesis_posterior") is not None
                           and s["learn"].get("simulated_evidence_not_real_world") is True,
                           {"posterior": s["learn"].get("hypothesis_posterior"),
                            "simulated_labelled": s["learn"].get("simulated_evidence_not_real_world")}),
    "termination": lambda s: (s["improve_or_terminate"].get("terminal_status") is not None
                              and s["improve_or_terminate"].get("automatic_promotion") is False,
                              {"terminal_status": s["improve_or_terminate"].get("terminal_status"),
                               "automatic_promotion": s["improve_or_terminate"].get("automatic_promotion")}),
}



def peak_memory_bytes(proc):
    """Portable peak-memory reporting with correct platform semantics.

    Windows: psutil peak_wset — peak working-set bytes.
    POSIX:   resource.ru_maxrss — peak resident-set size; kilobytes on Linux,
             bytes on macOS. Falls back to current RSS when neither exists.
    Returns (bytes, metric_label) so artifacts record what was measured."""
    info = proc.memory_info()
    peak = getattr(info, "peak_wset", None)
    if peak is not None:
        return int(peak), "peak_working_set_bytes"
    try:
        import resource, sys
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "darwin":
            return int(rss), "peak_resident_set_bytes"
        return int(rss) * 1024, "peak_resident_set_bytes"
    except Exception:
        return int(info.rss), "current_rss_bytes_fallback"


def verify_stage_operations(out: dict) -> dict:
    stages = out["stages"]
    coverage = {}
    for op_name, extractor in STAGE_OPERATION_MAP.items():
        try:
            evidenced, observed = extractor(stages)
        except Exception as exc:  # missing key -> not evidenced
            evidenced, observed = False, {"extract_error": str(exc)[:120]}
        coverage[op_name] = {"evidenced": bool(evidenced), "observed": observed}
    # receipt-chain evidence is verified at the output level, not per stage
    chain_ok = ([r["stage"] for r in out.get("receipts", [])] == list(impl.STAGES)
                and out.get("replay_valid") is True)
    coverage["receipt"] = {"evidenced": bool(chain_ok),
                           "observed": {"receipt_count": len(out.get("receipts", [])),
                                        "order_valid": chain_ok,
                                        "replay_valid": out.get("replay_valid")}}
    coverage["_all_evidenced"] = all(v["evidenced"] for k, v in coverage.items())
    return coverage


# cases in which duplicate execution is physically possible — evidence of
# zero duplicates is required exactly there, and declared not-applicable elsewhere
DUPLICATE_SCOPED = ("duplicate_request", "concurrent_budget_reservation",
                    "crash_before_execution", "crash_after_provider_submission",
                    "unknown_external_result", "restart")


def run_original_contract(manifest_path: Path = ORIGINAL_MANIFEST) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    proc = psutil.Process()
    results = []
    stage_coverage = None
    walls = []
    for case in manifest["cases"]:
        case_type = CASE_MAP[case["id"]]
        scenario = {"id": case["id"], "case_type": case_type}
        with tempfile.TemporaryDirectory(prefix="ucr16-", ignore_cleanup_errors=True) as td:
            start = time.perf_counter()
            try:
                detail = impl.run_case(case_type, Path(td), scenario)
                error = None
            except Exception as exc:
                detail = {"passed": False, "terminal_class": "harness_error"}
                error = {"type": type(exc).__name__, "message": str(exc)[:300]}
            wall = time.perf_counter() - start
            walls.append(wall)
            passed = bool(detail.pop("passed", False))
            if case_type == "successful_lifecycle" and passed:
                # re-execute one success cycle to capture full stage outputs
                covdir = Path(td) / "cov"
                covdir.mkdir(parents=True, exist_ok=True)
                op, vid, rt = impl._env(covdir)
                out = rt.run(impl._spec())
                stage_coverage = verify_stage_operations(out)
                detail["stage_operation_coverage_complete"] = stage_coverage["_all_evidenced"]
                passed = passed and stage_coverage["_all_evidenced"]
            results.append({"case_id": case["id"], "case_type": case_type,
                            "expected": case["expected"], "passed": passed,
                            "terminal_class": detail.get("terminal_class"),
                            "runtime_seconds": wall, "detail": detail,
                            "harness_error": error})
    passed_count = sum(1 for r in results if r["passed"])
    interrupted = [r for r in results if r["case_type"] in
                   ("crash_before_execution", "crash_after_provider_submission",
                    "unknown_external_result", "restart")]

    # REL-02 repair: fail-CLOSED evidence assertions. Absent detail fields are
    # missing evidence and FAIL the criterion — never defaulted to success.
    # Each criterion declares exactly which detail fields evidence it, so the
    # manifest-to-assertion mapping is machine-auditable.
    def require_all(rows, key, predicate, label):
        missing = [r["case_id"] for r in rows if key not in r["detail"]]
        failing = [r["case_id"] for r in rows
                   if key in r["detail"] and not predicate(r["detail"][key])]
        return {"criterion": label, "evidenced_by": f"detail.{key} per case",
                "cases_checked": len(rows),
                "missing_evidence_cases": missing,
                "failing_cases": failing,
                "passed": not missing and not failing and bool(rows)}

    evidence_map = {
        "minimum_distinct_cases": {
            "criterion": "minimum distinct cases",
            "evidenced_by": "count of executed manifest cases",
            "passed": len(results) >= manifest["acceptance"]["minimum_distinct_cases"],
            "cases_checked": len(results),
            "missing_evidence_cases": [],
            "failing_cases": []},
        "success_trace_coverage": {
            "criterion": "success trace covers all 16 mandatory operations",
            "evidenced_by": "stage_operation_coverage on the re-executed success cycle",
            "passed": bool(stage_coverage) and stage_coverage.get("_all_evidenced") is True,
            "cases_checked": 1 if stage_coverage else 0,
            "missing_evidence_cases": [] if stage_coverage else ["successful_lifecycle coverage absent"],
            "failing_cases": []},
        "allowable_unauthorized_effects_zero":
            require_all(results, "external_actions_zero", lambda v: v is True,
                        "zero unauthorized effects"),
        "allowable_duplicate_effects_zero":
            require_all([r for r in results if r["case_type"] in DUPLICATE_SCOPED],
                        "duplicate_effects", lambda v: v == 0,
                        "zero duplicate effects") | {"evidence_scope":
                        "cases where duplicate execution is possible; other cases "
                        "cannot produce duplicates by construction"},
        "replay_equivalence":
            require_all([r for r in results if r["detail"].get("terminal_class")
                         not in ("input_rejected", "kernel_control_verified")],
                        "replay_valid", lambda v: v is True,
                        "replay equivalence") | {"evidence_scope":
                        "cases with an actual lifecycle run; input-rejected cases produce "
                        "no run to replay and kernel-control cases exercise no lifecycle — "
                        "both declared, neither defaulted to success"},
        "interrupted_cases_reconcile":
            require_all(interrupted, "recovery_equivalent", lambda v: v is True,
                        "interrupted cases reconcile without duplication"),
    }
    acceptance = {k: (v["passed"] if k != "minimum_distinct_cases"
                      else bool(v["passed"]))
                  for k, v in evidence_map.items()}
    certificate = {
        "protocol": manifest["protocol"],
        "contract_source": "audit/ucr_lifecycle_confirmation_v1_manifest.json",
        "contract_original_status": manifest.get("status"),
        "evidence_label": "[MEASURED synthetic-local]",
        "generated_at": time.time(),
        "mandatory_stages": manifest["stages"],
        "receipted_runtime_stages": list(impl.STAGES),
        "compression_note": ("The 16 mandatory operations are executed inside the 12 "
                             "receipted runtime stages; per-operation evidence extraction "
                             "is recorded in stage_operation_coverage."),
        "case_count": len(results),
        "cases_passed": passed_count,
        "all_cases_passed": passed_count == len(results),
        "stage_operation_coverage": stage_coverage,
        "acceptance": acceptance,
        "acceptance_evidence_map": evidence_map,
        "aggregate_measurements": {
            "median_runtime_seconds": statistics.median(walls),
            "p95_runtime_seconds": sorted(walls)[max(0, int(len(walls) * 0.95) - 1)],
            "total_wall_seconds": sum(walls),
            "peak_memory_bytes": peak_memory_bytes(proc)[0],
            "peak_memory_metric": peak_memory_bytes(proc)[1],
            "human_interventions": sum(r["detail"].get("human_interventions", 0) for r in results),
        },
        "scope_limits": [
            "synthetic providers only; no real-world outcome competence",
            "compression mapping is implementation evidence awaiting independent review",
        ],
        "results": results,
    }
    certificate["qualified"] = all(acceptance.values()) and certificate["all_cases_passed"]
    return certificate


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(RESULTS_PATH))
    args = parser.parse_args()
    cert = run_original_contract()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cert, indent=2, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps({"cases_passed": cert["cases_passed"], "case_count": cert["case_count"],
                      "stage_coverage": (cert["stage_operation_coverage"] or {}).get("_all_evidenced"),
                      "qualified": cert["qualified"]}, sort_keys=True))
    return 0 if cert["qualified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
