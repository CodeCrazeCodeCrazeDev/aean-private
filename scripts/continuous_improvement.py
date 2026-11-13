"""Validate AEAN's D10 continuous-improvement control contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/continuous_improvement_v1.json"
PROTOCOL = "continuous-improvement-v1"
CYCLE_IDS = (
    "observe", "identify_anomaly_or_opportunity", "verify_evidence",
    "define_research_question", "form_competing_hypotheses",
    "establish_baselines", "lock_evaluation_protocol",
    "design_controlled_experiment", "implement_candidate_change", "run_tests",
    "measure_statistical_and_economic_effect", "perform_adversarial_review",
    "replicate_results", "check_safety_and_regressions", "approve_or_reject",
    "deploy_gradually", "monitor_real_outcomes", "retain_or_rollback",
)
REQUIREMENT_IDS = (
    "precise_hypothesis", "supporting_evidence", "reproducible_experiment",
    "unchanged_baseline", "explicit_acceptance_criteria",
    "failure_conditions", "independent_evaluation", "rollback_procedure",
)
GATE_IDS = (
    "evidence_gate", "protocol_freeze_gate", "implementation_gate",
    "evaluation_gate", "replication_gate", "safety_regression_gate",
    "authorization_gate", "canary_gate", "monitoring_gate", "rollback_gate",
)
LIFECYCLE = (
    "proposed", "evidence_ready", "protocol_frozen", "implemented",
    "evaluated", "replicated", "approved", "canary", "active", "demoted",
    "rolled_back", "rejected",
)


def _paths(rows, errors, root: Path) -> None:
    for row in rows:
        for rel in row.get("current_implementations", []):
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"implementation path escapes repository: {rel}")
                continue
            if not path.exists():
                errors.append(f"implementation path missing: {rel}")


def validate_improvement(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported continuous-improvement protocol")
    if data.get("self_modifying_authority") is not False:
        errors.append("learning system cannot have self-modifying authority")
    if data.get("external_deployment_authorized") is not False:
        errors.append("D10 contract cannot authorize external deployment")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")

    cycle = data.get("cycle")
    if not isinstance(cycle, list):
        errors.append("improvement cycle must be a list")
        cycle = []
    ids = []
    for index, step in enumerate(cycle):
        if not isinstance(step, Mapping):
            errors.append("cycle step must be an object")
            continue
        ids.append(step.get("id"))
        if step.get("order") != index + 1:
            errors.append(f"cycle step {step.get('id')} has wrong order")
        for field in ("input", "output", "gate", "failure_handling",
                      "current_implementations"):
            if field not in step or step[field] in (None, "", []):
                errors.append(f"cycle step {step.get('id')} lacks {field}")
    if tuple(ids) != CYCLE_IDS:
        errors.append("continuous-improvement cycle is incomplete or reordered")
    _paths(cycle, errors, root)

    requirements = data.get("candidate_requirements")
    if not isinstance(requirements, list):
        errors.append("candidate requirements must be a list")
        requirements = []
    if tuple(row.get("id") for row in requirements) != REQUIREMENT_IDS:
        errors.append("candidate requirement set is incomplete")
    for row in requirements:
        if not isinstance(row.get("required_record"), str) or not row["required_record"]:
            errors.append(f"candidate requirement {row.get('id')} lacks record")
        if row.get("missing_policy") != "block":
            errors.append(f"candidate requirement {row.get('id')} must block when missing")

    gates = data.get("gates")
    if not isinstance(gates, list):
        errors.append("gates must be a list")
        gates = []
    if tuple(row.get("id") for row in gates) != GATE_IDS:
        errors.append("improvement gate set is incomplete")
    for row in gates:
        for field in ("checks", "pass_state", "fail_state", "authority"):
            if field not in row or row[field] in (None, "", []):
                errors.append(f"gate {row.get('id')} lacks {field}")
        if row.get("authority") == "candidate":
            errors.append(f"candidate cannot authorize gate {row.get('id')}")

    lifecycle = data.get("candidate_lifecycle")
    if not isinstance(lifecycle, Mapping):
        errors.append("candidate lifecycle is missing")
        lifecycle = {}
    if tuple(lifecycle.get("states", [])) != LIFECYCLE:
        errors.append("candidate lifecycle states are incomplete")
    if lifecycle.get("candidate_can_promote_itself") is not False:
        errors.append("candidate cannot promote itself")
    if lifecycle.get("candidate_can_change_evaluation_after_freeze") is not False:
        errors.append("candidate cannot change evaluation after freeze")
    if lifecycle.get("rollback_restores_pinned_prior_version") is not True:
        errors.append("rollback must restore a pinned prior version")
    if lifecycle.get("history_is_append_only") is not True:
        errors.append("candidate history must be append-only")

    controls = data.get("deployment_controls")
    if not isinstance(controls, Mapping):
        errors.append("deployment controls are missing")
        controls = {}
    for key in (
        "independent_kernel_authorization", "human_approval",
        "version_pin", "artifact_hash", "config_hash", "data_manifest_hash",
        "canary_scope", "budget_limit", "time_limit", "kill_switch",
        "monitoring_plan", "rollback_test", "idempotent_release_command",
    ):
        if controls.get(key) is not True:
            errors.append(f"deployment control missing: {key}")
    for key in ("candidate_can_modify_safety_policy",
                "candidate_can_increase_financial_authority",
                "candidate_can_bypass_validation"):
        if controls.get(key) is not False:
            errors.append(f"deployment prohibition missing: {key}")

    regression = data.get("regression_and_forgetting")
    if not isinstance(regression, Mapping):
        errors.append("regression/forgetting contract is missing")
        regression = {}
    for key in (
        "fresh_withheld_suite", "frozen_legacy_suite", "safety_suite",
        "privacy_authority_suite", "cost_latency_suite", "rollback_replay",
        "regression_blocks_promotion", "material_post_release_regression_demotes",
    ):
        if regression.get(key) is not True:
            errors.append(f"regression invariant missing: {key}")

    monitoring = data.get("monitoring")
    if not isinstance(monitoring, Mapping):
        errors.append("monitoring contract is missing")
        monitoring = {}
    for key in ("prediction_outcome_pairing", "delayed_harm",
                "drift_or_scope_change", "human_review_load", "cost",
                "unauthorized_attempts", "privacy_failures", "reopen_dependents"):
        if monitoring.get(key) is not True:
            errors.append(f"monitoring field missing: {key}")
    if monitoring.get("missing_monitoring_data_policy") != "unknown_and_no_expansion":
        errors.append("missing monitoring data must block expansion")

    records = data.get("required_records")
    if not isinstance(records, list) or not records:
        errors.append("required improvement records are missing")
        records = []
    record_ids = set()
    for row in records:
        if not isinstance(row, Mapping) or not isinstance(row.get("id"), str):
            errors.append("invalid required improvement record")
            continue
        record_ids.add(row["id"])
        if not isinstance(row.get("fields"), list) or not row["fields"]:
            errors.append(f"record {row['id']} lacks fields")
        if not isinstance(row.get("current_implementations"), list):
            errors.append(f"record {row['id']} lacks implementations")
    needed_records = {
        "improvement_proposal", "frozen_protocol", "evaluation_receipt",
        "adversarial_review", "replication_receipt", "release_decision",
        "deployment_receipt", "monitoring_event", "rollback_receipt",
    }
    if record_ids != needed_records:
        errors.append("required improvement record set is incomplete")
    _paths(records, errors, root)

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current D10 decision is missing")
        decision = {}
    for unsupported in (
        "production_candidate_monitoring_qualified",
        "independent_real_outcome_replication_complete",
        "automatic_model_promotion_enabled", "autonomous_policy_rewrite_enabled",
        "external_deployment_authorized", "scale_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported D10 claim: {unsupported}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "cycle_step_count": len(cycle),
        "candidate_requirement_count": len(requirements),
        "gate_count": len(gates),
        "lifecycle_state_count": len(lifecycle.get("states", [])),
        "required_record_count": len(records),
        "self_modifying_authority": False,
        "automatic_model_promotion_enabled": False,
        "external_deployment_authorized": False,
        "production_candidate_monitoring_qualified": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_improvement(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
