"""Executable checks for minimum-viable-implementation-v1."""

import json
from pathlib import Path

from scripts.minimum_viable_implementation import validate_mvi


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/minimum_viable_implementation_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_mvi_is_complete_but_real_pilot_is_explicitly_unrun():
    result = validate_mvi(current())
    assert result["valid"], result["errors"]
    assert result["module_count"] == 12
    assert result["repository_area_count"] == 10
    assert result["operator_command_count"] == 9
    assert result["pilot_workflow_step_count"] == 11
    assert result["test_layer_count"] == 8
    assert result["synthetic_case_count"] == 14
    assert result["synthetic_gate_passed"] is True
    assert result["consenting_owner_count"] == 0
    assert result["real_outcome_count"] == 0
    assert result["external_actions_authorized"] is False
    assert result["customer_benefit_proven"] is False
    assert result["marketplace_mvp_production_ready"] is False
    assert result["scale_authorized"] is False


def test_module_and_repository_paths_must_exist_and_remain_complete():
    data = current()
    data["modules"][0]["current_implementations"] = ["ops/not-real.py"]
    data["repository_structure"].pop()
    result = validate_mvi(data)
    assert any("path missing: ops/not-real.py" in error
               for error in result["errors"])
    assert any("repository structure is incomplete" in error
               for error in result["errors"])


def test_operator_commands_cannot_gain_external_effect_or_lose_permission():
    data = current()
    data["operator_commands"][0]["external_effect"] = True
    data["operator_commands"][1]["required_permission"] = ""
    data["operator_commands"].pop()
    result = validate_mvi(data)
    assert any("operator command set is incomplete" in error
               for error in result["errors"])
    assert any("claims external effect" in error for error in result["errors"])
    assert any("lacks permission" in error for error in result["errors"])


def test_commerce_consent_and_uncertainty_invariants_are_blocking():
    data = current()
    data["scope_invariants"]["ties_abstain"] = False
    data["scope_invariants"]["consent_rechecked"] = False
    data["scope_invariants"]["payment_executed_false"] = False
    result = validate_mvi(data)
    assert any("ties_abstain" in error for error in result["errors"])
    assert any("consent_rechecked" in error for error in result["errors"])
    assert any("payment_executed_false" in error
               for error in result["errors"])


def test_frozen_synthetic_receipt_and_manifest_are_required():
    data = current()
    data["frozen_evaluation"]["receipt"] = "evaluation/not-a-receipt.json"
    result = validate_mvi(data)
    assert any("path missing: evaluation/not-a-receipt.json" in error
               for error in result["errors"])
    assert any("unexpected software-selection evaluation protocol" in error
               for error in result["errors"])


def test_implementation_plan_dependencies_must_precede_each_step():
    data = current()
    data["implementation_plan"][2]["depends_on"] = ["matched_real_pilot"]
    data["implementation_plan"][3]["order"] = 9
    result = validate_mvi(data)
    assert any("unresolved dependency" in error for error in result["errors"])
    assert any("implementation plan order is invalid" in error
               for error in result["errors"])


def test_real_pilot_and_commercial_claims_cannot_be_invented():
    data = current()
    data["real_pilot_status"]["status"] = "complete"
    data["real_pilot_status"]["consenting_owner_count"] = 1
    data["real_pilot_status"]["real_outcome_count"] = 1
    data["real_pilot_status"]["external_actions"] = 1
    data["current_decision"]["customer_benefit_proven"] = True
    data["current_decision"]["scale_authorized"] = True
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "1"
    result = validate_mvi(data)
    assert any("cannot be marked started or complete" in error
               for error in result["errors"])
    assert any("counts must remain zero" in error for error in result["errors"])
    assert any("cannot claim external action" in error
               for error in result["errors"])
    assert any("unsupported D13 claim: customer_benefit_proven" in error
               for error in result["errors"])
    assert any("unsupported D13 claim: scale_authorized" in error
               for error in result["errors"])
    assert any("cannot authorize external actions" in error
               for error in result["errors"])
    assert any("new spending cap must remain zero" in error
               for error in result["errors"])
