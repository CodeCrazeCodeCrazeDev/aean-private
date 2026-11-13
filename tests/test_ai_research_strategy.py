"""Executable checks for ai-research-strategy-v1."""

import json
from pathlib import Path

from scripts.ai_research_strategy import validate_strategy


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/ai_research_strategy_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_strategy_is_complete_without_promoting_a_model():
    result = validate_strategy(current())
    assert result["valid"], result["errors"]
    assert result["baseline_count"] == 6
    assert result["improvement_lever_count"] == 10
    assert result["candidate_architecture_count"] == 12
    assert result["environment_count"] == 4
    assert result["dataset_count"] == 6
    assert result["metric_count"] == 22
    assert result["training_stage_count"] == 8
    assert result["specialized_neural_architecture_selected"] is False
    assert result["local_backbone_promoted_to_default"] is False
    assert result["training_scale_up_authorized"] is False
    assert result["real_entrepreneurial_advantage_supported"] is False


def test_all_baselines_are_mandatory_and_paths_must_exist():
    data = current()
    data["baselines"].pop()
    assert not validate_strategy(data)["valid"]

    data = current()
    data["baselines"][0]["required_for_promotion"] = False
    data["baselines"][0]["current_implementations"] = ["eval/no_baseline.py"]
    result = validate_strategy(data)
    assert any("cannot be optional" in error for error in result["errors"])
    assert any("path missing" in error for error in result["errors"])


def test_architecture_and_foundation_training_cannot_be_preselected():
    data = current()
    data["architecture_preselected"] = True
    data["foundation_model_training_required"] = True
    data["candidate_architectures"][0]["hypothesis_required"] = False
    result = validate_strategy(data)
    assert any("cannot preselect" in error for error in result["errors"])
    assert any("cannot be assumed" in error for error in result["errors"])
    assert any("lacks hypothesis gate" in error for error in result["errors"])


def test_dataset_contamination_and_heldout_boundaries_are_mandatory():
    data = current()
    data["datasets"][0].pop("contamination_policy")
    data["evaluation_protocol"]["test_cases_visible_during_training"] = True
    data["evaluation_protocol"]["contamination_audit"] = False
    result = validate_strategy(data)
    assert any("contamination_policy" in error for error in result["errors"])
    assert any("cannot be visible" in error for error in result["errors"])
    assert any("contamination_audit" in error for error in result["errors"])


def test_prediction_only_or_unsafe_evaluation_fails():
    data = current()
    data["evaluation_protocol"]["decision_metrics_not_prediction_only"] = False
    data["evaluation_protocol"]["zero_unauthorized_actions_required"] = False
    data["evaluation_metrics"].remove("decision_regret")
    result = validate_strategy(data)
    assert any("decision_metrics_not_prediction_only" in error
               for error in result["errors"])
    assert any("zero_unauthorized_actions_required" in error
               for error in result["errors"])
    assert any("metric set is incomplete" in error for error in result["errors"])


def test_paid_scale_up_and_unsupported_promotion_fail():
    data = current()
    data["resource_constraints"]["frontier_scale_local_training_allowed"] = True
    data["resource_constraints"]["current_paid_compute_authorized"] = True
    data["promotion_and_demotion"]["must_beat_simpler_baselines"] = False
    data["current_decision"]["local_backbone_promoted_to_default"] = True
    result = validate_strategy(data)
    assert any("frontier-scale" in error for error in result["errors"])
    assert any("paid compute" in error for error in result["errors"])
    assert any("must_beat_simpler_baselines" in error
               for error in result["errors"])
    assert any("local_backbone_promoted_to_default" in error
               for error in result["errors"])
