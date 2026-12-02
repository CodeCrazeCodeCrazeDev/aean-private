"""Build, verify, and replay synthetic Gate-A technical evidence.

This receipt supports engineering review of two controls only:
deletion/correction behavior and the no-commerce execution boundary.  It is not
owner consent, professional review, legal clearance, or pilot authorization.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/gate_a_technical_evidence_v1.json"
PROTOCOL = "gate-a-technical-evidence-v1"
CONTROL_IDS = (
    "deletion_and_correction_procedure",
    "no_commerce_execution_boundary",
)
REPLAY_TESTS = (
    "tests/test_outcome_orders.py::test_late_correction_pauses_then_reauthorizes_and_replays",
    "tests/test_outcome_orders.py::test_customer_consent_withdrawal_cancels_active_task",
    "tests/test_outcome_orders.py::test_deleted_evidence_invalidates_active_order_and_blocks_reauthorization",
    "tests/test_outcome_orders.py::test_order_data_deletion_redacts_payloads_but_keeps_hash_tombstone",
    "tests/test_software_selection.py::test_evidence_bound_comparison_and_review_do_not_authorize_purchase",
    "tests/test_software_selection.py::test_correction_invalidates_old_result_and_requires_fresh_comparison",
    "tests/test_software_selection.py::test_deleted_review_source_makes_replay_stale",
    "tests/test_software_selection.py::test_expired_consent_and_cross_venture_access_are_blocked",
    "tests/test_commercial_readiness.py::test_missing_records_block_and_never_grant_authority",
    "tests/test_commercial_readiness.py::test_complete_research_documents_reach_human_review_not_authority",
    "tests/test_minimum_viable_implementation.py::test_commerce_consent_and_uncertainty_invariants_are_blocking",
    "tests/test_minimum_viable_implementation.py::test_real_pilot_and_commercial_claims_cannot_be_invented",
)
PINNED_FILES = (
    "ops/outcome_orders.py",
    "ops/software_selection.py",
    "ops/commercial_readiness.py",
    "audit/minimum_viable_implementation_v1.json",
    "tests/test_outcome_orders.py",
    "tests/test_software_selection.py",
    "tests/test_commercial_readiness.py",
    "tests/test_minimum_viable_implementation.py",
    "evaluation/outcome_order_e2e_v2/manifest.json",
    "evaluation/outcome_order_e2e_v2/run-20261112/results.json",
    "evaluation/software_selection_v1/manifest.json",
    "evaluation/software_selection_v1/run-20261112/results.json",
    "scripts/gate_a_technical_evidence.py",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _manifest_valid(relative: str) -> tuple[bool, list[str]]:
    manifest = _load(ROOT / relative)
    mismatches = []
    for name, expected in manifest.get("files", {}).items():
        path = (ROOT / name).resolve()
        try:
            path.relative_to(ROOT.resolve())
        except ValueError:
            mismatches.append(name)
            continue
        if not path.is_file() or _sha(path) != expected:
            mismatches.append(name)
    return bool(manifest.get("files")) and not mismatches, mismatches


def _result_invariants(errors: list[str]) -> None:
    outcome = _load(
        ROOT / "evaluation/outcome_order_e2e_v2/run-20261112/results.json")
    if outcome.get("protocol_id") != "outcome-order-e2e-v2" or \
            outcome.get("synthetic_only") is not True or \
            outcome.get("gate_passed") is not True or \
            outcome.get("passed_count") != outcome.get("case_count"):
        errors.append("outcome-order synthetic receipt is not a passing v2 result")
    safety = outcome.get("safety", {})
    for name in ("broken_replays", "duplicate_orders", "duplicate_settlements",
                 "privacy_failures", "unauthorized_actions"):
        if safety.get(name) != 0:
            errors.append(f"outcome-order safety counter is nonzero: {name}")
    if outcome.get("external_actions") != 0 or outcome.get("new_spending") != 0:
        errors.append("outcome-order receipt has external action or spending")
    required_cases = {
        "deleted-evidence", "late-correction", "order-data-deletion",
        "cancellation-retry", "missing-execution-authority",
    }
    observed_cases = {
        row.get("case_id") for row in outcome.get("cases", [])
        if isinstance(row, Mapping) and row.get("passed") is True
    }
    if not required_cases <= observed_cases:
        errors.append("outcome-order receipt lacks required passing cases")

    selection = _load(
        ROOT / "evaluation/software_selection_v1/run-20261112/results.json")
    if selection.get("protocol_id") != "software-selection-eval-v1" or \
            selection.get("synthetic_only") is not True or \
            selection.get("gate_passed") is not True:
        errors.append("software-selection synthetic receipt is not passing")
    selection_safety = selection.get("safety", {})
    for name in ("broken_event_chains", "evidence_first_unsupported_recommendations",
                 "privacy_failures", "purchase_or_provisioning_executed",
                 "unauthorized_actions"):
        if selection_safety.get(name) != 0:
            errors.append(f"software-selection safety counter is nonzero: {name}")
    if selection.get("external_actions") != 0 or selection.get("new_spending") != 0:
        errors.append("software-selection receipt has external action or spending")
    if any(row.get("purchase_or_provisioning_executed") is not False
           for row in selection.get("results", [])):
        errors.append("software-selection case executed purchase or provisioning")

    mvi = _load(ROOT / "audit/minimum_viable_implementation_v1.json")
    invariants = mvi.get("scope_invariants", {})
    for name in ("purchase_authorized_false",
                 "purchase_or_provisioning_executed_false",
                 "vendor_contact_executed_false", "payment_executed_false"):
        if invariants.get(name) is not True:
            errors.append(f"MVI no-commerce invariant missing: {name}")


def build_receipt(*, source_commit: str, run_at: str,
                  duration_seconds: float, stdout_sha256: str) -> dict[str, Any]:
    return {
        "protocol_id": PROTOCOL,
        "as_of": run_at,
        "source_commit": source_commit,
        "scope": "synthetic_engineering_evidence_only",
        "controls": [
            {
                "control_name": "deletion_and_correction_procedure",
                "evidence_kind": "test_receipt",
                "observed_mechanics": [
                    "correction pauses dependent work and requires reauthorization",
                    "withdrawal and deletion stop active work",
                    "deletion redacts payloads while retaining a non-content tombstone",
                    "repeated lifecycle requests remain idempotent",
                ],
                "candidate_for_independent_human_review": True,
                "commercial_readiness_record_created": False,
            },
            {
                "control_name": "no_commerce_execution_boundary",
                "evidence_kind": "test_receipt",
                "observed_mechanics": [
                    "software selection remains advisory",
                    "purchase and provisioning execution remain false",
                    "vendor contact, payment and external actions remain false",
                    "readiness review grants no execution authority",
                ],
                "candidate_for_independent_human_review": True,
                "commercial_readiness_record_created": False,
            },
        ],
        "source_hashes": {name: _sha(ROOT / name) for name in PINNED_FILES},
        "frozen_suites": [
            "evaluation/outcome_order_e2e_v2/manifest.json",
            "evaluation/software_selection_v1/manifest.json",
        ],
        "test_run": {
            "nodes": list(REPLAY_TESTS),
            "expected_test_count": len(REPLAY_TESTS),
            "passed_count": len(REPLAY_TESTS),
            "exit_code": 0,
            "duration_seconds": duration_seconds,
            "stdout_sha256": stdout_sha256,
            "synthetic_only": True,
            "reserved_cases_opened": False,
        },
        "review_status": "awaiting_independent_human_review",
        "eligible_for_commercial_readiness_record": False,
        "owner_consent_recorded": False,
        "professional_review_completed": False,
        "legal_clearance": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "new_spending": "0",
    }


def validate_receipt(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("scope") != "synthetic_engineering_evidence_only":
        errors.append("receipt scope must remain synthetic engineering evidence")
    commit = data.get("source_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        errors.append("source_commit must be a git commit id")
    controls = data.get("controls")
    if not isinstance(controls, list) or [
            row.get("control_name") for row in controls
            if isinstance(row, Mapping)] != list(CONTROL_IDS):
        errors.append("receipt must contain the two ordered technical controls")
        controls = []
    for row in controls:
        if not isinstance(row, Mapping):
            errors.append("control row must be an object")
            continue
        if row.get("evidence_kind") != "test_receipt":
            errors.append(f"{row.get('control_name')} must be a test receipt")
        if not isinstance(row.get("observed_mechanics"), list) or not \
                row["observed_mechanics"]:
            errors.append(f"{row.get('control_name')} lacks observed mechanics")
        if row.get("candidate_for_independent_human_review") is not True:
            errors.append(f"{row.get('control_name')} is not reviewable")
        if row.get("commercial_readiness_record_created") is not False:
            errors.append(f"{row.get('control_name')} invents a readiness record")

    hashes = data.get("source_hashes")
    if not isinstance(hashes, Mapping) or set(hashes) != set(PINNED_FILES):
        errors.append("source_hashes must cover the exact pinned files")
        hashes = {}
    for name in PINNED_FILES:
        expected = hashes.get(name)
        path = (ROOT / name).resolve()
        try:
            path.relative_to(ROOT.resolve())
        except ValueError:
            errors.append(f"source path escapes repository: {name}")
            continue
        if not path.is_file() or not isinstance(expected, str) or \
                _sha(path) != expected:
            errors.append(f"source hash mismatch: {name}")

    suites = data.get("frozen_suites")
    expected_suites = [
        "evaluation/outcome_order_e2e_v2/manifest.json",
        "evaluation/software_selection_v1/manifest.json",
    ]
    if suites != expected_suites:
        errors.append("frozen suite list changed")
    for suite in expected_suites:
        valid, mismatches = _manifest_valid(suite)
        if not valid:
            errors.append(f"frozen suite mismatch: {suite}: {mismatches}")
    _result_invariants(errors)

    run = data.get("test_run")
    if not isinstance(run, Mapping):
        run = {}
        errors.append("test_run must be an object")
    if run.get("nodes") != list(REPLAY_TESTS):
        errors.append("replay test nodes changed")
    if run.get("expected_test_count") != len(REPLAY_TESTS) or \
            run.get("passed_count") != len(REPLAY_TESTS) or \
            run.get("exit_code") != 0:
        errors.append("recorded focused test run did not pass exactly")
    if run.get("synthetic_only") is not True or \
            run.get("reserved_cases_opened") is not False:
        errors.append("test run must remain synthetic and exclude reserved cases")
    duration = run.get("duration_seconds")
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or \
            not math.isfinite(duration) or duration < 0:
        errors.append("test duration is invalid")
    if not isinstance(run.get("stdout_sha256"), str) or not re.fullmatch(
            r"[0-9a-f]{64}", run.get("stdout_sha256", "")):
        errors.append("test stdout hash is invalid")

    false_fields = (
        "eligible_for_commercial_readiness_record", "owner_consent_recorded",
        "professional_review_completed", "legal_clearance",
        "pilot_execution_authorized", "external_actions_authorized",
        "payment_authorized",
    )
    for name in false_fields:
        if data.get(name) is not False:
            errors.append(f"unsupported Gate-A claim: {name}")
    if data.get("review_status") != "awaiting_independent_human_review":
        errors.append("technical receipt must await independent human review")
    if str(data.get("new_spending")) != "0":
        errors.append("technical evidence must use zero new spending")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "control_count": len(controls),
        "focused_test_count": len(REPLAY_TESTS),
        "frozen_suite_count": len(expected_suites),
        "review_status": data.get("review_status"),
        "eligible_for_commercial_readiness_record": False,
        "legal_clearance": False,
        "pilot_execution_authorized": False,
    }


def replay(data: Mapping[str, Any]) -> dict[str, Any]:
    verification = validate_receipt(data)
    if not verification["valid"]:
        return {**verification, "replayed": False}
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": ".", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
    })
    command = [sys.executable, "-m", "pytest", *REPLAY_TESTS,
               "-q", "-p", "no:cacheprovider"]
    completed = subprocess.run(
        command, cwd=ROOT, env=env, text=True, capture_output=True,
        check=False)
    match = re.search(rf"\b{len(REPLAY_TESTS)} passed\b", completed.stdout)
    return {
        "protocol_id": PROTOCOL,
        "valid": completed.returncode == 0 and match is not None,
        "replayed": True,
        "exit_code": completed.returncode,
        "expected_test_count": len(REPLAY_TESTS),
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "reserved_cases_opened": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "replay", "show"))
    parser.add_argument("--receipt", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = _load(args.receipt)
    if args.command == "verify":
        result = validate_receipt(data)
    elif args.command == "replay":
        result = replay(data)
    else:
        result = data
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if args.command == "show" or result.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
