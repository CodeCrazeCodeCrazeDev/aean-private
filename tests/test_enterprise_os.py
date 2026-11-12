"""Executable checks for enterprise-os-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.enterprise_os import validate_enterprise_os


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/enterprise_os_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_valid_but_explicitly_not_production_qualified():
    result = validate_enterprise_os(current())
    assert result["valid"], result["errors"]
    assert result["workflow_count"] == 13
    assert result["tool_contract_count"] == 8
    assert result["integration_gap_count"] == 8
    assert result["external_actions_authorized"] is False
    assert result["new_spending_cap"] == "0"
    assert result["customer_facing_autonomy_ceiling"] == 1
    assert result["production_enterprise_os_qualified"] is False
    assert result["multi_organization_qualified"] is False
    assert result["scale_authorized"] is False


def test_missing_workflow_and_nonexistent_implementation_fail():
    data = current()
    data["business_workflows"].pop()
    assert not validate_enterprise_os(data)["valid"]

    data = current()
    data["business_workflows"][0]["current_implementations"] = [
        "ops/does_not_exist.py"]
    result = validate_enterprise_os(data)
    assert any("implementation paths missing" in error
               for error in result["errors"])


def test_protected_tool_cannot_be_permissive_or_unreceipted():
    data = current()
    communication = next(tool for tool in data["tool_contracts"]
                         if tool["id"] == "outbound_communication")
    communication["default_policy"] = "allow"
    communication["human_approval"] = False
    communication["receipt_required"] = False
    result = validate_enterprise_os(data)
    assert any("must default deny" in error for error in result["errors"])
    assert any("requires human approval" in error for error in result["errors"])
    assert any("requires execution receipt" in error
               for error in result["errors"])


def test_unknown_effect_cannot_auto_retry_and_lifecycle_is_mandatory():
    data = current()
    data["workflow_orchestration"]["unknown_effect_auto_retry"] = True
    data["workflow_orchestration"]["lifecycle"].remove("unknown_effect")
    result = validate_enterprise_os(data)
    assert any("cannot be retried automatically" in error
               for error in result["errors"])
    assert any("lifecycle is incomplete" in error for error in result["errors"])


def test_ai_self_approval_spending_and_policy_mutation_fail():
    data = current()
    data["governance_model"]["ai_cannot_approve_own_work"] = False
    data["governance_model"]["learning_can_change_financial_controls"] = True
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "1"
    result = validate_enterprise_os(data)
    assert any("ai_cannot_approve_own_work" in error
               for error in result["errors"])
    assert any("learning_can_change_financial_controls" in error
               for error in result["errors"])
    assert any("cannot authorize external actions" in error
               for error in result["errors"])
    assert any("spending cap" in error for error in result["errors"])
