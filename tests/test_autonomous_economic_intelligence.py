"""Executable checks for autonomous-economic-intelligence-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.autonomous_economic_intelligence import validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/autonomous_economic_intelligence_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_valid_but_explicitly_not_proven():
    result = validate_contract(current())
    assert result["valid"], result["errors"]
    assert result["stage_count"] == 5
    assert result["stage_ids"] == [
        "discover", "create", "validate", "operate", "manage"]
    assert result["contract_binding_count"] == 10
    assert result["integration_gap_count"] == 6
    assert result["external_actions_authorized"] is False
    assert result["new_spending_cap"] == "0"
    assert result["customer_facing_autonomy_ceiling"] == 1
    assert result["general_purpose_entrepreneurial_intelligence_proven"] \
        is False
    assert result["real_venture_lifecycle_outcomes_proven"] is False
    assert result["marketplace_operating_with_real_transactions"] is False
    assert result["scale_authorized"] is False


def test_lifecycle_order_missing_stage_and_duplicate_fail():
    data = current()
    data["venture_lifecycle"] = list(reversed(data["venture_lifecycle"]))
    assert not validate_contract(data)["valid"]

    data = current()
    data["venture_lifecycle"].pop(0)
    result = validate_contract(data)
    assert any("ordered" in error for error in result["errors"])

    data = current()
    data["venture_lifecycle"][4]["id"] = "discover"
    result = validate_contract(data)
    assert any("exactly match the ordered" in error
               for error in result["errors"])
    assert any("unique" in error for error in result["errors"])


def test_stage_cannot_claim_real_world_evidence_or_missing_impl():
    data = current()
    data["venture_lifecycle"][0]["real_world_evidence"] = "qualified"
    result = validate_contract(data)
    assert any("cannot claim real-world evidence" in error
               for error in result["errors"])

    data = current()
    data["venture_lifecycle"][1]["existing_implementations"] = [
        "ops/does_not_exist.py"]
    result = validate_contract(data)
    assert any("implementation paths missing" in error
               for error in result["errors"])

    data = current()
    data["venture_lifecycle"][2]["exit_gate"] = ""
    result = validate_contract(data)
    assert any("non-empty exit_gate" in error for error in result["errors"])


def test_first_business_cannot_claim_commerce_or_missing_paths():
    data = current()
    data["first_business"]["commerce_authority_granted"] = True
    data["first_business"]["payment_execution_enabled"] = True
    result = validate_contract(data)
    assert any("cannot claim commerce_authority_granted" in error
               for error in result["errors"])
    assert any("cannot claim payment_execution_enabled" in error
               for error in result["errors"])

    data = current()
    data["first_business"]["stage_1_synthetic_exit_passed"] = False
    result = validate_contract(data)
    assert any("stage_1_synthetic_exit_passed" in error
               for error in result["errors"])

    data = current()
    data["first_business"]["implementation_paths"] = [
        "ops/not_a_module.py"]
    result = validate_contract(data)
    assert any("first_business paths missing" in error
               for error in result["errors"])


def test_authority_and_evidence_invariants_cannot_be_weakened():
    data = current()
    data["authority_model"]["ai_cannot_approve_own_work"] = False
    data["authority_model"]["autonomy_is_per_action_class"] = False
    data["authority_model"]["global_autonomy_switch"] = True
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "50"
    result = validate_contract(data)
    assert any("ai_cannot_approve_own_work" in error
               for error in result["errors"])
    assert any("autonomy_is_per_action_class" in error
               for error in result["errors"])
    assert any("global_autonomy_switch" in error
               for error in result["errors"])
    assert any("cannot authorize external actions" in error
               for error in result["errors"])
    assert any("spending cap" in error for error in result["errors"])

    data = current()
    data["evidence_contract"]["provenance_labels"] = [
        "observed", "inferred"]
    data["evidence_contract"]["known_at_required"] = False
    result = validate_contract(data)
    assert any("exactly match the kernel" in error
               for error in result["errors"])
    assert any("known_at_required" in error for error in result["errors"])

    data = current()
    data["evidence_contract"]["evidence_tiers"].pop()
    result = validate_contract(data)
    assert any("exactly 0 through 4" in error for error in result["errors"])


def test_capability_claims_bindings_and_decision_flags_fail_closed():
    data = current()
    data["capability_qualification"]["domains_qualified_for_real_ability"] = 1
    data["capability_qualification"][
        "general_entrepreneurial_intelligence_supported"] = True
    data["current_decision"]["scale_authorized"] = True
    result = validate_contract(data)
    assert any("real-ability qualification" in error
               for error in result["errors"])
    assert any("general_entrepreneurial_intelligence_supported" in error
               for error in result["errors"])
    assert any("scale_authorized" in error for error in result["errors"])

    data = current()
    data["existing_contract_bindings"][0]["audit"] = \
        "audit/not_a_contract.json"
    result = validate_contract(data)
    assert any("audit path missing" in error for error in result["errors"])

    data = current()
    data["existing_contract_bindings"][0]["id"] = "wrong-protocol-id"
    result = validate_contract(data)
    assert any("protocol_id does not match" in error
               for error in result["errors"])

    data = current()
    data["integration_gaps"] = []
    result = validate_contract(data)
    assert any("integration_gaps" in error for error in result["errors"])
