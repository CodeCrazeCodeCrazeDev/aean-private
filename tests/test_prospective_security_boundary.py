import json
from pathlib import Path

import pytest

from ops.prospective_evidence_system import (
    STORAGE_SEPARATED,
    append_event,
    execute_withdrawal,
    init_workspace,
    quarantine_workspace,
    resolve_security_incident,
    security_boundary_status,
    validate_workspace,
)
from ops.prospective_export import ExportError, audit_export, export_workspace
from ops.prospective_secure_store import (
    SecurePayloadError,
    SecurePayloadStore,
    generate_master_key,
    key_fingerprint,
)

STUDY = "secure-boundary-test"


def event(kind, payload):
    return {
        "study_id": STUDY,
        "kind": kind,
        "evidence_class": "synthetic_fixture",
        "payload": payload,
    }


def consent():
    return event("consent_recorded", {
        "consent_id": "raw-consent-id",
        "participant_alias": "raw-participant-alias",
        "status": "consented",
        "document_ref": "synthetic-consent-doc",
        "recorded_at": "2020-01-01T00:00:00+00:00",
    })


def enrollment():
    return event("venture_enrolled", {
        "venture_id": "raw-venture-id",
        "consent_id": "raw-consent-id",
        "eligibility_check": "synthetic-pass",
        "enrolled_at": "2020-01-02T00:00:00+00:00",
    })


def decision():
    return event("decision_registered", {
        "venture_id": "raw-venture-id",
        "decision_id": "raw-decision-id",
        "decision_timestamp": "2020-01-10T00:00:00+00:00",
        "actor": "synthetic-operator",
        "pre_decision_state": [{
            "name": "cash", "value": 1000, "unit": "usd",
            "observed_at": "2020-01-09T00:00:00+00:00",
            "known_at": "2020-01-09T00:00:00+00:00",
            "basis": "observed", "source_ref": "synthetic-ledger",
        }],
        "action": {"description": "raw sensitive action description", "type": "pricing"},
        "alternatives": [{"description": "defer"}],
        "constraints": [{"description": "zero budget"}],
        "rationale": "security boundary fixture",
    })


def outcome():
    return event("outcome_recorded", {
        "venture_id": "raw-venture-id",
        "decision_id": "raw-decision-id",
        "outcome_timestamp": "2020-02-01T00:00:00+00:00",
        "description": "raw sensitive outcome description",
        "metrics": [{
            "name": "cash", "value": 1100, "unit": "usd",
            "measurement_method": "synthetic measurement",
            "basis": "observed", "source_ref": "synthetic-outcome",
        }],
        "measurement_method": "synthetic measurement",
        "basis": "observed",
    })


def withdrawal(when="2020-02-03T00:00:00+00:00"):
    return event("withdrawal_requested", {
        "participant_alias": "raw-participant-alias",
        "requested_at": when,
        "scope": "all participant-bearing synthetic fixture payloads",
    })


def secure_workspace(tmp_path):
    root = tmp_path / "secure-study"
    master_key = generate_master_key()
    store = SecurePayloadStore(root, master_key)
    init_workspace(
        root, STUDY,
        storage_mode=STORAGE_SEPARATED,
        payload_key_fingerprint=key_fingerprint(master_key))
    return root, master_key, store


def populated_secure_workspace(tmp_path):
    root, master_key, store = secure_workspace(tmp_path)
    stored = [
        append_event(root, consent(), secure_store=store),
        append_event(root, enrollment(), secure_store=store),
        append_event(root, decision(), secure_store=store),
        append_event(root, outcome(), secure_store=store),
    ]
    return root, master_key, store, stored


def test_secure_workspace_separates_plaintext_from_commitment_ledger(tmp_path):
    root, master_key, store, stored = populated_secure_workspace(tmp_path)
    raw = (root / "events.jsonl").read_text(encoding="utf-8")
    for plaintext in (
            "raw-participant-alias", "raw-venture-id", "raw-decision-id",
            "raw sensitive action description", "raw sensitive outcome description"):
        assert plaintext not in raw
    assert "payload_commitment" in raw
    assert "reference_commitments" in raw
    assert master_key.hex() not in raw

    structural = validate_workspace(root)
    assert structural["valid"] is True
    assert structural["security"]["semantic_validation_performed"] is False
    semantic = validate_workspace(root, secure_store=store)
    assert semantic["valid"] is True
    assert semantic["security"]["semantic_validation_performed"] is True
    assert semantic["decisions_registered"] == 1

    encrypted_files = list((root / "payload_ciphertexts").glob("*.json"))
    assert len(encrypted_files) == len(stored)
    for path in encrypted_files:
        blob = path.read_text(encoding="utf-8")
        assert "raw sensitive" not in blob
        assert "raw-participant-alias" not in blob
        assert master_key.hex() not in blob


def test_secure_workspace_rejects_wrong_key_and_ciphertext_tampering(tmp_path):
    root, _master_key, store, stored = populated_secure_workspace(tmp_path)
    rows = tmp_path / "rows.jsonl"
    manifest = tmp_path / "manifest.json"
    wrong_store = SecurePayloadStore(root, generate_master_key())
    with pytest.raises((ExportError, SecurePayloadError)):
        export_workspace(root, rows, manifest, allow_synthetic=True,
                         secure_store=wrong_store)

    commitment = stored[-1]["payload_commitment"]
    payload_path = root / "payload_ciphertexts" / f"{commitment['payload_ref']}.json"
    record = json.loads(payload_path.read_text(encoding="utf-8"))
    record["ciphertext"] = "00" + record["ciphertext"][2:]
    payload_path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    report = validate_workspace(root, secure_store=store)
    assert report["valid"] is False
    assert any("ciphertext" in error for error in report["errors"])


def test_unreferenced_secure_payload_files_fail_closed(tmp_path):
    root, _master_key, store, stored = populated_secure_workspace(tmp_path)
    commitment = stored[-1]["payload_commitment"]
    source = root / "payload_ciphertexts" / f"{commitment['payload_ref']}.json"
    orphan = root / "payload_ciphertexts" / "pyl_orphanedinterruptedwrite.json"
    orphan.write_bytes(source.read_bytes())
    report = validate_workspace(root, secure_store=store)
    assert report["valid"] is False
    assert any("unreferenced encrypted payload" in error for error in report["errors"])


def test_secure_review_payloads_reject_unintended_participant_fields(tmp_path):
    root, _master_key, store, stored = populated_secure_workspace(tmp_path)
    bad_review = event("review_recorded", {
        "target_event_id": stored[-1]["event_id"],
        "target_event_hash": stored[-1]["event_hash"],
        "reviewer_id": "synthetic-reviewer",
        "verdict": "accepted",
        "reviewed_at": "2020-02-02T00:00:00+00:00",
        "participant_notes": "must not be stored as non-identifying review metadata",
    })
    with pytest.raises(ValueError, match="non-identifying metadata"):
        append_event(root, bad_review, secure_store=store)


def test_withdrawal_executes_cryptographic_erasure_and_blocks_export(tmp_path):
    root, _master_key, store, _stored = populated_secure_workspace(tmp_path)
    append_event(root, withdrawal(), secure_store=store)
    cert = execute_withdrawal(
        root, "raw-participant-alias", "2020-02-04T00:00:00+00:00", store)
    assert cert["status"] == "complete"
    assert cert["physical_deletion_guaranteed"] is False
    assert cert["payload_deletions"]
    assert "raw-participant-alias" not in json.dumps(cert)

    raw = (root / "events.jsonl").read_text(encoding="utf-8")
    assert "raw-participant-alias" not in raw
    assert not list((root / "payload_ciphertexts").glob("*.json"))
    report = validate_workspace(root)
    assert report["valid"] is True
    assert report["security"]["semantic_validation_performed"] is False
    assert report["security"]["erased_payload_commitments"] >= 1

    rows = tmp_path / "rows.jsonl"
    manifest = tmp_path / "manifest.json"
    with pytest.raises(ExportError):
        export_workspace(root, rows, manifest, allow_synthetic=True,
                         secure_store=store)
    assert not rows.exists()
    assert not manifest.exists()


def test_secure_export_then_withdrawal_makes_export_stale_and_unusable(tmp_path):
    root, _master_key, store, _stored = populated_secure_workspace(tmp_path)
    rows = tmp_path / "rows.jsonl"
    manifest = tmp_path / "manifest.json"
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           secure_store=store)
    assert out["row_count"] == 1
    append_event(root, withdrawal(), secure_store=store)
    execute_withdrawal(root, "raw-participant-alias",
                       "2020-02-04T00:00:00+00:00", store)
    audit = audit_export(root, rows, manifest)
    assert audit["valid"] is True
    assert audit["stale"] is True
    assert audit["withdrawal_after_export"] is True
    assert audit["usable_for_training"] is False
    assert "participant_alias" not in json.dumps(audit)


def test_export_aborts_before_write_when_direct_identifier_is_present(tmp_path):
    root, _master_key, store, _stored = populated_secure_workspace(tmp_path)
    leaking = decision()
    leaking["payload"]["decision_id"] = "raw-decision-id-2"
    synthetic_address = "synthetic" + "@" + "example.invalid"
    leaking["payload"]["action"]["description"] = "contact " + synthetic_address + " before launch"
    leaking["payload"]["decision_timestamp"] = "2020-01-11T00:00:00+00:00"
    append_event(root, leaking, secure_store=store)
    leaking_outcome = outcome()
    leaking_outcome["payload"]["decision_id"] = "raw-decision-id-2"
    leaking_outcome["payload"]["outcome_timestamp"] = "2020-02-02T00:00:00+00:00"
    append_event(root, leaking_outcome, secure_store=store)
    rows = tmp_path / "leaky-rows.jsonl"
    manifest = tmp_path / "leaky-manifest.json"
    with pytest.raises(ExportError, match="direct identifier scan failed"):
        export_workspace(root, rows, manifest, allow_synthetic=True,
                         secure_store=store)
    assert not rows.exists()
    assert not manifest.exists()


def test_security_incident_quarantine_blocks_export_until_reviewed_resolution(tmp_path):
    root, _master_key, store, _stored = populated_secure_workspace(tmp_path)
    incident = quarantine_workspace(root, "synthetic incident drill")
    assert incident["active"] is True
    rows = tmp_path / "rows.jsonl"
    manifest = tmp_path / "manifest.json"
    with pytest.raises(PermissionError, match="quarantined"):
        export_workspace(root, rows, manifest, allow_synthetic=True,
                         secure_store=store)
    with pytest.raises(ValueError):
        resolve_security_incident(root, "")
    resolved = resolve_security_incident(root, "synthetic-independent-recovery-review")
    assert resolved["active"] is False
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           secure_store=store)
    assert out["row_count"] == 1


def test_active_mode_requires_separated_storage(tmp_path):
    with pytest.raises(ValueError, match="separated encrypted"):
        init_workspace(tmp_path / "active-inline", STUDY, mode="approved_active")
    status = security_boundary_status(populated_secure_workspace(tmp_path)[0])
    assert status["storage_mode"] == STORAGE_SEPARATED
    assert status["participant_payloads_in_immutable_events"] is False
    assert status["master_key_stored_in_workspace"] is False
    assert status["not_production_approval"] is True
