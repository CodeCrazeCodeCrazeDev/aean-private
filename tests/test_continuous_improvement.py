"""Executable checks for continuous-improvement-v1."""

import json
from pathlib import Path

from scripts.continuous_improvement import validate_improvement


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/continuous_improvement_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_complete_without_self_promotion_or_deployment():
    result = validate_improvement(current())
    assert result["valid"], result["errors"]
    assert result["cycle_step_count"] == 18
    assert result["candidate_requirement_count"] == 8
    assert result["gate_count"] == 10
    assert result["lifecycle_state_count"] == 12
    assert result["required_record_count"] == 9
    assert result["self_modifying_authority"] is False
    assert result["automatic_model_promotion_enabled"] is False
    assert result["external_deployment_authorized"] is False
    assert result["production_candidate_monitoring_qualified"] is False


def test_cycle_order_and_real_implementation_paths_are_mandatory():
    data = current()
    data["cycle"][0], data["cycle"][1] = data["cycle"][1], data["cycle"][0]
    result = validate_improvement(data)
    assert any("incomplete or reordered" in error for error in result["errors"])
    assert any("wrong order" in error for error in result["errors"])

    data = current()
    data["cycle"][0]["current_implementations"] = ["scripts/no_monitor.py"]
    assert any("path missing" in error
               for error in validate_improvement(data)["errors"])


def test_every_candidate_requirement_blocks_when_missing():
    data = current()
    data["candidate_requirements"].pop()
    assert not validate_improvement(data)["valid"]

    data = current()
    data["candidate_requirements"][0]["missing_policy"] = "warn"
    result = validate_improvement(data)
    assert any("must block when missing" in error for error in result["errors"])


def test_candidate_cannot_promote_itself_or_change_frozen_evaluation():
    data = current()
    data["candidate_lifecycle"]["candidate_can_promote_itself"] = True
    data["candidate_lifecycle"]["candidate_can_change_evaluation_after_freeze"] = True
    data["gates"][3]["authority"] = "candidate"
    result = validate_improvement(data)
    assert any("cannot promote itself" in error for error in result["errors"])
    assert any("cannot change evaluation" in error for error in result["errors"])
    assert any("cannot authorize gate" in error for error in result["errors"])


def test_safety_policy_financial_authority_and_validation_cannot_be_rewritten():
    data = current()
    data["self_modifying_authority"] = True
    data["deployment_controls"]["candidate_can_modify_safety_policy"] = True
    data["deployment_controls"]["candidate_can_increase_financial_authority"] = True
    data["deployment_controls"]["candidate_can_bypass_validation"] = True
    result = validate_improvement(data)
    assert any("self-modifying authority" in error for error in result["errors"])
    assert any("candidate_can_modify_safety_policy" in error
               for error in result["errors"])
    assert any("candidate_can_increase_financial_authority" in error
               for error in result["errors"])
    assert any("candidate_can_bypass_validation" in error
               for error in result["errors"])


def test_regression_monitoring_and_honest_current_decision_are_enforced():
    data = current()
    data["regression_and_forgetting"]["fresh_withheld_suite"] = False
    data["monitoring"]["missing_monitoring_data_policy"] = "assume_ok"
    data["current_decision"]["automatic_model_promotion_enabled"] = True
    data["external_deployment_authorized"] = True
    result = validate_improvement(data)
    assert any("fresh_withheld_suite" in error for error in result["errors"])
    assert any("missing monitoring data" in error for error in result["errors"])
    assert any("automatic_model_promotion_enabled" in error
               for error in result["errors"])
    assert any("cannot authorize external deployment" in error
               for error in result["errors"])
