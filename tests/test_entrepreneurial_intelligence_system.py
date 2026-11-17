"""Executable checks for entrepreneurial-intelligence-system-v1."""

import json
from pathlib import Path

from scripts.entrepreneurial_intelligence_system import validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/entrepreneurial_intelligence_system_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_valid_but_explicitly_not_proven():
    result = validate_contract(current())
    assert result["valid"], result["errors"]
    assert result["venture_type_count"] == 3
    assert result["experience_level_count"] == 4
    assert result["contract_binding_count"] == 10
    assert result["integration_gap_count"] == 7
    assert result["external_actions_authorized"] is False
    assert result["new_spending_cap"] == "0"
    assert result["customer_facing_autonomy_ceiling"] == 1
    assert result["general_purpose_entrepreneurial_intelligence_proven"] \
        is False
    assert result["measurable_economic_decision_advantage_proven"] is False
    assert result["real_world_competence_acquired"] is False
    assert result["marketplace_operating_with_real_transactions"] is False
    assert result["scale_authorized"] is False


def test_lifecycle_binding_order_and_stage_drift_fail():
    data = current()
    data["venture_model"]["lifecycle_contract"]["audit"] = \
        "audit/not_a_contract.json"
    result = validate_contract(data)
    assert any("lifecycle contract audit path missing" in error
               for error in result["errors"])

    data = current()
    data["venture_model"]["lifecycle_contract"]["protocol_id"] = \
        "wrong-protocol-id"
    result = validate_contract(data)
    assert any("lifecycle contract must be" in error
               for error in result["errors"])


def test_experience_ladder_cannot_skip_or_inflate():
    data = current()
    data["experience_ladder"] = list(reversed(data["experience_ladder"]))
    result = validate_contract(data)
    assert any("ordered" in error for error in result["errors"])

    data = current()
    data["experience_ladder"].pop(0)
    result = validate_contract(data)
    assert any("ordered" in error for error in result["errors"])

    data = current()
    data["experience_ladder"][0]["counts_toward_real_competence"] = True
    data["experience_ladder"][0]["max_evidence_tier"] = 3
    result = validate_contract(data)
    assert any("real-competence flag drifted" in error
               for error in result["errors"])
    assert any("above its evidence tier cap" in error
               for error in result["errors"])

    data = current()
    data["experience_ladder"][3]["prohibited"] = []
    result = validate_contract(data)
    assert any("non-empty prohibited" in error for error in result["errors"])


def test_decision_core_and_promotion_bar_fail_closed():
    data = current()
    data["economic_decision_core"]["decision_unit_fields"] = \
        data["economic_decision_core"]["decision_unit_fields"][:-1]
    result = validate_contract(data)
    assert any("decision unit exactly" in error for error in result["errors"])

    data = current()
    data["economic_decision_core"]["promotion_bar"][
        "paired_survival_delta_min"] = 0.05
    result = validate_contract(data)
    assert any("paired survival delta" in error for error in result["errors"])

    data = current()
    data["economic_decision_core"]["promotion_bar"][
        "source_contract"] = "audit/not_a_contract.json"
    result = validate_contract(data)
    assert any("source contract path missing" in error
               for error in result["errors"])

    data = current()
    data["economic_decision_core"]["fail_closed_vocabulary"][
        "implementation"] = "ops/not_a_module.py"
    result = validate_contract(data)
    assert any("fail_closed_vocabulary implementation path missing"
               in error for error in result["errors"])


def test_competence_ledger_and_first_business_cannot_inflate():
    data = current()
    data["competence_ledger"]["domains_qualified_for_real_ability"] = 1
    data["competence_ledger"]["real_outcomes_in_contract"] = 3
    data["competence_ledger"]["promotion_unit"] = "global"
    data["competence_ledger"]["autonomy_increase_supported"] = True
    result = validate_contract(data)
    assert any("real-ability qualification" in error
               for error in result["errors"])
    assert any("real outcome count" in error for error in result["errors"])
    assert any("promotion unit" in error for error in result["errors"])
    assert any("autonomy_increase_supported" in error
               for error in result["errors"])

    data = current()
    data["competence_ledger"]["autonomy_ladder"].pop()
    result = validate_contract(data)
    assert any("autonomy_ladder" in error for error in result["errors"])

    data = current()
    data["first_business"]["commerce_authority_granted"] = True
    data["first_business"]["real_transactions_recorded"] = True
    data["first_business"]["stage_1_synthetic_exit_passed"] = False
    result = validate_contract(data)
    assert any("cannot claim commerce_authority_granted" in error
               for error in result["errors"])
    assert any("cannot claim real_transactions_recorded" in error
               for error in result["errors"])
    assert any("stage_1_synthetic_exit_passed" in error
               for error in result["errors"])

    data = current()
    data["first_business"]["implementation_paths"] = ["ops/not_a_module.py"]
    result = validate_contract(data)
    assert any("first_business paths missing" in error
               for error in result["errors"])


def test_authority_evidence_bindings_and_decision_flags_fail_closed():
    data = current()
    data["authority_model"]["ai_cannot_approve_own_work"] = False
    data["authority_model"]["global_autonomy_switch"] = True
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "50"
    data["customer_facing_autonomy_ceiling"] = 4
    result = validate_contract(data)
    assert any("ai_cannot_approve_own_work" in error for error in result["errors"])
    assert any("global_autonomy_switch" in error for error in result["errors"])
    assert any("cannot authorize external actions" in error
               for error in result["errors"])
    assert any("spending cap" in error for error in result["errors"])
    assert any("Level 1" in error for error in result["errors"])

    data = current()
    data["evidence_contract"]["provenance_labels"] = ["observed", "inferred"]
    data["evidence_contract"]["known_at_required"] = False
    result = validate_contract(data)
    assert any("exactly match the kernel" in error for error in result["errors"])
    assert any("known_at_required" in error for error in result["errors"])

    data = current()
    data["evidence_contract"]["evidence_tiers"].pop()
    result = validate_contract(data)
    assert any("exactly 0 through 4" in error for error in result["errors"])

    data = current()
    data["existing_contract_bindings"][0]["id"] = "wrong-protocol-id"
    result = validate_contract(data)
    assert any("protocol_id does not match" in error
               for error in result["errors"])

    data = current()
    data["integration_gaps"] = []
    result = validate_contract(data)
    assert any("integration_gaps" in error for error in result["errors"])

    data = current()
    data["current_decision"]["real_world_competence_acquired"] = True
    data["current_decision"]["scale_authorized"] = True
    result = validate_contract(data)
    assert any("real_world_competence_acquired" in error
               for error in result["errors"])
    assert any("scale_authorized" in error for error in result["errors"])
