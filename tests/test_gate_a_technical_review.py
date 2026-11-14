"""Honesty and integrity checks for gate-a-technical-review-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.gate_a_technical_review import (
    DEFAULT_REQUEST,
    DEFAULT_RESPONSE,
    validate_request,
    validate_response,
)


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
