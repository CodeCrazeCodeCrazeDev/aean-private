"""Fail-closed checks for gate-a-participant-pack-v1."""

from copy import deepcopy
import json

from scripts import gate_a_participant_pack as pack


def current():
    return json.loads(pack.DEFAULT.read_text(encoding="utf-8"))


def completed_candidate():
    data = current()
    data["status"] = "candidate_ready_for_independent_review"
    data["operator"].update({
        "operator_alias": "operator-1",
        "participant_contact_route": "reviewed-private-contact-route",
        "acknowledgement_hours": 24,
        "escalation_route": "qualified-review-route",
        "incident_record_location": "venture-scoped incident register",
        "incident_retention_days": 90,
        "details_confirmed_by_operator": True,
    })
    data["privacy_notice"].update({
        "processing_environment_description":
            "operator-controlled local AEAN workspace; no external transfer",
        "actual_processing_environment_confirmed": True,
        "retention_days_after_final_followup": 30,
        "correction_route": "reviewed-private-contact-route",
        "deletion_route": "reviewed-private-contact-route",
        "complaint_route": "reviewed-private-contact-route",
    })
    data["consent_procedure"].update({
        "maximum_consent_days": 60,
        "withdrawal_route": "reviewed-private-contact-route",
        "operator_confirmation_method": "dated signed operator record",
    })
    data["incident_and_complaint_procedure"].update({
        "participant_route": "reviewed-private-contact-route",
        "operator_route": "operator-private-incident-route",
        "escalation_route": "qualified-review-route",
        "acknowledgement_hours": 24,
    })
    return data


def test_current_template_is_valid_but_blocked_and_grants_nothing():
    result = pack.validate_pack(current())
    assert result["valid"], result["errors"]
    assert result["documentation_ready_for_independent_review"] is False
    assert result["blocker_count"] > 0
    assert "operator.participant_contact_route" in result["blockers"]
    assert result["owner_consent_recorded"] is False
    assert result["gate_a_passed"] is False
    assert result["pilot_execution_authorized"] is False
    assert result["legal_clearance"] is False


def test_complete_candidate_is_renderable_but_still_not_gate_a_or_consent():
    data = completed_candidate()
    result = pack.validate_pack(data)
    assert result["valid"], result["errors"]
    assert result["blockers"] == []
    assert result["documentation_ready_for_independent_review"] is True
    assert all(row["ready_for_independent_review"]
               for row in result["candidate_controls"])
    assert result["owner_consent_recorded"] is False
    assert result["professional_review_completed"] is False
    assert result["commercial_readiness_records_created"] is False
    assert result["gate_a_passed"] is False


def test_placeholders_do_not_become_operator_facts():
    data = completed_candidate()
    data["operator"]["participant_contact_route"] = "TODO replace me"
    data["privacy_notice"]["deletion_route"] = "example@example.com"
    result = pack.validate_pack(data)
    assert "operator.participant_contact_route" in result["blockers"]
    assert "privacy_notice.deletion_route" in result["blockers"]
    assert result["documentation_ready_for_independent_review"] is False


def test_scope_and_safety_invariants_cannot_be_removed():
    data = completed_candidate()
    data["pilot"]["external_actions_authorized"] = True
    data["privacy_notice"]["external_transfer_authorized"] = True
    data["consent_procedure"]["invitation_is_not_consent"] = False
    result = pack.validate_pack(data)
    assert any("external_actions_authorized" in error
               for error in result["errors"])
    assert any("external transfer" in error for error in result["errors"])
    assert any("invitation_is_not_consent" in error
               for error in result["errors"])


def test_required_privacy_consent_and_incident_content_is_enforced():
    data = completed_candidate()
    data["privacy_notice"]["residual_data_limits"] = ["delete everything"]
    data["consent_procedure"]["owner_record_fields"].pop()
    data["incident_and_complaint_procedure"]["states"].reverse()
    result = pack.validate_pack(data)
    assert any("tombstone" in error for error in result["errors"])
    assert "consent owner-record fields are incomplete" in result["errors"]
    assert "incident states are incomplete or reordered" in result["errors"]


def test_pack_cannot_embed_consent_review_or_gate_approval():
    data = completed_candidate()
    data["owner_consent_recorded"] = True
    data["professional_review_completed"] = True
    data["commercial_readiness_records_created"] = True
    data["gate_a_passed"] = True
    data["pilot_execution_authorized"] = True
    data["legal_clearance"] = True
    result = pack.validate_pack(data)
    assert not result["valid"]
    for field in ("owner consent", "professional review", "gate_a_passed",
                  "pilot_execution_authorized", "legal_clearance"):
        assert any(field in error for error in result["errors"])


def test_render_refuses_template_and_marks_candidate_as_review_draft():
    blocked = pack.render_notice(current())
    assert blocked["rendered"] is False
    rendered = pack.render_notice(completed_candidate())
    assert rendered["rendered"] is True
    assert "draft for independent review" in rendered["markdown"]
    assert "will not purchase software" in rendered["markdown"]
    assert "not legal clearance" in rendered["markdown"]


def test_check_command_fails_while_default_draft_is_blocked(capsys):
    assert pack.main(["check"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["valid"] is True
    assert output["documentation_ready_for_independent_review"] is False
    assert output["blocker_count"] == 20
