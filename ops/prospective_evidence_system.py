"""Draft-only prospective evidence system backend.

The backend models consent, enrollment, decision registration, expected and
realized outcomes, review, withdrawal and audit events. Its default mode is
``software_validation_only``: synthetic fixtures may exercise the interface,
but real participant records are refused until every activation approval is
explicitly present. It never contacts or recruits anyone.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from ops.prospective_activation import (
    ACTIVATION_APPROVAL_TYPES,
    append_activation_approval,
    attach_activation_signature,
    activation_chain_report,
    activation_validation_report,
    authenticated_activation_ready,
    load_activation_registry,
    prepare_activation_approval,
    write_registry_snapshot,
)
from ops.prospective_secure_store import (
    CERT_DIR,
    KEY_DIR,
    PAYLOAD_DIR,
    SecurePayloadError,
    SecurePayloadStore,
)
from ops.research_resources import atomic_write_json

SCHEMA = "prospective-evidence-system-v1"
STATE_FILE = "protocol_state.json"
EVENTS_FILE = "events.jsonl"
VALID_MODES = {"software_validation_only", "approved_active"}
EVIDENCE_CLASSES = {"synthetic_fixture", "real_participant"}
STORAGE_INLINE = "inline_payloads_v1"
STORAGE_SEPARATED = "separated_encrypted_payloads_v1"
VALID_STORAGE_MODES = {STORAGE_INLINE, STORAGE_SEPARATED}
REQUIRED_RETENTION_FIELDS = {
    "participant_payload_retention",
    "commitment_retention",
    "deletion_propagation",
    "backup_policy",
    "access_control_review",
}
EVENT_TYPES = {
    "consent_recorded",
    "venture_enrolled",
    "decision_registered",
    "expected_outcome_registered",
    "outcome_recorded",
    "review_recorded",
    "withdrawal_requested",
    "withdrawal_executed",
}
REQUIRED_FIELDS = {
    "consent_recorded": [
        "consent_id", "participant_alias", "status", "document_ref", "recorded_at"],
    "venture_enrolled": [
        "venture_id", "consent_id", "eligibility_check", "enrolled_at"],
    "decision_registered": [
        "venture_id", "decision_id", "decision_timestamp", "actor",
        "pre_decision_state", "action"],
    "expected_outcome_registered": [
        "venture_id", "decision_id", "metric", "expected_value", "horizon"],
    "outcome_recorded": [
        "venture_id", "decision_id", "outcome_timestamp", "metrics",
        "measurement_method"],
    "review_recorded": [
        "target_event_id", "reviewer_id", "verdict", "reviewed_at"],
    "withdrawal_requested": [
        "participant_alias", "requested_at", "scope"],
    "withdrawal_executed": [
        "participant_alias", "executed_at", "deletion_scope"],
}
REVIEW_VERDICTS = {"accepted", "rejected", "pending", "needs_changes"}
CONSENT_STATUSES = {"consented", "refused", "revoked", "pending", "withdrawn"}


def canonical_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha256_json(value) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def pseudonymous_id(secret: str, namespace: str, value: str) -> str:
    """Derive a non-reversible pseudonymous identifier without storing it."""
    if not secret or not namespace or not value:
        raise ValueError("secret, namespace and value are required")
    key = hashlib.sha256(secret.encode("utf-8")).digest()
    msg = f"{namespace}\x00{value}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: Path, payload: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _validation_retention_policy() -> dict:
    return {
        "participant_payload_retention": "synthetic validation only; no real participant payload may be stored",
        "commitment_retention": "non-identifying commitments may persist for software-validation audit",
        "deletion_propagation": "not applicable to real participants in validation mode",
        "backup_policy": "validation fixtures only; no real-participant backup permitted",
        "access_control_review": "not an operational access-control approval",
    }


def init_workspace(root: str | os.PathLike, study_id: str,
                   mode: str = "software_validation_only",
                   storage_mode: str = STORAGE_INLINE,
                   payload_key_fingerprint: str | None = None,
                   retention_policy: dict | None = None) -> dict:
    """Initialize an inactive validation workspace; never overwrite evidence."""
    if mode not in VALID_MODES:
        raise ValueError(f"unknown mode {mode}")
    if storage_mode not in VALID_STORAGE_MODES:
        raise ValueError(f"unknown storage mode {storage_mode}")
    if mode == "approved_active" and storage_mode != STORAGE_SEPARATED:
        raise ValueError("approved_active workspaces require separated encrypted payload storage")
    if storage_mode == STORAGE_SEPARATED and not payload_key_fingerprint:
        raise ValueError("separated encrypted storage requires a master-key fingerprint")
    if mode == "approved_active":
        missing = REQUIRED_RETENTION_FIELDS - set((retention_policy or {}).keys())
        if missing:
            raise ValueError("approved_active retention policy missing: " + ", ".join(sorted(missing)))
    if not study_id:
        raise ValueError("study_id is required")
    path = Path(root)
    if (path / STATE_FILE).exists() or (path / EVENTS_FILE).exists():
        raise FileExistsError("prospective evidence workspace already exists")
    path.mkdir(parents=True, exist_ok=True)
    state = {
        "schema": SCHEMA,
        "study_id": study_id,
        "workspace_id": "wsp_" + secrets.token_hex(16),
        "mode": mode,
        "activation": {
            "activated": False,
            "required_approvals": {
                "operator_protocol_approval": False,
                "ethics_privacy_review": False,
                "independent_schema_review": False,
                "independent_qualification_review": False,
            },
        },
        "events_file": EVENTS_FILE,
        "collection_boundary": "no recruitment, personal-data collection or external contact is performed by this backend",
        "storage": {
            "mode": storage_mode,
            "participant_payloads_in_immutable_events": storage_mode == STORAGE_INLINE,
            "payload_key_fingerprint": payload_key_fingerprint,
            "retention_policy": retention_policy or _validation_retention_policy(),
        },
        "security_incident": {"active": False},
    }
    _write_json(path / STATE_FILE, state)
    (path / EVENTS_FILE).write_bytes(b"")
    return state


def record_activation_approval(root: str | os.PathLike, *, approval_type: str,
                               approved: bool, approval_ref: str,
                               approved_at: str, approver_id: str,
                               private_key, registry_path: str | os.PathLike) -> dict:
    """Append one signed activation approval or revocation to the workspace.

    The private key is used only by the caller-controlled signing path and is
    never written to the workspace. Approval records bind the study, workspace,
    storage mode, payload-key fingerprint and retention-policy hash, so copying
    a record into another workspace or replaying it after a security-binding
    change is rejected.
    """
    state = load_state(root)
    registry = load_activation_registry(registry_path)
    unsigned = prepare_activation_approval(
        root, state, approval_type=approval_type, approved=approved,
        approval_ref=approval_ref, approved_at=approved_at,
        approver_id=approver_id)
    signed = attach_activation_signature(unsigned, private_key)
    return append_activation_approval(root, state, signed, registry)


def activate_workspace(root: str | os.PathLike, registry_path: str | os.PathLike) -> dict:
    """Activate an approved workspace only after complete signed approvals.

    Activation is intentionally not self-authorized by this repository. This
    function only verifies externally signed approval records already present
    in the local activation chain. It does not determine legal, ethical or
    scientific sufficiency.
    """
    root = Path(root)
    state = load_state(root)
    if state.get("mode") != "approved_active":
        raise PermissionError("only approved_active workspaces can be activated")
    registry = load_activation_registry(registry_path)
    report = activation_chain_report(root, state, registry)
    if not report.get("valid"):
        raise PermissionError("activation approval chain invalid: " + "; ".join(report.get("errors") or []))
    latest = report.get("latest_by_type") or {}
    missing_or_negative = [
        kind for kind in ACTIVATION_APPROVAL_TYPES
        if kind not in latest or latest[kind].get("approved") is not True
    ]
    if missing_or_negative:
        raise PermissionError("activation approvals incomplete: " + ", ".join(missing_or_negative))
    registry_sha256 = write_registry_snapshot(root, registry_path)
    activation = state.setdefault("activation", {})
    activation["activated"] = True
    activation["required_approvals"] = {kind: True for kind in ACTIVATION_APPROVAL_TYPES}
    activation["activation_chain_head"] = report.get("head")
    activation["authority_registry_sha256"] = registry_sha256
    activation["activated_at"] = datetime.now(timezone.utc).isoformat()
    activation["activation_boundary"] = (
        "cryptographic verification of supplied approval records only; not evidence that the underlying legal, ethical or scientific approvals are sufficient")
    _write_json(root / STATE_FILE, state)
    return copy.deepcopy(activation)


def activation_ready(root: str | os.PathLike) -> bool:
    """Return whether real participant evidence may currently be appended."""
    state = load_state(root)
    return _activation_allows_real(state, root)


def load_state(root: str | os.PathLike) -> dict:
    state = _load_json(Path(root) / STATE_FILE)
    if state.get("schema") != SCHEMA:
        raise ValueError("workspace schema mismatch")
    return state


def load_events(root: str | os.PathLike,
                secure_store: SecurePayloadStore | None = None) -> list[dict]:
    """Load stored events, optionally decrypting separated payload fixtures.

    Without ``secure_store`` this returns the raw commitment ledger. Passing a
    store returns deep copies with plaintext payloads materialized for local
    validation/export; it never writes plaintext back to the ledger.
    """
    path = Path(root) / EVENTS_FILE
    events = []
    if not path.exists():
        raise FileNotFoundError(str(path))
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"malformed event at line {line_no}") from exc
    state = load_state(root)
    storage = state.get("storage") or {}
    if storage.get("mode") != STORAGE_SEPARATED or secure_store is None:
        return events
    if storage.get("payload_key_fingerprint") != secure_store.fingerprint():
        raise SecurePayloadError("secure payload master-key fingerprint mismatch")
    materialized = []
    for event in events:
        copied = copy.deepcopy(event)
        commitment = copied.get("payload_commitment") or {}
        copied["payload"] = secure_store.load_payload(
            commitment.get("payload_ref"),
            commitment.get("payload_ciphertext_sha256"))
        materialized.append(copied)
    return materialized


def _parse_time(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO string")
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"invalid ISO timestamp {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"timestamp must include an explicit timezone: {value!r}")
    return parsed


def validate_event_payload(event: dict) -> list[str]:
    errors = []
    kind = event.get("kind")
    if kind not in EVENT_TYPES:
        return [f"unknown event kind {kind!r}"]
    if event.get("evidence_class") not in EVIDENCE_CLASSES:
        errors.append("evidence_class must be synthetic_fixture or real_participant")
    if not event.get("study_id"):
        errors.append("study_id is required")
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return errors + ["payload must be an object"]
    for field in REQUIRED_FIELDS[kind]:
        if field not in payload or payload[field] in (None, ""):
            errors.append(f"{kind} missing {field}")
    time_fields = {
        "consent_recorded": ["recorded_at"],
        "venture_enrolled": ["enrolled_at"],
        "decision_registered": ["decision_timestamp"],
        "outcome_recorded": ["outcome_timestamp"],
        "review_recorded": ["reviewed_at"],
        "withdrawal_requested": ["requested_at"],
        "withdrawal_executed": ["executed_at"],
    }.get(kind, [])
    for field in time_fields:
        if field in payload and payload[field] not in (None, ""):
            try:
                _parse_time(payload[field])
            except ValueError as exc:
                errors.append(str(exc))
    if kind == "decision_registered":
        if not isinstance(payload.get("pre_decision_state"), list):
            errors.append("pre_decision_state must be a list")
        if not isinstance(payload.get("action"), dict) or not payload["action"].get("description"):
            errors.append("action.description is required")
        for optional_list in ("alternatives", "constraints", "expected_outcomes", "attachments"):
            if optional_list in payload and payload[optional_list] is not None and not isinstance(payload[optional_list], list):
                errors.append(f"{optional_list} must be a list when present")
    if kind == "outcome_recorded" and not isinstance(payload.get("metrics"), list):
        errors.append("metrics must be a list")
    if kind == "consent_recorded" and payload.get("status") not in CONSENT_STATUSES:
        errors.append("consent status is invalid")
    if kind == "review_recorded" and payload.get("verdict") not in REVIEW_VERDICTS:
        errors.append("review verdict is invalid")
    return errors


def _storage_mode(state: dict) -> str:
    return (state.get("storage") or {}).get("mode") or STORAGE_INLINE


def _reference_commitments(event: dict, secure_store: SecurePayloadStore) -> dict:
    payload = event.get("payload") or {}
    refs = {}
    kind = event.get("kind")
    if kind == "consent_recorded":
        refs["participant_ref"] = secure_store.derive_ref(
            "participant", payload.get("participant_alias", ""))
        refs["consent_ref"] = secure_store.derive_ref(
            "consent", payload.get("consent_id", ""))
    elif kind == "venture_enrolled":
        refs["consent_ref"] = secure_store.derive_ref(
            "consent", payload.get("consent_id", ""))
        refs["venture_ref"] = secure_store.derive_ref(
            "venture", payload.get("venture_id", ""))
    elif kind in {"decision_registered", "expected_outcome_registered", "outcome_recorded"}:
        refs["venture_ref"] = secure_store.derive_ref(
            "venture", payload.get("venture_id", ""))
        refs["decision_ref"] = secure_store.derive_ref(
            "decision", f"{payload.get('venture_id', '')}\x00{payload.get('decision_id', '')}")
    elif kind in {"withdrawal_requested", "withdrawal_executed"}:
        refs["participant_ref"] = secure_store.derive_ref(
            "participant", payload.get("participant_alias", ""))
    elif kind == "review_recorded":
        refs["target_event_id"] = payload.get("target_event_id")
    return {key: value for key, value in refs.items() if value}


def validate_stored_event(event: dict) -> list[str]:
    errors = []
    kind = event.get("kind")
    if kind not in EVENT_TYPES:
        return [f"unknown event kind {kind!r}"]
    if event.get("evidence_class") not in EVIDENCE_CLASSES:
        errors.append("evidence_class must be synthetic_fixture or real_participant")
    if not event.get("study_id"):
        errors.append("study_id is required")
    if "payload" in event:
        errors.append("separated storage event contains plaintext payload")
    commitment = event.get("payload_commitment")
    if not isinstance(commitment, dict):
        errors.append("payload_commitment must be an object")
    else:
        for field in ("payload_ref", "payload_store_schema", "payload_format",
                      "encryption", "content_key_wrapping", "payload_ciphertext_sha256"):
            if not commitment.get(field):
                errors.append(f"payload_commitment missing {field}")
    refs = event.get("reference_commitments")
    if not isinstance(refs, dict):
        errors.append("reference_commitments must be an object")
    else:
        forbidden_keys = {"participant_alias", "venture_id", "decision_id", "consent_id"}
        if forbidden_keys & set(refs):
            errors.append("reference commitments contain direct identifiers")
    return errors


def _hash_body(event: dict) -> dict:
    if "payload" in event:
        return {key: event.get(key) for key in (
            "schema", "study_id", "kind", "evidence_class", "payload",
            "sequence", "previous_hash")}
    return {key: event.get(key) for key in (
        "schema", "study_id", "kind", "evidence_class", "payload_commitment",
        "reference_commitments", "storage_mode", "sequence", "previous_hash")}


def _activation_allows_real(state: dict, root: str | os.PathLike | None = None) -> bool:
    activation = state.get("activation", {})
    approvals = activation.get("required_approvals", {})
    storage = state.get("storage") or {}
    retention = storage.get("retention_policy") or {}
    retention_ready = not REQUIRED_RETENTION_FIELDS - set(retention.keys())
    strict_state = (activation.get("activated") is True and
                    set(approvals) == set(ACTIVATION_APPROVAL_TYPES) and
                    all(value is True for value in approvals.values()))
    if not (strict_state and storage.get("mode") == STORAGE_SEPARATED and retention_ready):
        return False
    if (state.get("security_incident") or {}).get("active"):
        return False
    if root is None:
        return False
    return authenticated_activation_ready(root, state)


def append_event(root: str | os.PathLike, event: dict,
                 secure_store: SecurePayloadStore | None = None) -> dict:
    """Validate and append one event to the local evidence chain."""
    root = Path(root)
    state = load_state(root)
    errors = validate_event_payload(event)
    if errors:
        raise ValueError("; ".join(errors))
    if event.get("study_id") != state.get("study_id"):
        raise ValueError("event study_id does not match workspace")
    if event.get("evidence_class") == "real_participant" and not _activation_allows_real(state, root):
        raise PermissionError("real participant evidence is refused until complete authenticated activation approvals are present")
    if state.get("mode") == "software_validation_only" and event.get("evidence_class") != "synthetic_fixture":
        raise PermissionError("software validation workspaces accept synthetic fixtures only")

    events = load_events(root)
    previous_hash = events[-1]["event_hash"] if events else None
    storage_mode = _storage_mode(state)
    if storage_mode == STORAGE_SEPARATED:
        if secure_store is None:
            raise PermissionError("separated encrypted storage requires a secure payload store")
        storage = state.get("storage") or {}
        if storage.get("payload_key_fingerprint") != secure_store.fingerprint():
            raise SecurePayloadError("secure payload master-key fingerprint mismatch")
        if event.get("kind") == "review_recorded":
            allowed = {"target_event_id", "target_event_hash", "reviewer_id", "verdict",
                       "reviewed_at", "reviewer_authentication"}
            extras = set((event.get("payload") or {}).keys()) - allowed
            if extras:
                raise ValueError("secure review payloads are non-identifying metadata only; unexpected fields: " + ", ".join(sorted(extras)))
        commitment = secure_store.store_payload(event["payload"])
        refs = _reference_commitments(event, secure_store)
        body = {
            "schema": SCHEMA,
            "study_id": event["study_id"],
            "kind": event["kind"],
            "evidence_class": event["evidence_class"],
            "payload_commitment": commitment,
            "reference_commitments": refs,
            "storage_mode": storage_mode,
            "sequence": len(events) + 1,
            "previous_hash": previous_hash,
        }
    else:
        if secure_store is not None:
            raise ValueError("secure payload store supplied for inline-payload workspace")
        body = {
            "schema": SCHEMA,
            "study_id": event["study_id"],
            "kind": event["kind"],
            "evidence_class": event["evidence_class"],
            "payload": event["payload"],
            "sequence": len(events) + 1,
            "previous_hash": previous_hash,
        }
    stored = dict(body)
    stored["event_id"] = sha256_json(body)[:16]
    stored["event_hash"] = sha256_json({**body, "event_id": stored["event_id"]})
    with open(root / EVENTS_FILE, "ab") as fh:
        fh.write(json.dumps(stored, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n")
        fh.flush()
        os.fsync(fh.fileno())
    return stored


def load_deletion_certificates(root: str | os.PathLike) -> list[dict]:
    directory = Path(root) / CERT_DIR
    certificates = []
    if not directory.exists():
        return certificates
    for path in sorted(directory.glob("*.json")):
        try:
            cert = json.loads(path.read_text(encoding="utf-8"))
            cert["_path"] = str(path)
        except (OSError, json.JSONDecodeError):
            cert = {"status": "malformed", "_path": str(path)}
        certificates.append(cert)
    return certificates


def _payload_files_exist(root: str | os.PathLike, payload_ref: str) -> bool:
    root = Path(root)
    return ((root / PAYLOAD_DIR / f"{payload_ref}.json").exists() and
            (root / KEY_DIR / f"{payload_ref}.json").exists())


def _certified_deleted_payload_refs(certificates: list[dict]) -> set[str]:
    refs = set()
    for cert in certificates:
        if cert.get("status") != "complete":
            continue
        for item in cert.get("payload_deletions") or []:
            if item.get("payload_ref"):
                refs.add(item["payload_ref"])
    return refs


def validate_workspace(root: str | os.PathLike,
                       secure_store: SecurePayloadStore | None = None) -> dict:
    """Validate hash integrity, storage commitments and temporal semantics."""
    errors = []
    warnings = []
    state = load_state(root)
    stored_events = load_events(root)
    storage_mode = _storage_mode(state)
    secure = storage_mode == STORAGE_SEPARATED
    certificates = load_deletion_certificates(root)
    certified_deleted = _certified_deleted_payload_refs(certificates)
    malformed_certificates = [cert for cert in certificates if cert.get("status") == "malformed"]
    if malformed_certificates:
        errors.append("malformed deletion certificate present")
    previous = None
    ids = set()
    missing_payload_refs = []
    uncertified_missing_payload_refs = []
    erased_payload_refs = []
    ciphertext_commitment_failures = []
    encrypted_payload_count = 0
    referenced_payload_refs = set()

    for index, event in enumerate(stored_events, 1):
        if secure:
            shape_errors = validate_stored_event(event)
        else:
            shape_errors = validate_event_payload(event)
        for payload_error in shape_errors:
            errors.append(f"event {index}: {payload_error}")
        body = _hash_body(event)
        if event.get("sequence") != index:
            errors.append(f"event {index} sequence mismatch")
        if event.get("previous_hash") != previous:
            errors.append(f"event {index} previous hash mismatch")
        expected_id = sha256_json(body)[:16]
        expected_hash = sha256_json({**body, "event_id": expected_id})
        if event.get("event_id") != expected_id or event.get("event_hash") != expected_hash:
            errors.append(f"event {index} hash mismatch")
        if event.get("event_id") in ids:
            errors.append(f"duplicate event id {event.get('event_id')}")
        ids.add(event.get("event_id"))
        previous = event.get("event_hash")
        if secure:
            commitment = event.get("payload_commitment") or {}
            payload_ref = commitment.get("payload_ref")
            if payload_ref:
                encrypted_payload_count += 1
                referenced_payload_refs.add(payload_ref)
                if not _payload_files_exist(root, payload_ref):
                    missing_payload_refs.append(payload_ref)
                    if payload_ref in certified_deleted:
                        erased_payload_refs.append(payload_ref)
                    else:
                        uncertified_missing_payload_refs.append(payload_ref)
                elif secure_store is not None and not secure_store.verify_commitment(commitment):
                    ciphertext_commitment_failures.append(payload_ref)

    if secure:
        root_path = Path(root)
        payload_refs_on_disk = {
            path.name[:-5] for path in (root_path / PAYLOAD_DIR).glob("pyl_*.json")
        } if (root_path / PAYLOAD_DIR).exists() else set()
        key_refs_on_disk = {
            path.name[:-5] for path in (root_path / KEY_DIR).glob("pyl_*.json")
        } if (root_path / KEY_DIR).exists() else set()
        unreferenced = (payload_refs_on_disk | key_refs_on_disk) - referenced_payload_refs
        if unreferenced:
            errors.append("unreferenced encrypted payload/key files indicate interrupted writes or incomplete deletion")
    if uncertified_missing_payload_refs:
        errors.append("encrypted payload files missing without a complete deletion certificate")
    if ciphertext_commitment_failures:
        errors.append("encrypted payload ciphertext does not match ledger commitment")
    if erased_payload_refs:
        warnings.append("some participant-bearing payloads are erased under deletion certificates; semantic reconstruction is intentionally unavailable")

    semantic_events = stored_events
    semantic_validation_performed = not secure
    if secure:
        storage = state.get("storage") or {}
        if secure_store is None:
            warnings.append("secure payload key unavailable; only structural commitment validation performed")
            semantic_events = []
            semantic_validation_performed = False
        elif storage.get("payload_key_fingerprint") != secure_store.fingerprint():
            errors.append("secure payload master-key fingerprint mismatch")
            semantic_events = []
            semantic_validation_performed = False
        elif missing_payload_refs:
            semantic_events = []
            semantic_validation_performed = False
        else:
            semantic_events = []
            semantic_validation_performed = True
            for index, stored in enumerate(stored_events, 1):
                commitment = stored.get("payload_commitment") or {}
                try:
                    payload = secure_store.load_payload(
                        commitment.get("payload_ref"),
                        commitment.get("payload_ciphertext_sha256"))
                except SecurePayloadError as exc:
                    errors.append(f"event {index}: {exc}")
                    semantic_validation_performed = False
                    continue
                materialized = copy.deepcopy(stored)
                materialized["payload"] = payload
                semantic_events.append(materialized)

    decisions = {}
    outcomes = {}
    ventures = {}
    consents = {}
    consent_aliases = {}
    venture_aliases = {}
    withdrawn_aliases = {}
    if semantic_validation_performed:
        semantic_ids = set()
        for index, event in enumerate(semantic_events, 1):
            for payload_error in validate_event_payload(event):
                errors.append(f"semantic event {index}: {payload_error}")
            payload = event.get("payload", {})
            kind = event.get("kind")
            event_time = None
            for time_field in (
                    "recorded_at", "enrolled_at", "decision_timestamp",
                    "outcome_timestamp", "reviewed_at", "requested_at",
                    "executed_at"):
                if payload.get(time_field):
                    try:
                        event_time = _parse_time(payload[time_field])
                    except ValueError:
                        event_time = None
                    break
            participant_alias = None
            if kind == "consent_recorded":
                participant_alias = payload.get("participant_alias")
            elif kind == "venture_enrolled":
                participant_alias = consent_aliases.get(payload.get("consent_id"))
            elif kind in {"decision_registered", "expected_outcome_registered", "outcome_recorded"}:
                participant_alias = venture_aliases.get(payload.get("venture_id"))
            elif kind in {"withdrawal_requested", "withdrawal_executed"}:
                participant_alias = payload.get("participant_alias")
            withdrawn_at = withdrawn_aliases.get(participant_alias)
            if (participant_alias and withdrawn_at is not None and event_time is not None
                    and event_time > withdrawn_at and kind != "withdrawal_executed"):
                errors.append(f"event {index} collects or uses data after withdrawal for {participant_alias}")

            if kind == "consent_recorded":
                consent_id = payload.get("consent_id")
                if consent_id in consents:
                    errors.append(f"duplicate consent id {consent_id}")
                else:
                    consents[consent_id] = event
                consent_aliases[consent_id] = payload.get("participant_alias")
            elif kind == "venture_enrolled":
                ventures[payload.get("venture_id")] = event
                if payload.get("consent_id") not in consents:
                    errors.append(f"venture {payload.get('venture_id')} enrolled before referenced consent")
                venture_aliases[payload.get("venture_id")] = consent_aliases.get(payload.get("consent_id"))
            elif kind == "decision_registered":
                key = (payload.get("venture_id"), payload.get("decision_id"))
                if key in decisions:
                    errors.append(f"duplicate decision id {key}")
                if payload.get("venture_id") not in ventures:
                    errors.append(f"decision {payload.get('decision_id')} references unenrolled venture")
                decisions[key] = event
            elif kind == "expected_outcome_registered":
                key = (payload.get("venture_id"), payload.get("decision_id"))
                if key not in decisions:
                    errors.append(f"expected outcome references unregistered decision {key}")
                elif key in outcomes:
                    errors.append(f"expected outcome for {key} registered after a realized outcome")
            elif kind == "outcome_recorded":
                key = (payload.get("venture_id"), payload.get("decision_id"))
                decision = decisions.get(key)
                if decision is None:
                    errors.append(f"outcome references unregistered decision {key}")
                else:
                    try:
                        decision_time = _parse_time(decision["payload"]["decision_timestamp"])
                        outcome_time = _parse_time(payload["outcome_timestamp"])
                        if outcome_time <= decision_time:
                            errors.append(f"outcome for {key} is not after decision time")
                    except (KeyError, ValueError):
                        pass
                outcomes.setdefault(key, []).append(event)
            elif kind == "review_recorded":
                if payload.get("target_event_id") not in semantic_ids:
                    errors.append("review target must refer to an earlier event")
            elif kind in {"withdrawal_requested", "withdrawal_executed"}:
                time_field = "requested_at" if kind == "withdrawal_requested" else "executed_at"
                try:
                    withdrawn_at = _parse_time(payload[time_field])
                    previous_withdrawal = withdrawn_aliases.get(payload.get("participant_alias"))
                    if previous_withdrawal is None or withdrawn_at < previous_withdrawal:
                        withdrawn_aliases[payload.get("participant_alias")] = withdrawn_at
                except ValueError:
                    pass
            semantic_ids.add(event.get("event_id"))

    activation = state.get("activation", {})
    if state.get("mode") == "software_validation_only" and activation.get("activated"):
        warnings.append("validation workspace should not be marked active")
    if state.get("mode") == "approved_active" and not secure:
        errors.append("approved_active workspaces may not store participant payloads inline")
    incident = state.get("security_incident") or {}
    if incident.get("active"):
        warnings.append("security incident quarantine is active")
    activation_report = activation_validation_report(root, state)
    errors.extend(activation_report.get("errors") or [])
    errors.extend(activation_report.get("chain_errors") or [])
    return {
        "schema": "prospective-evidence-workspace-validation-v1",
        "study_id": state.get("study_id"),
        "mode": state.get("mode"),
        "events": len(stored_events),
        "decisions_registered": len(decisions),
        "ventures_enrolled": len(ventures),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "activation_allows_real_participants": _activation_allows_real(state, root),
        "activation_control": activation_report,
        "security": {
            "storage_mode": storage_mode,
            "participant_payloads_in_immutable_events": storage_mode == STORAGE_INLINE,
            "semantic_validation_performed": semantic_validation_performed,
            "encrypted_payload_count": encrypted_payload_count,
            "erased_payload_commitments": len(erased_payload_refs),
            "deletion_certificates": len(certificates),
            "security_incident_active": bool(incident.get("active")),
        },
        "counts_toward_frozen_gate": False,
        "reason_not_counting": "workspace validation is software infrastructure; rows require real evidence, protocol activation and independent review",
    }


def quarantine_workspace(root: str | os.PathLike, reason: str,
                         actor: str = "security-control") -> dict:
    if not reason:
        raise ValueError("incident reason is required")
    root = Path(root)
    state = load_state(root)
    state["security_incident"] = {
        "active": True,
        "reason": reason,
        "declared_by": actor,
        "declared_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(root / STATE_FILE, state)
    return state["security_incident"]


def resolve_security_incident(root: str | os.PathLike, recovery_review_ref: str) -> dict:
    if not recovery_review_ref:
        raise ValueError("recovery review reference is required")
    root = Path(root)
    state = load_state(root)
    incident = state.get("security_incident") or {}
    if not incident.get("active"):
        return incident
    incident["active"] = False
    incident["resolved_at"] = datetime.now(timezone.utc).isoformat()
    incident["recovery_review_ref"] = recovery_review_ref
    state["security_incident"] = incident
    _write_json(root / STATE_FILE, state)
    return incident


def execute_withdrawal(root: str | os.PathLike, participant_alias: str,
                       executed_at: str, secure_store: SecurePayloadStore,
                       deletion_scope: str = "all participant-bearing payloads") -> dict:
    """Execute best-effort erasure for one participant in a secure workspace."""
    root = Path(root)
    state = load_state(root)
    if _storage_mode(state) != STORAGE_SEPARATED:
        raise ValueError("withdrawal erasure requires separated encrypted payload storage")
    if (state.get("storage") or {}).get("payload_key_fingerprint") != secure_store.fingerprint():
        raise SecurePayloadError("secure payload master-key fingerprint mismatch")
    participant_ref = secure_store.derive_ref("participant", participant_alias)
    plaintext_events = load_events(root, secure_store=secure_store)
    requests = [event for event in plaintext_events
                if event.get("kind") == "withdrawal_requested"
                and (event.get("payload") or {}).get("participant_alias") == participant_alias]
    if not requests:
        raise PermissionError("withdrawal execution requires a prior withdrawal request")
    executed_event = append_event(root, {
        "study_id": state.get("study_id"),
        "kind": "withdrawal_executed",
        "evidence_class": plaintext_events[-1].get("evidence_class", "synthetic_fixture") if plaintext_events else "synthetic_fixture",
        "payload": {
            "participant_alias": participant_alias,
            "executed_at": executed_at,
            "deletion_scope": deletion_scope,
        },
    }, secure_store=secure_store)

    stored_events = load_events(root)
    consent_refs = set()
    venture_refs = set()
    for event in stored_events:
        refs = event.get("reference_commitments") or {}
        if refs.get("participant_ref") == participant_ref and refs.get("consent_ref"):
            consent_refs.add(refs["consent_ref"])
    for event in stored_events:
        refs = event.get("reference_commitments") or {}
        if refs.get("consent_ref") in consent_refs and refs.get("venture_ref"):
            venture_refs.add(refs["venture_ref"])
    affected = []
    for event in stored_events:
        refs = event.get("reference_commitments") or {}
        if (refs.get("participant_ref") == participant_ref or
                refs.get("consent_ref") in consent_refs or
                refs.get("venture_ref") in venture_refs):
            commitment = event.get("payload_commitment") or {}
            if commitment.get("payload_ref"):
                affected.append((event.get("event_id"), commitment["payload_ref"]))
    deletions = []
    failures = []
    for event_id, payload_ref in sorted(set(affected)):
        try:
            result = secure_store.delete_payload(payload_ref)
            result["event_id"] = event_id
            deletions.append(result)
            if not secure_store.payload_exists(payload_ref):
                continue
            failures.append(payload_ref)
        except Exception:
            failures.append(payload_ref)
    status = "complete" if not failures else "failed"
    certificate = {
        "schema": "prospective-payload-deletion-certificate-v1",
        "participant_ref": participant_ref,
        "withdrawal_executed_event_id": executed_event.get("event_id"),
        "withdrawal_executed_event_hash": executed_event.get("event_hash"),
        "executed_at": executed_at,
        "deletion_scope": deletion_scope,
        "status": status,
        "payload_deletions": deletions,
        "failed_payload_refs": failures,
        "cryptographic_erasure_model": "random per-payload content keys are wrapped by an external master key and stored separately from ciphertext; key-file removal is intended cryptographic erasure",
        "physical_deletion_guaranteed": False,
        "propagation_limits": ["exports", "backups", "derived datasets", "model artifacts", "offline copies"],
        "requires_independent_verification_before_real_use": True,
    }
    secure_store.ensure_directories()
    cert_path = secure_store.cert_dir / f"{executed_event.get('event_id')}.json"
    atomic_write_json(cert_path, certificate)
    if failures:
        quarantine_workspace(root, "withdrawal deletion incomplete", actor="withdrawal-executor")
        raise SecurePayloadError("withdrawal deletion incomplete; workspace quarantined")
    return certificate


def security_boundary_status(root: str | os.PathLike) -> dict:
    state = load_state(root)
    validation = validate_workspace(root)
    certificates = load_deletion_certificates(root)
    storage = state.get("storage") or {}
    return {
        "schema": "prospective-security-boundary-status-v1",
        "study_id": state.get("study_id"),
        "storage_mode": storage.get("mode") or STORAGE_INLINE,
        "workspace_valid": validation.get("valid"),
        "participant_payloads_in_immutable_events": storage.get("mode") != STORAGE_SEPARATED,
        "payload_encryption": "AES-256-GCM random content keys wrapped by external master key" if storage.get("mode") == STORAGE_SEPARATED else "none for inline fixtures",
        "master_key_stored_in_workspace": False,
        "deletion_certificates": len(certificates),
        "security_incident_active": bool((state.get("security_incident") or {}).get("active")),
        "activation_allows_real_participants": validation.get("activation_allows_real_participants"),
        "not_production_approval": True,
    }

def synthetic_decision_event(study_id: str, venture_id: str, decision_id: str) -> dict:
    """Return a clearly synthetic software-validation fixture event."""
    return {
        "study_id": study_id,
        "kind": "decision_registered",
        "evidence_class": "synthetic_fixture",
        "payload": {
            "venture_id": venture_id,
            "decision_id": decision_id,
            "decision_timestamp": "2020-01-01T00:00:00+00:00",
            "actor": "synthetic-operator",
            "pre_decision_state": [
                {"name": "cash", "value": 1000, "unit": "usd",
                 "observed_at": "2019-12-31", "known_at": "2019-12-31",
                 "basis": "observed", "source_ref": "synthetic"}
            ],
            "action": {"description": "synthetic action", "type": "test"},
            "alternatives": [{"description": "synthetic defer"}],
            "constraints": [],
            "rationale": "software validation only",
            "expected_outcomes": [],
            "attachments": [],
        },
    }
