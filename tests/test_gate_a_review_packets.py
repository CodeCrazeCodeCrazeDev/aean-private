"""Fail-closed tests for gate-a-review-packets-v1 (WP-S2.2)."""

import hashlib
import json

from scripts import gate_a_participant_pack as pack
from scripts import gate_a_review_inputs as review_inputs
from scripts import gate_a_review_packets as packets


def _dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def completed_pack():
    data = json.loads(pack.DEFAULT.read_text(encoding="utf-8"))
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


def completed_review():
    data = json.loads(review_inputs.DEFAULT.read_text(encoding="utf-8"))
    data["common_pilot_facts"]["participant_pack_candidate_ready"] = True
    facts = data["data_role_brief"]["operator_facts"]
    facts.update({
        "operator_entity_or_alias": "operator-1",
        "purpose_and_means_decision_maker": "operator-1",
        "data_subject_categories": ["participating business owner"],
        "personal_data_categories": ["owner contact route",
                                     "business requirements"],
        "processing_operations": ["collect", "store", "compare", "delete"],
        "actual_processing_environment":
            "operator-controlled local AEAN workspace",
        "storage_locations": ["venture-scoped local SQLite and reviewed "
                              "artifacts"],
        "processors_or_external_services": [],
        "processors_confirmed_none": True,
        "employee_count": 1,
        "annual_turnover_kes": 0,
        "security_controls": ["venture isolation", "kernel permissions",
                              "deletion tombstone"],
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
        "suppression_record_location":
            "venture-scoped do-not-contact register",
        "contact_hours": "09:00-17:00 Africa/Nairobi",
    })
    return data


def write_assembled(input_dir, *, ready=True):
    input_dir.mkdir(parents=True, exist_ok=True)
    participant = completed_pack() if ready else json.loads(
        pack.DEFAULT.read_text(encoding="utf-8"))
    review = completed_review() if ready else json.loads(
        review_inputs.DEFAULT.read_text(encoding="utf-8"))
    _dump(input_dir / packets.PARTICIPANT_FILE, participant)
    _dump(input_dir / packets.REVIEW_FILE, review)
    manifest = {
        "protocol_id": packets.INTAKE_PROTOCOL,
        "files": {
            packets.PARTICIPANT_FILE: _sha(input_dir / packets.PARTICIPANT_FILE),
            packets.REVIEW_FILE: _sha(input_dir / packets.REVIEW_FILE),
        },
        "contains_operator_supplied_facts": True,
        "professional_review_completed": False,
        "owner_consent_recorded": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }
    _dump(input_dir / packets.INTAKE_MANIFEST, manifest)
    return input_dir


def test_assemble_creates_two_hash_manifested_private_packets(tmp_path):
    source = write_assembled(tmp_path / "assembled")
    out = tmp_path / "data" / "private" / "gate-a-review-packets"
    result = packets.assemble_packets(source, out, require_private=True)
    assert result["valid"] is True
    assert result["assembled"] is True
    assert result["contains_private_operator_facts"] is True
    assert result["contains_customer_or_owner_data"] is False
    for field in packets.FALSE_FLAGS:
        assert result[field] is False

    verified = packets.verify_packets(out)
    assert verified["valid"] is True, verified["errors"]
    independent = out / "independent-reviewer"
    professional = out / "data-protection-professional"
    assert (independent / packets.PARTICIPANT_FILE).is_file()
    assert (independent / packets.NOTICE_FILE).is_file()
    assert (independent / "audit/gate_a_technical_evidence_v1.json").is_file()
    assert (independent / "templates/"
            "gate_a_technical_review_response_v1.json").is_file()
    assert (professional / packets.REVIEW_FILE).is_file()
    assert (professional / "docs/58_GATE_A_REVIEW_INPUTS_V1.md").is_file()
    instruction = (independent / packets.INSTRUCTION_FILE).read_text(
        encoding="utf-8")
    assert "does not certify legal compliance" in instruction
    assert "does not authorize recruitment" in instruction
    notice = (independent / packets.NOTICE_FILE).read_text(encoding="utf-8")
    assert "draft for independent review" in notice
    assert "will not purchase software" in notice
    for packet in (independent, professional):
        manifest = json.loads(
            (packet / "packet_manifest.json").read_text(encoding="utf-8"))
        assert manifest["contains_private_operator_facts"] is True
        assert manifest["gate_a_passed"] is False
        assert manifest["external_actions_authorized"] is False


def test_assemble_refuses_draft_or_blocked_candidates(tmp_path):
    source = write_assembled(tmp_path / "assembled", ready=False)
    out = tmp_path / "data" / "private" / "blocked-packets"
    result = packets.assemble_packets(source, out, require_private=True)
    assert result["valid"] is False
    assert result["assembled"] is False
    assert any("not ready" in error for error in result["errors"])
    assert not out.exists()


def test_private_output_is_required_for_operator_fact_packets(tmp_path):
    source = write_assembled(tmp_path / "assembled")
    out = tmp_path / "public-packets"
    result = packets.assemble_packets(source, out, require_private=True)
    assert result["valid"] is False
    assert result["assembled"] is False
    assert any("data/private" in error for error in result["errors"])
    assert not out.exists()


def test_verify_rejects_drift_extra_files_and_bad_set_manifest(tmp_path):
    source = write_assembled(tmp_path / "assembled")
    out = tmp_path / "data" / "private" / "drift-packets"
    assert packets.assemble_packets(source, out, require_private=True)[
        "assembled"] is True

    target = out / "independent-reviewer" / "docs/56_GATE_A_TECHNICAL_EVIDENCE_V1.md"
    target.write_text("tampered", encoding="utf-8")
    result = packets.verify_packets(out)
    assert result["valid"] is False
    assert any("independent-reviewer: packet hash mismatch" in error
               for error in result["errors"])

    out2 = tmp_path / "data" / "private" / "extra-packets"
    assert packets.assemble_packets(source, out2, require_private=True)[
        "assembled"] is True
    (out2 / "independent-reviewer" / "unexpected.txt").write_text(
        "not allowed", encoding="utf-8")
    result = packets.verify_packets(out2)
    assert result["valid"] is False
    assert any("independent-reviewer: packet manifest does not match"
               in error for error in result["errors"])

    out3 = tmp_path / "data" / "private" / "set-drift"
    assert packets.assemble_packets(source, out3, require_private=True)[
        "assembled"] is True
    top = json.loads((out3 / packets.TOP_MANIFEST).read_text(encoding="utf-8"))
    top["gate_a_passed"] = True
    _dump(out3 / packets.TOP_MANIFEST, top)
    result = packets.verify_packets(out3)
    assert result["valid"] is False
    assert any("packet-set manifest cannot assert gate_a_passed"
               in error for error in result["errors"])


def test_cli_assemble_and_verify_round_trip(tmp_path, capsys):
    source = write_assembled(tmp_path / "assembled")
    out = tmp_path / "data" / "private" / "cli-packets"
    assert packets.main([
        "assemble", "--input", str(source), "--out-dir", str(out)
    ]) == 0
    assembled = json.loads(capsys.readouterr().out)
    assert assembled["assembled"] is True
    assert packets.main(["verify", "--out-dir", str(out)]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["valid"] is True
    assert packets.main([
        "verify", "--packet", str(out / "data-protection-professional")
    ]) == 0
    packet = json.loads(capsys.readouterr().out)
    assert packet["valid"] is True
    assert packet["audience"] == "data-protection-professional"


def test_cli_assemble_rejects_non_private_out_dir(tmp_path, capsys):
    source = write_assembled(tmp_path / "assembled")
    out = tmp_path / "not-private"
    assert packets.main([
        "assemble", "--input", str(source), "--out-dir", str(out)
    ]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["assembled"] is False
    assert any("data/private" in error for error in result["errors"])
