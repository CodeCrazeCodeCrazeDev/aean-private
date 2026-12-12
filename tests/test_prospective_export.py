import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops.prospective_activation import ACTIVATION_APPROVAL_TYPES
from ops.prospective_evidence_system import (
    STORAGE_SEPARATED,
    activate_workspace as activate_workspace_signed,
    append_event,
    init_workspace,
    load_state,
    record_activation_approval,
)
from ops.prospective_secure_store import SecurePayloadStore, generate_master_key, key_fingerprint
from ops.prospective_export import (
    EXPORT_AUTHORITY_ROLE,
    REVIEW_ROLE,
    ExportError,
    attach_authorization_signature,
    attach_review_signature,
    bind_authorization_to_workspace,
    audit_export,
    export_workspace,
)
import ops.prospective_export as prospective_export
from scripts.prospective_decision_log import main as cli_main

STUDY = "export-test"


def event(kind, payload, evidence_class="synthetic_fixture"):
    return {
        "study_id": STUDY,
        "kind": kind,
        "evidence_class": evidence_class,
        "payload": payload,
    }


def keypair():
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return key, pem


def write_registry(path, pem, reviewer_id="rev-independent", *,
                   active=True, roles=None):
    path.write_text(json.dumps({
        "schema": "prospective-reviewer-registry-v1",
        "reviewers": [{
            "reviewer_id": reviewer_id,
            "public_key_pem": pem,
            "active": active,
            "roles": [REVIEW_ROLE] if roles is None else roles,
        }],
    }), encoding="utf-8")
    return path


def write_registry_entries(path, entries):
    path.write_text(json.dumps({
        "schema": "prospective-reviewer-registry-v1",
        "reviewers": entries,
    }), encoding="utf-8")
    return path


def registry_entry(reviewer_id, pem, roles, active=True):
    return {
        "reviewer_id": reviewer_id,
        "public_key_pem": pem,
        "active": active,
        "roles": roles,
    }


def activate_workspace(root, key_sink=None):
    registry_path = root.parent / (root.name + "-activation-registry.json")
    approvers = []
    keys = {}
    for kind in ACTIVATION_APPROVAL_TYPES:
        key, pem = keypair()
        approver_id = "fixture-" + kind.replace("_", "-")
        keys[kind] = (approver_id, key)
        approvers.append({
            "approver_id": approver_id,
            "public_key_pem": pem,
            "active": True,
            "approval_types": [kind],
        })
    registry_path.write_text(json.dumps({
        "schema": "prospective-activation-authority-registry-v1",
        "approvers": approvers,
    }), encoding="utf-8")
    for index, kind in enumerate(ACTIVATION_APPROVAL_TYPES):
        approver_id, key = keys[kind]
        record_activation_approval(
            root, approval_type=kind, approved=True,
            approval_ref="fixture-approval-" + kind,
            approved_at=f"2020-01-0{index + 1}T00:00:00+00:00",
            approver_id=approver_id, private_key=key,
            registry_path=registry_path)
    if key_sink is not None:
        key_sink.extend((kind, keys[kind][0], keys[kind][1], registry_path)
                        for kind in ACTIVATION_APPROVAL_TYPES)
    return activate_workspace_signed(root, registry_path)


def controlled_retention_policy():
    return {
        "participant_payload_retention": "controlled fabricated security fixture only; retention review required before real use",
        "commitment_retention": "non-identifying commitments only",
        "deletion_propagation": "exports, backups and derived artifacts require revocation/deletion review",
        "backup_policy": "no real-participant backup authorized in fixture",
        "access_control_review": "fixture access-control placeholder, not operational approval",
    }


def init_secure_active_workspace(root):
    master_key = generate_master_key()
    store = SecurePayloadStore(root, master_key)
    init_workspace(
        root, STUDY, mode="approved_active",
        storage_mode=STORAGE_SEPARATED,
        payload_key_fingerprint=key_fingerprint(master_key),
        retention_policy=controlled_retention_policy())
    return store


def unsigned_authorization(study_id=STUDY):
    return {
        "schema": "prospective-export-authorization-v1",
        "study_id": study_id,
        "approvals": {
            "operator_protocol_approval": True,
            "ethics_privacy_review": True,
            "independent_schema_review": True,
            "independent_qualification_review": True,
        },
        "license": {
            "license_id": "controlled-test-license",
            "restrictions": ["security fixture only", "no distribution"],
        },
        "privacy_status": "deidentified",
        "source_id": "controlled-active-export-test",
        "source_version": "fixture-v1",
    }


def write_authorization(path, key, signer_id="export-authority", study_id=STUDY,
                        workspace=None):
    payload = unsigned_authorization(study_id)
    if workspace is not None:
        payload = bind_authorization_to_workspace(payload, load_state(workspace), workspace)
    payload = attach_authorization_signature(payload, key, signer_id)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def real_event(kind, payload):
    return event(kind, payload, evidence_class="real_participant")


def as_real(evt):
    copied = dict(evt)
    copied["evidence_class"] = "real_participant"
    return copied


def review(target_event, key, reviewer_id="rev-independent", verdict="accepted",
           reviewed_at="2020-02-02T00:00:00+00:00"):
    payload = {
        "target_event_id": target_event["event_id"],
        "target_event_hash": target_event["event_hash"],
        "reviewer_id": reviewer_id,
        "verdict": verdict,
        "reviewed_at": reviewed_at,
    }
    return event("review_recorded", attach_review_signature(payload, key))


def decision(venture="v1", decision_id="d1", *, timestamp="2020-01-10T00:00:00+00:00",
             state_known_at="2020-01-09T00:00:00+00:00"):
    return event("decision_registered", {
        "venture_id": venture,
        "decision_id": decision_id,
        "decision_timestamp": timestamp,
        "actor": "venture_operator",
        "assignment_type": "observational",
        "pre_decision_state": [{
            "name": "cash", "value": 1000, "unit": "usd",
            "observed_at": "2020-01-09T00:00:00+00:00",
            "known_at": state_known_at,
            "basis": "observed", "source_ref": "synthetic-ledger",
        }],
        "action": {
            "description": "synthetic price experiment",
            "type": "pricing",
            "parameters": {"price": 10},
            "basis": "reported_by_source",
            "source_ref": "synthetic-decision-log",
        },
        "alternatives": [{"description": "defer"}],
        "constraints": [{"description": "zero budget"}],
        "rationale": "software validation fixture",
        "attachments": [],
    })


def expected(venture="v1", decision_id="d1"):
    return event("expected_outcome_registered", {
        "venture_id": venture,
        "decision_id": decision_id,
        "metric": "cash",
        "expected_value": 1100,
        "unit": "usd",
        "horizon": "2020-02-01",
        "observation_window": {"end": "2020-02-01T00:00:00+00:00"},
    })


def outcome(venture="v1", decision_id="d1", *,
            timestamp="2020-02-01T00:00:00+00:00"):
    return event("outcome_recorded", {
        "venture_id": venture,
        "decision_id": decision_id,
        "outcome_timestamp": timestamp,
        "description": "synthetic realized cash outcome",
        "metrics": [{
            "name": "cash", "value": 1100, "unit": "usd",
            "measurement_method": "synthetic measurement",
            "basis": "observed", "source_ref": "synthetic-outcome-log",
        }],
        "measurement_method": "synthetic measurement",
        "basis": "observed",
    })


def consent(consent_id="c1", alias="p1", status="consented"):
    return event("consent_recorded", {
        "consent_id": consent_id,
        "participant_alias": alias,
        "status": status,
        "document_ref": "synthetic-consent-v1",
        "recorded_at": "2020-01-01T00:00:00+00:00",
    })


def enrollment(venture="v1", consent_id="c1"):
    return event("venture_enrolled", {
        "venture_id": venture,
        "consent_id": consent_id,
        "eligibility_check": "synthetic-pass",
        "enrolled_at": "2020-01-02T00:00:00+00:00",
    })


def withdrawal(alias="p1", when="2020-02-03T00:00:00+00:00"):
    return event("withdrawal_requested", {
        "participant_alias": alias,
        "requested_at": when,
        "scope": "all synthetic data",
    })


def base_workspace(tmp_path, key=None, *, sign_reviews=True):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    de = append_event(root, decision())
    append_event(root, expected())
    oe = append_event(root, outcome())
    if sign_reviews and key is not None:
        append_event(root, review(de, key))
        append_event(root, review(oe, key,
                                  reviewed_at="2020-02-02T00:01:00+00:00"))
    return root, de, oe


def active_real_workspace(tmp_path, key, key_sink=None, dirname="active-study"):
    """Controlled fabricated active-mode fixture; it contains no participant data."""
    root = tmp_path / dirname
    store = init_secure_active_workspace(root)
    activate_workspace(root, key_sink=key_sink)
    append_event(root, as_real(consent()), secure_store=store)
    append_event(root, as_real(enrollment()), secure_store=store)
    de = append_event(root, as_real(decision()), secure_store=store)
    append_event(root, as_real(expected()), secure_store=store)
    oe = append_event(root, as_real(outcome()), secure_store=store)
    append_event(root, as_real(review(de, key)), secure_store=store)
    append_event(root, as_real(review(
        oe, key, reviewed_at="2020-02-02T00:01:00+00:00")), secure_store=store)
    return root, de, oe, store


def active_registry_keys(tmp_path):
    review_key, review_pem = keypair()
    authority_key, authority_pem = keypair()
    registry = write_registry_entries(tmp_path / "active-reviewers.json", [
        registry_entry("rev-independent", review_pem, [REVIEW_ROLE]),
        registry_entry("export-authority", authority_pem, [EXPORT_AUTHORITY_ROLE]),
    ])
    return review_key, authority_key, registry


def export_paths(tmp_path, suffix=""):
    return (tmp_path / f"rows{suffix}.jsonl",
            tmp_path / f"manifest{suffix}.json")


def test_synthetic_export_is_deterministic_namespaced_and_never_eligible(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    assert out["dataset_eligibility_classification"] == "software_validation_only_not_eligible"
    assert out["counts_toward_frozen_gate"] is False
    assert out["usable_for_training"] is False
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert len(exported) == 1
    row = exported[0]
    assert row["synthetic"] is True
    assert row["independent_review_status"] == "passed"
    assert row["decision_actor"] == "venture_operator"
    assert row["venture_id"] != "v1"
    assert row["decision_id"] != "d1"
    assert row["evidence_provenance"]["event_refs"]["decision"]
    assert row["action"]["alternatives"] == [{"description": "defer"}]
    assert row["decision_expectations"]["registered"][0]["metric"] == "cash"
    assert row["decision_expectations"]["registered"][0]["event_ref"]
    assert row["evidence_provenance"]["event_refs"]["expected_outcomes"]
    assert out["validation_report"]["row_counts"]["rejected"] == 1

    rows2, manifest2 = export_paths(tmp_path, "-again")
    out2 = export_workspace(root, rows2, manifest2, allow_synthetic=True,
                            reviewer_registry_path=registry)
    assert out2["rows_sha256"] == out["rows_sha256"]
    assert rows2.read_bytes() == rows.read_bytes()
    assert manifest2.read_bytes() == manifest.read_bytes()


def test_synthetic_export_requires_explicit_authorization_flag(tmp_path):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(PermissionError, match="allow_synthetic"):
        export_workspace(root, rows, manifest)
    assert not rows.exists()
    assert not manifest.exists()


def test_missing_consent_fails_closed(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, enrollment())
    append_event(root, decision())
    append_event(root, outcome())
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(ExportError, match="workspace validation failed"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not rows.exists()
    assert not manifest.exists()


def test_revoked_or_refused_consent_is_excluded(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent(status="refused"))
    append_event(root, enrollment())
    append_event(root, decision())
    append_event(root, outcome())
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    assert out["row_count"] == 0
    assert out["excluded_decisions"][0]["reason"] == "consent is not active"


def test_review_without_full_target_hash_binding_is_not_independent(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, de, oe = base_workspace(tmp_path, key=None, sign_reviews=False)
    for target in (de, oe):
        unsigned = {
            "target_event_id": target["event_id"],
            "reviewer_id": "rev-independent",
            "verdict": "accepted",
            "reviewed_at": "2020-02-02T00:00:00+00:00",
        }
        append_event(root, event("review_recorded",
                                 attach_review_signature(unsigned, key)))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert exported[0]["independent_review_status"] == "pending"
    assert out["review_security"]["invalid_or_unauthorized_review_events"] >= 2


def test_review_predating_target_event_is_not_independent(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, de, oe = base_workspace(tmp_path, key=None, sign_reviews=False)
    append_event(root, review(de, key, reviewed_at="2020-01-01T00:00:00+00:00"))
    append_event(root, review(oe, key, reviewed_at="2020-01-01T00:00:00+00:00"))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert exported[0]["independent_review_status"] == "pending"
    assert out["review_security"]["invalid_or_unauthorized_review_events"] >= 2


def test_forged_reviewer_identity_does_not_count_as_independent_review(tmp_path):
    key, _pem = keypair()
    attacker, attacker_pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", attacker_pem)
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    de = append_event(root, decision())
    oe = append_event(root, outcome())
    # Registry contains the attacker's key under the legitimate reviewer id,
    # but the payload is signed by a different key.
    append_event(root, review(de, key))
    append_event(root, review(oe, key,
                              reviewed_at="2020-02-02T00:01:00+00:00"))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert exported[0]["independent_review_status"] == "pending"
    assert out["review_security"]["invalid_or_unauthorized_review_events"] >= 2


def test_later_signed_rejection_supersedes_earlier_acceptance(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, de, _oe = base_workspace(tmp_path, key)
    append_event(root, review(
        de, key, verdict="rejected", reviewed_at="2020-02-03T00:00:00+00:00"))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    assert out["dataset_eligibility_classification"] == "software_validation_only_not_eligible"
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert exported
    assert all(row["independent_review_status"] == "pending" for row in exported)
    assert out["eligible_rows"] == 0


def test_reviewer_rejection_is_not_overridden_by_another_reviewer(tmp_path):
    first_key, first_pem = keypair()
    second_key, second_pem = keypair()
    registry = write_registry_entries(tmp_path / "reviewers.json", [
        registry_entry("rev-independent", first_pem, [REVIEW_ROLE]),
        registry_entry("rev-second", second_pem, [REVIEW_ROLE]),
    ])
    root, de, oe = base_workspace(tmp_path / "base", first_key)
    append_event(root, review(
        oe, second_key, reviewer_id="rev-second",
        reviewed_at="2020-02-02T00:02:00+00:00"))
    append_event(root, review(
        de, second_key, reviewer_id="rev-second", verdict="rejected",
        reviewed_at="2020-02-03T00:00:00+00:00"))
    rows, manifest = export_paths(tmp_path / "out")
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    assert out["dataset_eligibility_classification"] == "software_validation_only_not_eligible"
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert exported
    assert all(row["independent_review_status"] == "pending" for row in exported)
    assert out["eligible_rows"] == 0


def test_duplicate_decisions_fail_workspace_and_export(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    append_event(root, decision())
    append_event(root, decision())
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(ExportError, match="workspace validation failed"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not rows.exists()


def test_cross_venture_local_id_collision_gets_distinct_canonical_ids(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent("c1", "p1"))
    append_event(root, consent("c2", "p2"))
    append_event(root, enrollment("v1", "c1"))
    append_event(root, enrollment("v2", "c2"))
    for venture in ("v1", "v2"):
        de = append_event(root, decision(venture, "same-local-id"))
        oe = append_event(root, outcome(venture, "same-local-id"))
        append_event(root, review(de, key))
        append_event(root, review(oe, key,
                                  reviewed_at="2020-02-02T00:01:00+00:00"))
    rows, manifest = export_paths(tmp_path)
    export_workspace(root, rows, manifest, allow_synthetic=True,
                     reviewer_registry_path=registry)
    exported = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()]
    assert len(exported) == 2
    assert exported[0]["venture_id"] != exported[1]["venture_id"]
    assert exported[0]["decision_id"] != exported[1]["decision_id"]


def test_outcome_leakage_is_rejected_in_manifest(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    de = append_event(root, decision(state_known_at="2020-01-11T00:00:00+00:00"))
    oe = append_event(root, outcome())
    append_event(root, review(de, key))
    append_event(root, review(oe, key,
                              reviewed_at="2020-02-02T00:01:00+00:00"))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    result = next(iter(out["row_results"].values()))
    assert result["status"] == "rejected"
    assert any("leakage" in error for error in result["errors"])


def test_invalid_timestamp_is_refused_at_append_time(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    bad = decision(timestamp="not-a-time")
    with pytest.raises(ValueError, match="invalid ISO timestamp"):
        append_event(root, bad)


def test_naive_timestamp_is_refused_as_temporally_ambiguous(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    naive = consent()
    naive["payload"]["recorded_at"] = "2020-01-01T00:00:00"
    with pytest.raises(ValueError, match="timezone"):
        append_event(root, naive)


def test_unknown_consent_status_is_refused_at_append_time(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    bad = consent(status="yes")
    with pytest.raises(ValueError, match="consent status"):
        append_event(root, bad)


def test_duplicate_consent_identity_is_rejected_as_replay_or_state_conflict(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, consent(status="refused"))
    report = prospective_export.validate_workspace(root)
    assert report["valid"] is False
    assert any("duplicate consent" in error for error in report["errors"])


def test_modified_historical_event_invalidates_export(tmp_path):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    path = root / "events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    changed = json.loads(lines[2])
    changed["payload"]["action"]["description"] = "tampered"
    lines[2] = json.dumps(changed, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(ExportError, match="workspace validation failed"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not rows.exists()


def test_interrupted_row_write_leaves_no_partial_export(tmp_path, monkeypatch):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    real_replace = os.replace

    def fail_first(src, dst):
        raise OSError("simulated interrupted write")

    monkeypatch.setattr(os, "replace", fail_first)
    with pytest.raises(OSError, match="interrupted"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    monkeypatch.setattr(os, "replace", real_replace)
    assert not rows.exists()
    assert not manifest.exists()
    assert not list(tmp_path.glob("rows.jsonl.tmp-*"))


def test_manifest_write_failure_leaves_rows_cryptographically_unusable(tmp_path, monkeypatch):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)

    def fail_manifest(path, payload):
        raise OSError("simulated manifest interruption")

    monkeypatch.setattr(prospective_export, "atomic_write_json", fail_manifest)
    with pytest.raises(OSError, match="manifest interruption"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert rows.exists()
    assert not manifest.exists()
    with pytest.raises(ExportError, match="manifest missing"):
        audit_export(root, rows, manifest)


def test_concurrent_workspace_update_aborts_export_before_manifest(tmp_path, monkeypatch):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    original = prospective_export.write_jsonl_atomic

    def concurrent_write(path, exported_rows):
        append_event(root, withdrawal())
        return original(path, exported_rows)

    monkeypatch.setattr(prospective_export, "write_jsonl_atomic", concurrent_write)
    with pytest.raises(RuntimeError, match="workspace changed during export"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not manifest.exists()


def test_concurrent_protocol_state_update_aborts_export(tmp_path, monkeypatch):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    original = prospective_export.write_jsonl_atomic

    def mutate_state(path, exported_rows):
        state_path = root / "protocol_state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["security_incident"] = {"active": True, "reason": "concurrent mutation drill"}
        state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return original(path, exported_rows)

    monkeypatch.setattr(prospective_export, "write_jsonl_atomic", mutate_state)
    with pytest.raises(RuntimeError, match="workspace changed during export"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not manifest.exists()


def test_real_export_requires_activation_and_authorization(tmp_path):
    root = tmp_path / "study"
    store = init_secure_active_workspace(root)
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(PermissionError, match="activation"):
        export_workspace(root, rows, manifest, secure_store=store)
    assert not rows.exists()
    assert not manifest.exists()


def test_active_export_requires_valid_signed_authorization(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    root, _de, _oe, store = active_real_workspace(tmp_path, review_key)
    authorization = write_authorization(
        tmp_path / "authorization.json", authority_key, workspace=root)
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest,
                           reviewer_registry_path=registry,
                           authorization_path=authorization,
                           secure_store=store)
    assert out["dataset_eligibility_classification"] == \
        "eligible_subject_to_frozen_gate_and_independent_qualification"
    assert out["eligible_rows"] == 1
    assert out["counts_toward_frozen_gate"] is True

    unsigned = tmp_path / "unsigned-authorization.json"
    unsigned.write_text(json.dumps(bind_authorization_to_workspace(
        unsigned_authorization(), load_state(root), root)), encoding="utf-8")
    rows2, manifest2 = export_paths(tmp_path, "-unsigned")
    with pytest.raises(PermissionError, match="signature invalid"):
        export_workspace(root, rows2, manifest2,
                         reviewer_registry_path=registry,
                         authorization_path=unsigned,
                         secure_store=store)
    assert not rows2.exists()
    assert not manifest2.exists()

    tampered = tmp_path / "tampered-authorization.json"
    signed = json.loads(authorization.read_text(encoding="utf-8"))
    signed["authorization_signer_id"] = "rev-independent"
    signed["authorization_authentication"]["signer_id"] = "rev-independent"
    tampered.write_text(json.dumps(signed), encoding="utf-8")
    rows3, manifest3 = export_paths(tmp_path, "-tampered")
    with pytest.raises(PermissionError, match="signature invalid"):
        export_workspace(root, rows3, manifest3,
                         reviewer_registry_path=registry,
                         authorization_path=tampered,
                         secure_store=store)
    assert not rows3.exists()
    assert not manifest3.exists()


def test_active_export_uses_keyed_reference_commitments_not_unsalted_local_hashes(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    root, de, _oe, store = active_real_workspace(tmp_path, review_key)
    authorization = write_authorization(
        tmp_path / "authorization.json", authority_key, workspace=root)
    rows, manifest = export_paths(tmp_path)
    export_workspace(root, rows, manifest,
                     reviewer_registry_path=registry,
                     authorization_path=authorization,
                     secure_store=store)
    row = json.loads(rows.read_text(encoding="utf-8").splitlines()[0])
    refs = de["reference_commitments"]
    assert row["venture_id"] == refs["venture_ref"]
    assert row["decision_id"] == refs["decision_ref"]
    assert row["venture_id"] != prospective_export._derived_id(
        "controlled-active-export-test", "venture", "v1")
    assert row["decision_id"] != prospective_export._derived_id(
        "controlled-active-export-test", "decision", "v1", "d1")
    assert row["venture_id"] != "v1"
    assert row["decision_id"] != "d1"


def test_export_authorization_approvals_are_explicit_and_strictly_boolean(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    root, _de, _oe, store = active_real_workspace(tmp_path, review_key)
    rows, manifest = export_paths(tmp_path, "-truthy")
    truthy = bind_authorization_to_workspace(
        unsigned_authorization(), load_state(root), root)
    truthy["approvals"]["ethics_privacy_review"] = "yes"
    truthy_path = tmp_path / "truthy-authorization.json"
    truthy_path.write_text(json.dumps(attach_authorization_signature(
        truthy, authority_key, "export-authority")), encoding="utf-8")
    with pytest.raises(PermissionError, match="approvals incomplete"):
        export_workspace(root, rows, manifest,
                         reviewer_registry_path=registry,
                         authorization_path=truthy_path,
                         secure_store=store)

    missing = bind_authorization_to_workspace(
        unsigned_authorization(), load_state(root), root)
    del missing["approvals"]["independent_schema_review"]
    missing_path = tmp_path / "missing-authorization.json"
    missing_path.write_text(json.dumps(attach_authorization_signature(
        missing, authority_key, "export-authority")), encoding="utf-8")
    rows2, manifest2 = export_paths(tmp_path, "-missing")
    with pytest.raises(PermissionError, match="approvals incomplete"):
        export_workspace(root, rows2, manifest2,
                         reviewer_registry_path=registry,
                         authorization_path=missing_path,
                         secure_store=store)
    assert not rows.exists()
    assert not rows2.exists()


def test_export_authorization_activation_chain_binding_detects_stale_authority_state(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    activation_keys = []
    root, _de, _oe, store = active_real_workspace(
        tmp_path, review_key, key_sink=activation_keys)
    authorization = write_authorization(
        tmp_path / "authorization.json", authority_key, workspace=root)
    kind, approver_id, key, activation_registry = next(
        item for item in activation_keys if item[0] == "operator_protocol_approval")
    record_activation_approval(
        root, approval_type=kind, approved=True,
        approval_ref="fixture-approval-updated", approved_at="2020-01-05T00:00:00+00:00",
        approver_id=approver_id, private_key=key, registry_path=activation_registry)
    activate_workspace_signed(root, activation_registry)
    rows, manifest = export_paths(tmp_path, "-stale-authorization")
    with pytest.raises(PermissionError, match="activation chain binding is stale"):
        export_workspace(root, rows, manifest,
                         reviewer_registry_path=registry,
                         authorization_path=authorization,
                         secure_store=store)
    assert not rows.exists()
    assert not manifest.exists()


def test_repeated_outcomes_do_not_count_as_independent_decisions(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    root, de, _oe, store = active_real_workspace(tmp_path, review_key)
    authorization = write_authorization(
        tmp_path / "authorization.json", authority_key, workspace=root)
    second = append_event(root, as_real(outcome(
        timestamp="2020-03-01T00:00:00+00:00")), secure_store=store)
    append_event(root, as_real(review(
        second, review_key,
        reviewed_at="2020-03-02T00:00:00+00:00")), secure_store=store)
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest,
                           reviewer_registry_path=registry,
                           authorization_path=authorization,
                           secure_store=store)
    assert out["row_count"] == 2
    assert out["unique_decision_count"] == 1
    assert out["repeated_outcome_association_rows"] == 1
    assert out["eligible_rows"] == 2
    assert out["eligible_unique_decisions"] == 1
    assert "not outcome rows" in out["independent_sample_interpretation"]


def test_active_export_rejects_synthetic_contamination(tmp_path):
    review_key, authority_key, registry = active_registry_keys(tmp_path)
    root, _de, _oe, store = active_real_workspace(tmp_path, review_key)
    authorization = write_authorization(
        tmp_path / "authorization.json", authority_key, workspace=root)
    append_event(root, consent("c-contamination", "p-contamination"), secure_store=store)
    rows, manifest = export_paths(tmp_path)
    with pytest.raises(ExportError, match="synthetic contamination"):
        export_workspace(root, rows, manifest,
                         reviewer_registry_path=registry,
                         authorization_path=authorization,
                         secure_store=store)
    assert not rows.exists()
    assert not manifest.exists()


def test_trailing_event_bytes_abort_export_even_when_chain_head_is_unchanged(tmp_path, monkeypatch):
    key, _pem = keypair()
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    original = prospective_export.write_jsonl_atomic

    def whitespace_write(path, exported_rows):
        with open(root / "events.jsonl", "ab") as fh:
            fh.write(b"\n")
        return original(path, exported_rows)

    monkeypatch.setattr(prospective_export, "write_jsonl_atomic", whitespace_write)
    with pytest.raises(RuntimeError, match="workspace changed during export"):
        export_workspace(root, rows, manifest, allow_synthetic=True)
    assert not manifest.exists()


def test_withdrawal_before_export_excludes_participant_rows(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, _de, _oe = base_workspace(tmp_path, key)
    append_event(root, withdrawal())
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True,
                           reviewer_registry_path=registry)
    assert out["row_count"] == 0
    assert any("withdrawal" in item["reason"] for item in out["excluded_decisions"])
    assert rows.read_text(encoding="utf-8") == ""


def test_withdrawal_after_export_makes_bundle_stale_and_unusable(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    export_workspace(root, rows, manifest, allow_synthetic=True,
                     reviewer_registry_path=registry)
    append_event(root, withdrawal())
    report = audit_export(root, rows, manifest)
    assert report["valid"] is True
    assert report["stale"] is True
    assert report["withdrawal_after_export"] is True
    assert report["usable_for_training"] is False
    assert report["counts_toward_frozen_gate"] is False


def test_manifest_row_results_are_not_truncated_at_200_rows(tmp_path):
    root = tmp_path / "study"
    init_workspace(root, STUDY)
    append_event(root, consent())
    append_event(root, enrollment())
    for index in range(205):
        decision_id = f"d{index}"
        append_event(root, decision(decision_id=decision_id))
        append_event(root, outcome(decision_id=decision_id))
    rows, manifest = export_paths(tmp_path)
    out = export_workspace(root, rows, manifest, allow_synthetic=True)
    assert out["row_count"] == 205
    assert len(out["row_results"]) == 205
    assert out["validation_report"]["ledger_examples_truncated"] is False


def test_cli_export_and_withdrawal_audit_roundtrip(tmp_path):
    key, pem = keypair()
    registry = write_registry(tmp_path / "reviewers.json", pem)
    root, _de, _oe = base_workspace(tmp_path, key)
    rows, manifest = export_paths(tmp_path)
    assert cli_main([
        "export-canonical", "--workspace", str(root),
        "--rows-out", str(rows), "--manifest-out", str(manifest),
        "--allow-synthetic-fixtures", "--reviewer-registry", str(registry),
    ]) == 0
    audit_out = tmp_path / "audit.json"
    assert cli_main([
        "audit-export", "--workspace", str(root), "--rows", str(rows),
        "--manifest", str(manifest), "--out", str(audit_out),
    ]) == 0
    report = json.loads(audit_out.read_text(encoding="utf-8"))
    assert report["valid"] is True
    append_event(root, withdrawal())
    assert cli_main([
        "audit-export", "--workspace", str(root), "--rows", str(rows),
        "--manifest", str(manifest),
    ]) == 1
