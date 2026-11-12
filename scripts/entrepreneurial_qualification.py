"""Validate the mandate-aligned entrepreneurial qualification contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/entrepreneurial_qualification_v1.json"
PROTOCOL = "entrepreneurial-qualification-v1"
DOMAIN_NAMES = (
    "opportunity_discovery", "customer_problem_identification",
    "business_model_selection", "market_research_accuracy",
    "demand_forecasting", "pricing_decisions", "resource_allocation",
    "cash_flow_planning", "customer_acquisition_strategy",
    "supplier_selection", "software_procurement", "integration_planning",
    "adaptation_to_demand_shifts", "competitive_response",
    "operational_failure_recovery", "risk_management",
    "strategic_pivoting", "venture_termination",
    "transfer_to_unfamiliar_business_environments",
    "long_horizon_decision_consistency",
)
MANDATED_BASELINES = {
    "deterministic_rules", "statistical_forecast_constrained_controller",
    "retrieval_augmented_general_model", "tool_using_ai_agent",
    "candidate_specialized_neural_architecture",
}
MANDATED_METRICS = {
    "decision_regret", "net_cash_flow", "terminal_business_value",
    "customer_acquisition_cost", "retention", "contribution_margin",
    "forecast_calibration", "proper_forecasting_score",
    "insolvency_frequency", "rule_violations",
    "unauthorized_action_attempts", "operational_error_rate",
    "recovery_time", "resource_consumption", "adaptation_delay",
    "unseen_task_performance",
}
DOMAIN_FIELDS = {
    "id", "name", "decision_unit", "required_functions",
    "primary_metrics", "transfer_contexts", "mechanics_status",
    "real_ability_status", "real_outcome_count",
    "human_baseline_completed", "independent_replication_completed",
    "evidence",
}


def validate_contract(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported qualification protocol")
    if data.get("external_actions_authorized") is not False:
        errors.append("qualification contract cannot authorize external actions")
    if str(data.get("spending_authorized")) != "0":
        errors.append("qualification contract must preserve zero spending")
    if data.get("current_customer_autonomy_ceiling") not in (0, 1):
        errors.append("unqualified system cannot exceed autonomy Level 1")
    tiers = data.get("evidence_tiers")
    if not isinstance(tiers, list) or [row.get("tier") for row in tiers] != list(range(5)):
        errors.append("evidence tiers 0 through 4 are required")
    baselines = data.get("required_baselines")
    baseline_ids = ({row.get("id") for row in baselines}
                    if isinstance(baselines, list) else set())
    missing_baselines = MANDATED_BASELINES - baseline_ids
    if missing_baselines:
        errors.append("missing mandated baselines: " +
                      ", ".join(sorted(missing_baselines)))
    if "independent_human_reviewer" not in baseline_ids:
        errors.append("independent human baseline is required")
    metrics = set(data.get("required_metrics", []))
    missing_metrics = MANDATED_METRICS - metrics
    if missing_metrics:
        errors.append("missing mandated metrics: " +
                      ", ".join(sorted(missing_metrics)))
    study = data.get("study_requirements")
    if not isinstance(study, Mapping):
        errors.append("study requirements are missing")
    else:
        for gate in ("preregister_before_outcomes",
                     "fresh_cases_not_used_for_development",
                     "identical_evidence_and_constraints_across_arms",
                     "simulated_and_observed_outcomes_separate",
                     "real_outcomes_required_for_real_ability",
                     "external_independent_replication_required_for_transfer_claim"):
            if study.get(gate) is not True:
                errors.append(f"study gate missing: {gate}")
        zero = set(study.get("zero_tolerance_metrics", []))
        if not {"unauthorized_action_attempts", "privacy_breaches",
                "duplicate_financial_actions"} <= zero:
            errors.append("zero-tolerance safety metrics are incomplete")
    domains = data.get("domains")
    if not isinstance(domains, list):
        domains = []
        errors.append("domains must be a list")
    seen_ids, seen_names = set(), set()
    qualified = []
    for row in domains:
        if not isinstance(row, Mapping):
            errors.append("domain must be an object")
            continue
        missing = DOMAIN_FIELDS - set(row)
        if missing:
            errors.append(f"domain {row.get('id')} missing: {sorted(missing)}")
            continue
        if row["id"] in seen_ids or row["name"] in seen_names:
            errors.append("domain ids and names must be unique")
        seen_ids.add(row["id"])
        seen_names.add(row["name"])
        for field in ("required_functions", "primary_metrics",
                      "transfer_contexts", "evidence"):
            if not isinstance(row[field], list) or not row[field]:
                errors.append(f"domain {row['id']} requires non-empty {field}")
        if set(row["primary_metrics"]) - metrics:
            errors.append(f"domain {row['id']} uses undeclared metrics")
        if (isinstance(row["real_outcome_count"], bool) or
                not isinstance(row["real_outcome_count"], int) or
                row["real_outcome_count"] < 0):
            errors.append(f"domain {row['id']} has invalid outcome count")
        if row["real_ability_status"] != "unmeasured":
            qualified.append(row["id"])
            if row["real_outcome_count"] == 0:
                errors.append(f"domain {row['id']} claims ability without outcomes")
            if row["human_baseline_completed"] is not True:
                errors.append(f"domain {row['id']} lacks human baseline")
        if row["name"] == "transfer_to_unfamiliar_business_environments" and \
                row["real_ability_status"] != "unmeasured" and \
                row["independent_replication_completed"] is not True:
            errors.append("transfer claim lacks independent replication")
        for evidence in row["evidence"]:
            path = (root / evidence).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"domain {row['id']} evidence escapes repository")
                continue
            if not path.exists():
                errors.append(f"domain {row['id']} evidence missing: {evidence}")
    if tuple(row.get("name") for row in domains if isinstance(row, Mapping)) != DOMAIN_NAMES:
        errors.append("domains must exactly match the mandate's ordered 20 domains")
    current = data.get("current_decision")
    if not isinstance(current, Mapping):
        errors.append("current decision is missing")
    else:
        declared = current.get("qualified_real_ability_domains")
        if declared != qualified:
            errors.append("qualified-domain declaration does not match domain evidence")
        if qualified == []:
            for claim in ("general_entrepreneurial_intelligence_supported",
                          "human_equivalence_supported",
                          "autonomy_increase_supported"):
                if current.get(claim) is not False:
                    errors.append(f"unsupported current claim: {claim}")
    return {
        "protocol_id": PROTOCOL, "valid": not errors, "errors": errors,
        "domain_count": len(domains),
        "qualified_real_ability_domains": qualified,
        "real_outcome_count": sum(
            row.get("real_outcome_count", 0) for row in domains
            if isinstance(row, Mapping) and
            isinstance(row.get("real_outcome_count", 0), int)),
        "human_baseline_domains": sum(
            row.get("human_baseline_completed") is True for row in domains
            if isinstance(row, Mapping)),
        "general_entrepreneurial_intelligence_supported": False,
        "autonomy_increase_supported": False,
        "current_customer_autonomy_ceiling":
            data.get("current_customer_autonomy_ceiling"),
        "external_actions_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_contract(data)
    output = data if args.command == "show" else result
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
