"""Fail-closed tests for gate-a-review-inputs-v1."""

from copy import deepcopy
import json

from scripts import gate_a_review_inputs as review


def current():
    return json.loads(review.DEFAULT.read_text(encoding="utf-8"))


def completed_brief():
    data = current()
    data["common_pilot_facts"]["participant_pack_candidate_ready"] = True
    facts = data["data_role_brief"]["operator_facts"]
    facts.update({
        "operator_entity_or_alias": "operator-1",
        "purpose_and_means_decision_maker": "operator-1",
        "data_subject_categories": ["participating business owner"],
        "personal_data_categories": ["owner contact route", "business requirements"],
        "processing_operations": ["collect", "store", "compare", "delete"],
        "actual_processing_environment": "operator-controlled local AEAN workspace",
        "storage_locations": ["venture-scoped local SQLite and reviewed artifacts"],
        "processors_or_external_services": [],
        "processors_confirmed_none": True,
        "employee_count": 1,
        "annual_turnover_kes": 0,
        "security_controls": ["venture isolation", "kernel permissions", "deletion tombstone"],
        "incident_contact_route": "reviewed-private-contact-route",
    })
    rfacts = data["recruitment_method_brief"]["operator_facts"]
    rfacts.update({
        "selected_channel": "manual_existing_relationship_invitation",
        "source_of_contact": "operator's existing direct business relationship",
        "prior_relationship": True,
        "prior_invitation_consent": False,
        "manual_one_to_one": True,
        "planned_recipient_count": 1,
        "personal_data_used": True,
        "identity_disclosed": True,
        "identity_disclosure_text": "operator identity and research purpose",
        "opt_out_route": "reviewed-private-contact-route",
        "no_charge_opt_out": True,
        "suppression_record_location": "venture-scoped do-not-contact register",
        "contact_hours": "09:00-17:00 Africa/Nairobi",
    })
    return data


def test_current_inputs_are_valid_but_not_ready_or_authorizing():
    result = review.validate_bundle(current())
    assert result["valid"], result["errors"]
    assert result["data_role_blocker_count"] > 0
    assert result["recruitment_blocker_count"] > 0
    assert result["ready_for_external_review"] is False
    assert result["role_determination"] == "unresolved"
    assert result["direct_marketing_determination"] == "unresolved"
    assert result["recruitment_authorized"] is False
    assert result["gate_a_passed"] is False


def test_complete_operator_facts_make_briefs_reviewable_not_approved():
    result = review.validate_bundle(completed_brief())
    assert result["valid"], result["errors"]
    assert result["data_role_blockers"] == []
    assert result["recruitment_blockers"] == []
    assert result["ready_for_external_review"] is True
    assert result["professional_review_completed"] is False
    assert result["commercial_readiness_records_created"] is False
    assert result["recruitment_authorized"] is False
    assert result["legal_clearance"] is False


def test_sources_preserve_provenance_without_laundering_interpretation():
    data = completed_brief()
    data["official_sources"][0]["provenance"] = "verified_truth"
    data["official_sources"][1]["verification_status"] = "legal_clearance"
    result = review.validate_bundle(data)
    assert any("invalid provenance" in error for error in result["errors"])
    assert any("launders legal verification" in error
               for error in result["errors"])


def test_role_registration_dpia_and_marketing_cannot_be_self_determined():
    data = completed_brief()
    data["data_role_brief"]["role_determination"] = "controller"
    data["data_role_brief"]["registration_determination"] = "exempt"
    data["data_role_brief"]["dpia_determination"] = "not_required"
    data["recruitment_method_brief"]["direct_marketing_determination"] = \
        "not_direct_marketing"
    result = review.validate_bundle(data)
    for phrase in ("controller/processor role", "registration status",
                   "DPIA applicability", "direct-marketing applicability"):
        assert any(phrase in error for error in result["errors"])


def test_size_inputs_are_required_but_do_not_produce_exemption():
    data = completed_brief()
    data["data_role_brief"]["operator_facts"]["employee_count"] = None
    data["data_role_brief"]["operator_facts"]["annual_turnover_kes"] = None
    result = review.validate_bundle(data)
    assert any("employee_count" in item for item in result["data_role_blockers"])
    assert any("annual_turnover_kes" in item
               for item in result["data_role_blockers"])
    assert result["registration_determination"] == "unresolved"


def test_automated_bulk_and_unapproved_channels_fail():
    for channel in review.PROHIBITED_CHANNELS:
        data = completed_brief()
        data["recruitment_method_brief"]["operator_facts"][
            "selected_channel"] = channel
        result = review.validate_bundle(data)
        assert any("prohibited" in error for error in result["errors"])
    data = completed_brief()
    data["recruitment_method_brief"]["operator_facts"]["automated"] = True
    assert any("automated or bulk" in error
               for error in review.validate_bundle(data)["errors"])


def test_not_applicable_review_and_authority_cannot_be_invented():
    data = completed_brief()
    data["recruitment_method_brief"]["not_applicable_claimed"] = True
    data["professional_review_completed"] = True
    data["commercial_readiness_records_created"] = True
    data["recruitment_authorized"] = True
    data["gate_a_passed"] = True
    result = review.validate_bundle(data)
    assert not result["valid"]
    for phrase in ("not_applicable", "professional_review_completed",
                   "commercial_readiness_records_created",
                   "recruitment_authorized", "gate_a_passed"):
        assert any(phrase in error for error in result["errors"])


def test_check_command_exits_nonzero_for_current_unresolved_inputs(capsys):
    assert review.main(["check"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["valid"] is True
    assert output["ready_for_external_review"] is False
