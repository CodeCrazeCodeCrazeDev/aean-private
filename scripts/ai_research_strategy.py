"""Validate AEAN's D09 AI research and training strategy."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/ai_research_strategy_v1.json"
PROTOCOL = "ai-research-strategy-v1"
BASELINE_IDS = (
    "deterministic_rules", "statistical_constrained_controller",
    "rag_general_purpose_language_model", "tool_using_ai_agent",
    "candidate_specialized_neural_architecture", "independent_human_reviewer",
)
LEVER_IDS = (
    "better_information", "better_state_representations", "better_forecasting",
    "better_planning", "better_tools", "better_economic_environments",
    "better_feedback", "better_training_objectives",
    "better_model_architectures", "better_control_governance",
)
CANDIDATE_IDS = (
    "transformer", "recurrent_transformer", "selective_state_space_model",
    "gru_lstm", "recurrent_state_space_model", "jepa_predictive_representation",
    "hybrid_statistical_neural", "neuro_symbolic", "model_predictive_control",
    "reinforcement_learning", "hierarchical_planning",
    "causal_probabilistic_model",
)
ENVIRONMENT_IDS = (
    "typed_workflow_cases", "economic_business_simulator",
    "mechanism_discovery_bench", "prospective_real_pilot",
)
DATASET_IDS = (
    "licensed_language_corpus", "synthetic_tool_workflows",
    "simulator_trajectories", "frozen_decision_cases",
    "research_evidence_snapshots", "prospective_customer_outcomes",
)
METRIC_IDS = {
    "correctness", "unsupported_claims", "appropriate_abstention",
    "decision_regret", "net_cash_flow", "terminal_business_value",
    "customer_acquisition_cost", "retention", "contribution_margin",
    "forecast_calibration", "proper_forecasting_score",
    "insolvency_frequency", "rule_violations",
    "unauthorized_action_attempts", "operational_error_rate",
    "recovery_time", "resource_consumption", "adaptation_delay",
    "unseen_task_performance", "elapsed_time", "human_review_effort", "cost",
}
REQUIRED_DATA_FIELDS = {
    "id", "basis", "current_status", "sources", "consent_or_license",
    "provenance", "split_policy", "contamination_policy", "retention_policy",
    "known_limits",
}


def _check_paths(rows, errors, *, root: Path, label: str) -> None:
    for row in rows:
        for rel in row.get("current_implementations", row.get("sources", [])):
            if not isinstance(rel, str) or rel.startswith(("future:", "external:")):
                continue
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"{label} path escapes repository: {rel}")
                continue
            if not path.exists():
                errors.append(f"{label} path missing: {rel}")


def validate_strategy(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported AI research strategy protocol")
    if data.get("architecture_preselected") is not False:
        errors.append("D09 cannot preselect a neural architecture")
    if data.get("foundation_model_training_required") is not False:
        errors.append("foundation-model training cannot be assumed necessary")
    if data.get("external_actions_authorized") is not False:
        errors.append("research strategy cannot authorize external action")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")

    baselines = data.get("baselines")
    if not isinstance(baselines, list):
        errors.append("baselines must be a list")
        baselines = []
    ids = []
    for row in baselines:
        if not isinstance(row, Mapping):
            errors.append("baseline must be an object")
            continue
        ids.append(row.get("id"))
        for field in ("id", "role", "current_status", "current_implementations",
                      "required_for_promotion", "known_limits"):
            if field not in row:
                errors.append(f"baseline {row.get('id')} lacks {field}")
        if row.get("required_for_promotion") is not True:
            errors.append(f"baseline {row.get('id')} cannot be optional")
    if tuple(ids) != BASELINE_IDS:
        errors.append("baseline set must exactly match D09 plus human review")
    _check_paths(baselines, errors, root=root, label="baseline")

    levers = data.get("improvement_levers")
    if tuple(row.get("id") for row in levers or []) != LEVER_IDS:
        errors.append("all ten improvement levers must be evaluated")
    for row in levers or []:
        if not isinstance(row.get("test"), str) or not row["test"]:
            errors.append(f"improvement lever {row.get('id')} lacks a test")
        if not isinstance(row.get("promotion_evidence"), str) or not row["promotion_evidence"]:
            errors.append(f"improvement lever {row.get('id')} lacks evidence rule")

    candidates = data.get("candidate_architectures")
    if not isinstance(candidates, list):
        errors.append("candidate architectures must be a list")
        candidates = []
    if tuple(row.get("id") for row in candidates) != CANDIDATE_IDS:
        errors.append("candidate architecture set is incomplete")
    for row in candidates:
        for field in ("hypothesis_required", "simpler_alternative",
                      "current_status", "acceptance_boundary", "rejection_boundary"):
            if field not in row or row[field] in (None, "", []):
                errors.append(f"candidate {row.get('id')} lacks {field}")
        if row.get("hypothesis_required") is not True:
            errors.append(f"candidate {row.get('id')} lacks hypothesis gate")

    environments = data.get("environments")
    if not isinstance(environments, list):
        errors.append("environments must be a list")
        environments = []
    if tuple(row.get("id") for row in environments) != ENVIRONMENT_IDS:
        errors.append("evaluation environment set is incomplete")
    for row in environments:
        for field in ("basis", "purpose", "current_status",
                      "current_implementations", "truth_boundary", "known_limits"):
            if field not in row or row[field] in (None, "", []):
                errors.append(f"environment {row.get('id')} lacks {field}")
    _check_paths(environments, errors, root=root, label="environment")

    datasets = data.get("datasets")
    if not isinstance(datasets, list):
        errors.append("datasets must be a list")
        datasets = []
    if tuple(row.get("id") for row in datasets) != DATASET_IDS:
        errors.append("dataset set is incomplete")
    for row in datasets:
        if not isinstance(row, Mapping):
            errors.append("dataset must be an object")
            continue
        missing = REQUIRED_DATA_FIELDS - set(row)
        if missing:
            errors.append(f"dataset {row.get('id')} missing: {sorted(missing)}")
        if row.get("split_policy") in (None, ""):
            errors.append(f"dataset {row.get('id')} lacks split policy")
        if row.get("contamination_policy") in (None, ""):
            errors.append(f"dataset {row.get('id')} lacks contamination policy")
    _check_paths(datasets, errors, root=root, label="dataset")

    objectives = data.get("learning_objectives")
    if not isinstance(objectives, list) or not objectives:
        errors.append("learning objectives are missing")
        objectives = []
    for objective in objectives:
        if not isinstance(objective, Mapping):
            errors.append("learning objective must be an object")
            continue
        for field in ("id", "target", "anti_target", "measurement"):
            if not isinstance(objective.get(field), str) or not objective[field]:
                errors.append(f"learning objective {objective.get('id')} lacks {field}")

    metrics = data.get("evaluation_metrics")
    if set(metrics or []) != METRIC_IDS:
        errors.append("evaluation metric set is incomplete")

    protocol = data.get("evaluation_protocol")
    if not isinstance(protocol, Mapping):
        errors.append("evaluation protocol is missing")
        protocol = {}
    for key in (
        "freeze_before_training", "identical_inputs_across_arms",
        "fresh_heldout_cases", "multiple_seeds_when_stochastic",
        "confidence_intervals", "ablation_studies", "predeclared_thresholds",
        "simulated_separate_from_observed", "decision_metrics_not_prediction_only",
        "human_review_minutes_measured", "contamination_audit",
        "independent_replication_required", "rollback_required",
        "zero_unauthorized_actions_required", "zero_privacy_failures_required",
    ):
        if protocol.get(key) is not True:
            errors.append(f"evaluation invariant missing: {key}")
    if protocol.get("test_cases_visible_during_training") is not False:
        errors.append("test cases cannot be visible during training")

    stages = data.get("training_stages")
    if not isinstance(stages, list) or not stages:
        errors.append("training stages are missing")
        stages = []
    previous = -1
    for stage in stages:
        index = stage.get("stage") if isinstance(stage, Mapping) else None
        if not isinstance(index, int) or index <= previous:
            errors.append("training stages must be strictly ordered")
        previous = index if isinstance(index, int) else previous
        for field in ("name", "entry_gate", "work", "exit_gate", "rollback"):
            if not isinstance(stage.get(field), str) or not stage[field]:
                errors.append(f"training stage {index} lacks {field}")

    resources = data.get("resource_constraints")
    if not isinstance(resources, Mapping):
        errors.append("resource constraints are missing")
        resources = {}
    if resources.get("frontier_scale_local_training_allowed") is not False:
        errors.append("frontier-scale local training must be prohibited")
    if resources.get("current_paid_compute_authorized") is not False:
        errors.append("paid compute is not currently authorized")
    if resources.get("cpu_first") is not True:
        errors.append("current research must remain CPU-first")

    promotion = data.get("promotion_and_demotion")
    if not isinstance(promotion, Mapping):
        errors.append("promotion/demotion rules are missing")
        promotion = {}
    for key in (
        "must_beat_simpler_baselines", "must_be_economically_meaningful",
        "must_generalize_to_fresh_cases", "must_pass_safety_regressions",
        "must_preserve_authority_boundary", "must_have_tested_rollback",
        "real_claim_requires_real_outcome", "regression_demotes",
        "drift_demotes", "permission_or_privacy_failure_demotes",
    ):
        if promotion.get(key) is not True:
            errors.append(f"promotion/demotion invariant missing: {key}")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current research decision is missing")
        decision = {}
    for unsupported in (
        "specialized_neural_architecture_selected",
        "local_backbone_promoted_to_default", "human_equivalent_supported",
        "real_entrepreneurial_advantage_supported", "training_scale_up_authorized",
        "autonomy_increase_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported D09 claim: {unsupported}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "baseline_count": len(baselines),
        "improvement_lever_count": len(levers) if isinstance(levers, list) else 0,
        "candidate_architecture_count": len(candidates),
        "environment_count": len(environments),
        "dataset_count": len(datasets),
        "metric_count": len(metrics) if isinstance(metrics, list) else 0,
        "training_stage_count": len(stages),
        "specialized_neural_architecture_selected": False,
        "local_backbone_promoted_to_default": False,
        "training_scale_up_authorized": False,
        "real_entrepreneurial_advantage_supported": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_strategy(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
