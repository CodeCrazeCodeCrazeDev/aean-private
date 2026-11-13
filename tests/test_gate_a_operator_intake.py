"""Fail-closed tests for gate-a-operator-intake-v1."""

from copy import deepcopy
import json

from scripts import gate_a_operator_intake as intake


def current():
    return json.loads(intake.DEFAULT.read_text(encoding="utf-8"))


def completed():
    data = current()
    values = {
        "maximum_consent_days": 60,
        "operator_confirmation_method": "dated signed operator record",
        "withdrawal_route": "reviewed-private-contact-route",
        "acknowledgement_hours": 24,
        "escalation_route": "qualified-review-route",
        "operator_route": "operator-private-incident-route",
        "participant_route": "reviewed-private-contact-route",
        "details_confirmed_by_operator": True,
        "incident_record_location": "venture-scoped incident register",
        "incident_retention_days": 90,
        "operator_alias": "operator-1",
        "participant_contact_route": "reviewed-private-contact-route",
        "actual_processing_environment_confirmed": True,
        "complaint_route": "reviewed-private-contact-route",
        "correction_route": "reviewed-private-contact-route",
        "deletion_route": "reviewed-private-contact-route",
        "processing_environment_description": "operator-controlled local workspace",
        "retention_days_after_final_followup": 30,
        "actual_processing_environment": "operator-controlled local workspace",
        "annual_turnover_kes": 0,
        "data_subject_categories": ["participating business owner"],
        "employee_count": 1,
        "incident_contact_route": "reviewed-private-contact-route",
        "operator_entity_or_alias": "operator-1",
        "personal_data_categories": ["owner contact route", "business requirements"],
        "processing_operations": ["collect", "store", "compare", "delete"],
        "processors_confirmed_none": True,
        "processors_or_external_services": [],
        "purpose_and_means_decision_maker": "operator-1",
        "security_controls": ["venture isolation", "kernel permissions"],
        "storage_locations": ["venture-scoped local storage"],
        "contact_hours": "09:00-17:00 Africa/Nairobi",
        "identity_disclosed": True,
        "identity_disclosure_text": "operator identity and research purpose",
        "manual_one_to_one": True,
        "no_charge_opt_out": True,
        "opt_out_route": "reviewed-private-contact-route",
        "personal_data_used": True,
        "planned_recipient_count": 1,
        "prior_invitation_consent": False,
        "prior_relationship": True,
        "selected_channel": "manual_existing_relationship_invitation",
        "source_of_contact": "operator's existing direct business relationship",
        "suppression_record_location": "venture-scoped do-not-contact register",
    }
    for key in data["answers"]:
        data["answers"][key] = deepcopy(values[key.rsplit(".", 1)[-1]])
    return data


def test_current_template_is_valid_and_reports_46_missing_facts():
    result = intake.validate_intake(current())
    assert result["valid"], result["errors"]
    assert result["expected_answer_count"] == 46
    assert result["answered_count"] == 0
    assert len(result["missing_answer_fields"]) == 46
    assert result["ready_to_assemble_review_candidates"] is False
    assert result["gate_a_passed"] is False


def test_answer_keys_are_exact_and_protected_claims_cannot_be_added():
    data = current()
    data["answers"]["gate_a_passed"] = True
    data["professional_review_completed"] = True
    result = intake.validate_intake(data)
    assert any("exact ordered" in error for error in result["errors"])
    assert any("professional_review_completed" in error
               for error in result["errors"])


def test_complete_synthetic_facts_create_candidates_not_approval():
    result = intake.validate_intake(completed())
    assert result["valid"], result["errors"]
    assert result["answered_count"] == 46
    assert result["participant_blocker_fields"] == []
    assert result["data_role_blocker_fields"] == []
    assert result["recruitment_blocker_fields"] == []
    assert result["ready_to_assemble_review_candidates"] is True
    for field in intake.FALSE_FIELDS:
        assert result[field] is False


def test_invalid_answer_remains_a_named_blocker():
    data = completed()
    key = "participant_pack.operator.participant_contact_route"
    data["answers"][key] = "TODO replace"
    result = intake.validate_intake(data)
    assert key.split(".", 1)[1] in result["participant_blocker_fields"]
    assert result["ready_to_assemble_review_candidates"] is False


def test_invalid_upstream_source_contract_propagates():
    participant = json.loads(
        intake.PARTICIPANT_DEFAULT.read_text(encoding="utf-8"))
    participant["pilot"]["external_actions_authorized"] = True
    result = intake.evaluate_intake(current(), participant=participant)
    assert result["valid"] is False
    assert any("upstream participant-pack" in error
               for error in result["errors"])
    assert result["gate_a_passed"] is False


def test_questionnaire_never_displays_answer_values():
    data = completed()
    data["answers"]["participant_pack.operator.operator_alias"] = \
        "PRIVATE-SENTINEL-VALUE"
    rendered = intake.render_questionnaire(data)
    assert "PRIVATE-SENTINEL-VALUE" not in rendered
    assert "Answered: **46/46**" in rendered
    assert "Gate A passed: **false**" in rendered


def test_check_exits_nonzero_for_default_template(capsys):
    assert intake.main(["check"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["valid"] is True
    assert output["expected_answer_count"] == 46


def test_assemble_writes_only_review_candidates_and_hash_manifest(tmp_path):
    result = intake.assemble(completed(), tmp_path / "packet")
    assert result["assembled"] is True
    manifest_path = tmp_path / "packet" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 2
    assert manifest["professional_review_completed"] is False
    assert manifest["owner_consent_recorded"] is False
    assert manifest["gate_a_passed"] is False
    assert manifest["external_actions_authorized"] is False


def test_assemble_refuses_overwrite(tmp_path):
    out = tmp_path / "packet"
    assert intake.assemble(completed(), out)["assembled"] is True
    second = intake.assemble(completed(), out)
    assert second["assembled"] is False
    assert any("overwrite" in error for error in second["errors"])
