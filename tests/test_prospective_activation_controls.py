import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops.prospective_activation import (
    ACTIVATION_APPROVAL_TYPES,
    attach_activation_signature,
    prepare_activation_approval,
    load_activation_registry,
    append_activation_approval,
)
from ops.prospective_evidence_system import (
    STORAGE_SEPARATED,
    activate_workspace,
    activation_ready,
    append_event,
    init_workspace,
    quarantine_workspace,
    record_activation_approval,
    validate_workspace,
)
from ops.prospective_secure_store import SecurePayloadStore, generate_master_key, key_fingerprint

STUDY = "activation-control-test"


def keypair():
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return key, pem


def retention_policy():
    return {
        "participant_payload_retention": "controlled fabricated security fixture only",
        "commitment_retention": "non-identifying commitments only",
        "deletion_propagation": "exports, backups and derived artifacts require review",
        "backup_policy": "no real participant backup authorized in fixture",
        "access_control_review": "fixture access-control placeholder",
    }


def active_workspace(tmp_path):
    root = tmp_path / "active"
    master_key = generate_master_key()
    store = SecurePayloadStore(root, master_key)
    init_workspace(
        root, STUDY, mode="approved_active", storage_mode=STORAGE_SEPARATED,
        payload_key_fingerprint=key_fingerprint(master_key),
        retention_policy=retention_policy())
    return root, store


def write_activation_registry(path, entries):
    path.write_text(json.dumps({
        "schema": "prospective-activation-authority-registry-v1",
        "approvers": entries,
    }), encoding="utf-8")
    return path


def activation_fixture(tmp_path, root):
    keys = {}
    entries = []
    for kind in ACTIVATION_APPROVAL_TYPES:
        key, pem = keypair()
        approver_id = "fixture-" + kind.replace("_", "-")
        keys[kind] = (approver_id, key)
        entries.append({
            "approver_id": approver_id,
            "public_key_pem": pem,
            "active": True,
            "approval_types": [kind],
        })
    registry_path = write_activation_registry(
        tmp_path / "activation-registry.json", entries)
    return registry_path, keys


def sign_all_approvals(root, registry_path, keys):
    for index, kind in enumerate(ACTIVATION_APPROVAL_TYPES):
        approver_id, key = keys[kind]
        record_activation_approval(
            root, approval_type=kind, approved=True,
            approval_ref="fixture-approval-" + kind,
            approved_at=f"2020-01-0{index + 1}T00:00:00+00:00",
            approver_id=approver_id, private_key=key,
            registry_path=registry_path)
    return activate_workspace(root, registry_path)


def real_consent():
    return {
        "study_id": STUDY,
        "kind": "consent_recorded",
        "evidence_class": "real_participant",
        "payload": {
            "consent_id": "fabricated-consent-no-person",
            "participant_alias": "fabricated-alias-no-person",
            "status": "consented",
            "document_ref": "controlled-fixture",
            "recorded_at": "2020-01-01T00:00:00+00:00",
        },
    }


def test_manual_activation_boolean_flip_is_not_authenticated(tmp_path):
    root, store = active_workspace(tmp_path)
    state_path = root / "protocol_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["activation"]["activated"] = True
    for kind in state["activation"]["required_approvals"]:
        state["activation"]["required_approvals"][kind] = True
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    assert activation_ready(root) is False
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("without a complete authenticated approval chain" in error
               for error in report["errors"])
    with pytest.raises(PermissionError, match="authenticated activation"):
        append_event(root, real_consent(), secure_store=store)


def test_signed_activation_chain_controls_real_append_state(tmp_path):
    root, store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    activation = sign_all_approvals(root, registry_path, keys)
    assert activation["activated"] is True
    assert activation_ready(root) is True
    stored = append_event(root, real_consent(), secure_store=store)
    assert stored["event_id"]
    report = validate_workspace(root, secure_store=store)
    assert report["valid"] is True
    assert report["activation_allows_real_participants"] is True
    assert report["activation_control"]["ready"] is True
    assert report["activation_control"]["latest_decisions"] == {
        kind: True for kind in ACTIVATION_APPROVAL_TYPES
    }


def test_activation_approval_decisions_are_strictly_boolean(tmp_path):
    root, _store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    kind = ACTIVATION_APPROVAL_TYPES[0]
    approver_id, key = keys[kind]
    state = json.loads((root / "protocol_state.json").read_text(encoding="utf-8"))
    unsigned = prepare_activation_approval(
        root, state, approval_type=kind, approved=True,
        approval_ref="fixture", approved_at="2020-01-01T00:00:00+00:00",
        approver_id=approver_id)
    unsigned["approved"] = "yes"
    signed_truthy_string = attach_activation_signature(unsigned, key)
    registry = load_activation_registry(registry_path)
    with pytest.raises(PermissionError, match="strictly Boolean"):
        append_activation_approval(root, state, signed_truthy_string, registry)
    with pytest.raises(ValueError, match="strictly Boolean"):
        prepare_activation_approval(
            root, state, approval_type=kind, approved="true",
            approval_ref="fixture", approved_at="2020-01-01T00:00:00+00:00",
            approver_id=approver_id)

    state["activation"]["required_approvals"][kind] = "yes"
    (root / "protocol_state.json").write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("not strictly Boolean" in error for error in report["errors"])


def test_activation_approval_timestamp_requires_explicit_timezone(tmp_path):
    root, _store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    kind = ACTIVATION_APPROVAL_TYPES[0]
    approver_id, key = keys[kind]
    state = json.loads((root / "protocol_state.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="explicit timezone"):
        prepare_activation_approval(
            root, state, approval_type=kind, approved=True,
            approval_ref="fixture", approved_at="2020-01-01T00:00:00",
            approver_id=approver_id)

    unsigned = prepare_activation_approval(
        root, state, approval_type=kind, approved=True,
        approval_ref="fixture", approved_at="2020-01-01T00:00:00+00:00",
        approver_id=approver_id)
    unsigned["approved_at"] = "2020-01-01T00:00:00"
    signed = attach_activation_signature(unsigned, key)
    registry = load_activation_registry(registry_path)
    with pytest.raises(PermissionError, match="explicit timezone"):
        append_activation_approval(root, state, signed, registry)


def test_wrong_approval_role_and_cross_workspace_replay_are_rejected(tmp_path):
    root, _store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    operator_kind = ACTIVATION_APPROVAL_TYPES[0]
    ethics_kind = ACTIVATION_APPROVAL_TYPES[1]
    operator_id, operator_key = keys[operator_kind]
    state = json.loads((root / "protocol_state.json").read_text(encoding="utf-8"))
    wrong_role = prepare_activation_approval(
        root, state, approval_type=ethics_kind, approved=True,
        approval_ref="wrong-role", approved_at="2020-01-01T00:00:00+00:00",
        approver_id=operator_id)
    signed_wrong_role = attach_activation_signature(wrong_role, operator_key)
    registry = load_activation_registry(registry_path)
    with pytest.raises(PermissionError, match="lacks the approval type"):
        append_activation_approval(root, state, signed_wrong_role, registry)

    sign_all_approvals(root, registry_path, keys)
    other_root, _other_store = active_workspace(tmp_path / "second")
    replayed = (root / "activation_approvals.jsonl").read_bytes()
    (other_root / "activation_approvals.jsonl").write_bytes(replayed)
    with pytest.raises(PermissionError, match="activation approval chain invalid"):
        activate_workspace(other_root, registry_path)


def test_revocation_and_malformed_chain_fail_closed(tmp_path):
    root, store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    sign_all_approvals(root, registry_path, keys)
    assert activation_ready(root) is True

    kind = ACTIVATION_APPROVAL_TYPES[1]
    approver_id, key = keys[kind]
    record_activation_approval(
        root, approval_type=kind, approved=False,
        approval_ref="fixture-revocation", approved_at="2020-01-05T00:00:00+00:00",
        approver_id=approver_id, private_key=key, registry_path=registry_path)
    assert activation_ready(root) is False
    with pytest.raises(PermissionError):
        append_event(root, real_consent(), secure_store=store)
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("activation chain head" in error or "authenticated approval chain" in error
               for error in report["errors"])

    with open(root / "activation_approvals.jsonl", "ab") as fh:
        fh.write(b'{"truncated":')
    assert activation_ready(root) is False
    corrupted = validate_workspace(root)
    assert corrupted["valid"] is False
    assert any("malformed activation approval" in error
               for error in corrupted["activation_control"]["chain_errors"])


def test_reordered_activation_chain_is_rejected_as_replay_tampering(tmp_path):
    root, _store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    sign_all_approvals(root, registry_path, keys)
    chain_path = root / "activation_approvals.jsonl"
    lines = chain_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(ACTIVATION_APPROVAL_TYPES)
    chain_path.write_text("\n".join([lines[1], lines[0]] + lines[2:]) + "\n", encoding="utf-8")
    assert activation_ready(root) is False
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("sequence mismatch" in error or "previous-hash mismatch" in error
               for error in report["activation_control"]["chain_errors"])


def test_security_incident_blocks_real_append_even_when_activation_is_valid(tmp_path):
    root, store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    sign_all_approvals(root, registry_path, keys)
    assert activation_ready(root) is True
    quarantine_workspace(root, "activation-control incident drill")
    assert activation_ready(root) is False
    with pytest.raises(PermissionError):
        append_event(root, real_consent(), secure_store=store)


def test_retention_or_key_binding_change_invalidates_prior_approval(tmp_path):
    root, _store = active_workspace(tmp_path)
    registry_path, keys = activation_fixture(tmp_path, root)
    sign_all_approvals(root, registry_path, keys)
    assert activation_ready(root) is True
    state_path = root / "protocol_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["storage"]["retention_policy"]["backup_policy"] = "changed after approval"
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    assert activation_ready(root) is False
    report = validate_workspace(root)
    assert report["valid"] is False
    assert any("security configuration" in error
               for error in report["activation_control"]["chain_errors"])
