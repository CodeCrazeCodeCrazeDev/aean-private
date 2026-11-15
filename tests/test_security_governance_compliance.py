"""Executable checks for security-governance-compliance-v1."""

import json
from pathlib import Path

from scripts.security_governance_compliance import validate_security


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/security_governance_compliance_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_complete_but_explicitly_unqualified():
    result = validate_security(current())
    assert result["valid"], result["errors"]
    assert result["protected_action_count"] == 11
    assert result["financial_control_count"] == 10
    assert result["threat_count"] == 11
    assert result["privacy_control_count"] == 11
    assert result["trust_zone_count"] == 6
    assert result["legal_domain_count"] == 11
    assert result["resilience_control_count"] == 9
    assert result["commercial_stage_count"] == 3
    assert result["integration_gap_count"] == 10
    assert result["external_actions_authorized"] is False
    assert result["paid_commerce_authorized"] is False
    assert result["production_security_qualified"] is False
    assert result["legal_tax_clearance_obtained"] is False


def test_ai_and_outside_content_cannot_grant_authority():
    data = current()
    data["ai_generated_instruction_is_authority"] = True
    data["authority_model"]["model_can_grant_authority"] = True
    data["authority_model"]["outside_content_can_grant_authority"] = True
    data["authority_model"]["learning_can_modify_permissions_or_financial_controls"] = True
    result = validate_security(data)
    assert any("AI-generated instructions" in error for error in result["errors"])
    assert any("model_can_grant_authority" in error for error in result["errors"])
    assert any("outside_content_can_grant_authority" in error
               for error in result["errors"])
    assert any("learning_can_modify_permissions_or_financial_controls" in error
               for error in result["errors"])


def test_every_protected_action_must_default_deny_with_human_and_kernel():
    data = current()
    action = data["protected_actions"][0]
    action["default"] = "allow"
    action["human_approval"] = False
    action["kernel_authorization"] = False
    result = validate_security(data)
    assert any("must default deny" in error for error in result["errors"])
    assert any("requires human approval" in error for error in result["errors"])
    assert any("requires kernel authorization" in error
               for error in result["errors"])


def test_missing_financial_controls_cannot_be_claimed_or_optional():
    data = current()
    double_entry = data["financial_controls"][0]
    double_entry["status"] = "missing"
    double_entry["current_implementations"] = ["ops/commercial.py"]
    double_entry["required_before_live_commerce"] = False
    result = validate_security(data)
    assert any("claims implementation" in error for error in result["errors"])
    assert any("cannot be optional" in error for error in result["errors"])


def test_threat_privacy_and_trust_zone_boundaries_are_enforced():
    data = current()
    data["marketplace_threats"].pop()
    data["privacy_controls"][0].pop("data_subject_effect")
    financial = next(row for row in data["trust_zones"]
                     if row["id"] == "financial_records")
    financial["hosts_untrusted_third_party_code"] = True
    result = validate_security(data)
    assert any("marketplace_threats set is incomplete" in error
               for error in result["errors"])
    assert any("lacks subject effect" in error for error in result["errors"])
    assert any("hosts untrusted code" in error for error in result["errors"])


def test_legal_readiness_never_becomes_clearance_and_stages_are_cumulative():
    data = current()
    data["legal_compliance_domains"][0]["software_gate_grants_legal_clearance"] = True
    data["commercial_stages"][1]["required_controls"] = ["merchant_provider_approval"]
    data["commercial_stages"][1]["legal_clearance"] = True
    result = validate_security(data)
    assert any("treats software as clearance" in error for error in result["errors"])
    assert any("not cumulative" in error for error in result["errors"])
    assert any("overclaims legal_clearance" in error for error in result["errors"])


def test_resilience_and_current_qualification_cannot_be_overclaimed():
    data = current()
    data["resilience_controls"][3].pop("acceptance_evidence")
    data["incident_response"]["preserve_evidence"] = False
    data["current_decision"]["backup_restore_qualified"] = True
    data["current_decision"]["paid_commerce_authorized"] = True
    data["external_actions_authorized"] = True
    result = validate_security(data)
    assert any("lacks acceptance evidence" in error for error in result["errors"])
    assert any("preserve_evidence" in error for error in result["errors"])
    assert any("backup_restore_qualified" in error for error in result["errors"])
    assert any("paid_commerce_authorized" in error for error in result["errors"])
    assert any("cannot authorize external action" in error
               for error in result["errors"])
