"""Honesty and integrity checks for gate-a-technical-review-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.gate_a_technical_review import (
    DEFAULT_REQUEST,
    DEFAULT_RESPONSE,
    assemble_packet,
    packet_files,
    validate_request,
    validate_response,
    verify_packet,
)
from scripts import gate_a_technical_review as review_cli


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def completed_response():
    data = load(DEFAULT_RESPONSE)
    data["reviewer"] = {
        "reviewer_alias": "external-reviewer-1",
        "relationship_to_aean": "independent_external",
        "competence_basis": "software assurance and privacy-control testing",
        "conflict_disclosure": "no financial or authorship relationship declared",
        "reviewed_at": "2026-11-13T12:00:00+03:00",
        "independence_attested": True,
    }
    for name in data["checks"]:
        data["checks"][name] = True
    for control in data["controls"]:
        control["verdict"] = "accepted"
        control["findings"] = ["pinned tests support the stated narrow mechanic"]
        control["residual_limits"] = ["synthetic tests do not prove real-world benefit"]
    data["overall_verdict"] = "accepted"
    data["notes"] = "Accepted only as a synthetic engineering receipt."
    return data


def test_request_binds_valid_frozen_receipt():
    result = validate_request(load(DEFAULT_REQUEST))
    assert result["valid"] is True
    assert result["source_receipt_valid"] is True
    assert result["review_completed"] is False
    assert result["gate_a_passed"] is False
    assert result["external_actions_authorized"] is False


def test_blank_response_is_honestly_incomplete():
    result = validate_response(load(DEFAULT_RESPONSE))
    assert result["valid"] is True
    assert result["review_complete"] is False
    assert result["eligible_to_prepare_kernel_evidence_binding"] is False
    assert "reviewer.reviewer_alias" in result["incomplete_fields"]
    assert "overall_verdict" in result["incomplete_fields"]


def test_complete_accepted_response_is_candidate_not_authority():
    result = validate_response(completed_response())
    assert result["valid"] is True
    assert result["review_complete"] is True
    assert result["all_controls_accepted"] is True
    assert result["eligible_to_prepare_kernel_evidence_binding"] is True
    assert result["reviewer_independence"] == "self_attested_unverified"
    assert result["reviewer_independence_verified"] is False
    assert result["commercial_readiness_records_created"] is False
    assert result["gate_a_passed"] is False
    assert result["recruitment_authorized"] is False
    assert result["pilot_execution_authorized"] is False
    assert result["external_actions_authorized"] is False


def test_operator_or_missing_check_cannot_complete_review():
    data = completed_response()
    data["reviewer"]["relationship_to_aean"] = "operator"
    data["checks"]["counterexamples_sought"] = False
    result = validate_response(data)
    assert result["valid"] is True
    assert result["review_complete"] is False
    assert "reviewer.relationship_to_aean" in result["incomplete_fields"]
    assert "checks.counterexamples_sought" in result["incomplete_fields"]


def test_rejection_is_complete_but_not_eligible_for_binding():
    data = completed_response()
    data["controls"][0]["verdict"] = "rejected"
    data["overall_verdict"] = "rejected"
    result = validate_response(data)
    assert result["review_complete"] is True
    assert result["all_controls_accepted"] is False
    assert result["eligible_to_prepare_kernel_evidence_binding"] is False


def test_future_or_internally_inconsistent_response_fails_closed():
    data = completed_response()
    data["reviewer"]["reviewed_at"] = "2999-01-01T00:00:00+00:00"
    result = validate_response(data)
    assert result["valid"] is False
    assert result["review_complete"] is False

    data = completed_response()
    data["controls"][0]["verdict"] = "rejected"
    result = validate_response(data)
    assert result["valid"] is False
    assert result["review_complete"] is False
    assert any("overall verdict conflicts" in error
               for error in result["errors"])


def test_request_drift_and_authority_claims_fail_closed():
    request = deepcopy(load(DEFAULT_REQUEST))
    request["controls"].reverse()
    assert validate_request(request)["valid"] is False

    response = completed_response()
    response["external_actions_authorized"] = True
    result = validate_response(response)
    assert result["valid"] is False
    assert result["review_complete"] is False

    response = completed_response()
    response["request_sha256"] = "0" * 64
    result = validate_response(response)
    assert result["valid"] is False
    assert result["review_complete"] is False


def test_packet_file_set_is_explicit_and_excludes_private_inputs():
    files = packet_files()
    assert "audit/gate_a_technical_review_request_v1.json" in files
    assert "audit/gate_a_technical_evidence_v1.json" in files
    assert "templates/gate_a_technical_review_response_v1.json" in files
    assert len(files) == len(set(files))
    assert not any("operator_intake_completed" in name for name in files)
    assert not any("data/private" in name for name in files)
    assert not any("ventures" in name for name in files)


def test_packet_assembly_is_hash_manifested_and_exclusive(tmp_path):
    out = tmp_path / "review-packet"
    result = assemble_packet(out)
    assert result["valid"] is True
    assert result["assembled"] is True
    assert result["contains_private_operator_facts"] is False
    assert result["contains_customer_or_owner_data"] is False
    assert result["gate_a_passed"] is False
    manifest = json.loads(
        (out / "packet_manifest.json").read_text(encoding="utf-8"))
    assert manifest["files"]
    assert set(manifest["files"]) == set(packet_files())
    for name, expected in manifest["files"].items():
        import hashlib
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == expected
    assert verify_packet(out)["valid"] is True
    second = assemble_packet(out)
    assert second["assembled"] is False
    assert any("overwrite" in error for error in second["errors"])


def test_pack_cli_uses_only_out_dir_argument(tmp_path, capsys):
    out = tmp_path / "cli-review-packet"
    assert review_cli.main(["pack", "--out-dir", str(out)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["assembled"] is True
    assert result["output_directory"] == str(out)
    assert (out / "packet_manifest.json").is_file()
    assert review_cli.main(
        ["verify-packet", "--packet-dir", str(out)]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["valid"] is True


def test_packet_verifier_rejects_drift_and_extra_files(tmp_path):
    out = tmp_path / "review-packet"
    assert assemble_packet(out)["assembled"] is True
    target = out / "templates/gate_a_technical_review_response_v1.json"
    target.write_text("{}", encoding="utf-8")
    result = verify_packet(out)
    assert result["valid"] is False
    assert any("hash mismatch" in error for error in result["errors"])

    out2 = tmp_path / "review-packet-extra"
    assert assemble_packet(out2)["assembled"] is True
    (out2 / "unexpected.txt").write_text("not allowed", encoding="utf-8")
    result = verify_packet(out2)
    assert result["valid"] is False
    assert "packet contains missing or unexpected files" in result["errors"]

