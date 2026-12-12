import json

import pytest

from scripts.prospective_decision_log import draft_template, load_rows, main
from ops.decision_corpus import validate_rows
from ops.prospective_evidence_system import (
    append_event,
    init_workspace,
    pseudonymous_id,
    synthetic_decision_event,
    validate_workspace,
)


def test_template_is_explicitly_not_evidence_or_active():
    template = draft_template()
    assert template["status"] == "template_only_not_evidence"
    assert template["independent_review_status"] == "not_started"
    assert template["approvals"]["operator_protocol_approval"] is False
    report = validate_rows([template], registry_sources={"aean-prospective-operator-ledger"})
    assert report["row_counts"]["accepted"] == 0
    assert report["row_counts"]["accepted"] + report["row_counts"]["pending"] + report["row_counts"]["rejected"] == 1


def test_cli_template_write_and_load_rows(tmp_path):
    out = tmp_path / "draft.json"
    assert main(["template", "--out", str(out)]) == 0
    rows = load_rows(str(out))
    assert len(rows) == 1
    assert rows[0]["schema"] == "prospective-decision-record-draft-v1"
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["instructions"]["activation"].startswith("do not use")


def test_protocol_artifact_is_draft_and_not_activated():
    protocol = json.loads(open("NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_EVIDENCE_PROTOCOL.json", encoding="utf-8").read())
    assert protocol["status"] == "draft_not_approved_not_activated"
    assert protocol["activation"]["activated"] is False
    assert all(value is False for value in protocol["activation"]["required_approvals"].values())
    assert protocol["frozen_gate_reminder"]["current_verified_eligible_decisions"] == 0


def _event(study_id, kind, payload, evidence_class="synthetic_fixture"):
    return {
        "study_id": study_id,
        "kind": kind,
        "evidence_class": evidence_class,
        "payload": payload,
    }


def _valid_workspace(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, "study-test")
    assert append_event(root, _event("study-test", "consent_recorded", {
        "consent_id": "c1", "participant_alias": "p1", "status": "consented",
        "document_ref": "synthetic-consent", "recorded_at": "2020-01-01T00:00:00+00:00",
    }))["sequence"] == 1
    assert append_event(root, _event("study-test", "venture_enrolled", {
        "venture_id": "v1", "consent_id": "c1", "eligibility_check": "synthetic-pass",
        "enrolled_at": "2020-01-01T00:00:01+00:00",
    }))["sequence"] == 2
    return root


def test_validation_workspace_accepts_synthetic_chain(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, synthetic_decision_event("study-test", "v1", "d1"))
    append_event(root, _event("study-test", "outcome_recorded", {
        "venture_id": "v1", "decision_id": "d1",
        "outcome_timestamp": "2020-02-01T00:00:00+00:00",
        "metrics": [{"name": "cash", "value": 1100, "unit": "usd"}],
        "measurement_method": "synthetic-test",
    }))
    report = validate_workspace(root)
    assert report["valid"] is True
    assert report["events"] == 4
    assert report["counts_toward_frozen_gate"] is False
    assert report["activation_allows_real_participants"] is False


def test_validation_workspace_refuses_real_participant_without_approvals(tmp_path):
    root = _valid_workspace(tmp_path)
    event = synthetic_decision_event("study-test", "v1", "real-attempt")
    event["evidence_class"] = "real_participant"
    with pytest.raises(PermissionError, match="real participant|synthetic"):
        append_event(root, event)


def test_workspace_validation_expected_outcome_must_precede_realized_outcome(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, synthetic_decision_event("study-test", "v1", "d1"))
    append_event(root, _event("study-test", "outcome_recorded", {
        "venture_id": "v1", "decision_id": "d1",
        "outcome_timestamp": "2020-02-01T00:00:00+00:00",
        "metrics": [{"name": "cash", "value": 1100, "unit": "usd"}],
        "measurement_method": "synthetic-test",
    }))
    append_event(root, _event("study-test", "expected_outcome_registered", {
        "venture_id": "v1", "decision_id": "d1", "metric": "cash",
        "expected_value": 1100, "horizon": "2020-02-01",
    }))
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("after a realized outcome" in error for error in report["errors"])


def test_workspace_validation_expected_outcome_requires_registered_decision(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, _event("study-test", "expected_outcome_registered", {
        "venture_id": "v1", "decision_id": "missing", "metric": "cash",
        "expected_value": 1100, "horizon": "2020-02-01",
    }))
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("unregistered decision" in error for error in report["errors"])


def test_workspace_validation_detects_outcome_before_decision(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, synthetic_decision_event("study-test", "v1", "d1"))
    append_event(root, _event("study-test", "outcome_recorded", {
        "venture_id": "v1", "decision_id": "d1",
        "outcome_timestamp": "2019-12-01T00:00:00+00:00",
        "metrics": [{"name": "cash", "value": 900, "unit": "usd"}],
        "measurement_method": "synthetic-test",
    }))
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("not after decision" in error for error in report["errors"])


def test_workspace_validation_detects_hash_tampering(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, synthetic_decision_event("study-test", "v1", "d1"))
    path = root / "events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[-1])
    event["payload"]["action"]["description"] = "tampered"
    lines[-1] = json.dumps(event, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("hash mismatch" in error for error in report["errors"])


def test_pseudonymous_id_is_keyed_and_deterministic():
    first = pseudonymous_id("secret", "participant", "alice")
    assert first == pseudonymous_id("secret", "participant", "alice")
    assert first != pseudonymous_id("other-secret", "participant", "alice")
    assert first != pseudonymous_id("secret", "participant", "bob")
    assert "alice" not in first


def test_cli_validation_workspace_roundtrip(tmp_path):
    root = tmp_path / "cli-study"
    assert main(["init-validation-workspace", "--workspace", str(root),
                 "--study-id", "cli-test"]) == 0
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(_event("cli-test", "consent_recorded", {
        "consent_id": "c1", "participant_alias": "p1", "status": "consented",
        "document_ref": "synthetic", "recorded_at": "2020-01-01T00:00:00+00:00",
    })), encoding="utf-8")
    assert main(["append-validation-event", "--workspace", str(root),
                 "--event", str(event_path)]) == 0
    out = tmp_path / "validation.json"
    assert main(["validate-workspace", "--workspace", str(root),
                 "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["valid"] is True


def test_workspace_validation_flags_data_after_withdrawal(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, _event("study-test", "withdrawal_executed", {
        "participant_alias": "p1", "executed_at": "2020-01-02T00:00:00+00:00",
        "deletion_scope": "synthetic-all-data",
    }))
    event = synthetic_decision_event("study-test", "v1", "post-withdrawal")
    event["payload"]["decision_timestamp"] = "2020-01-03T00:00:00+00:00"
    append_event(root, event)
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("after withdrawal" in error for error in report["errors"])


def test_workspace_validation_flags_data_after_withdrawal_request(tmp_path):
    root = _valid_workspace(tmp_path)
    append_event(root, _event("study-test", "withdrawal_requested", {
        "participant_alias": "p1", "requested_at": "2020-01-02T00:00:00+00:00",
        "scope": "synthetic-all-data",
    }))
    event = synthetic_decision_event("study-test", "v1", "post-request")
    event["payload"]["decision_timestamp"] = "2020-01-03T00:00:00+00:00"
    append_event(root, event)
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("after withdrawal" in error for error in report["errors"])
