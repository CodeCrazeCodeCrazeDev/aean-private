"""Cryptographically authenticated prospective-workspace activation approvals.

Activation is a controlled state transition, not a boolean an operator or test
should flip by editing ``protocol_state.json``. Approval records are signed with
Ed25519 keys registered in an external authority registry, bound to the exact
workspace/storage/retention configuration, and appended to a local hash chain.

This is still a software-validation control, not a production authorization
system: a caller who can rewrite both the workspace and its trust anchors can
subvert any purely local file-backed design. Real use requires external key
custody, independent review and operational access control.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ACTIVATION_REGISTRY_SCHEMA = "prospective-activation-authority-registry-v1"
ACTIVATION_RECORD_SCHEMA = "prospective-activation-approval-v1"
ACTIVATION_CHAIN_FILE = "activation_approvals.jsonl"
REGISTRY_SNAPSHOT_FILE = "activation_authority_registry.json"
ACTIVATION_APPROVAL_TYPES = (
    "operator_protocol_approval",
    "ethics_privacy_review",
    "independent_schema_review",
    "independent_qualification_review",
)


class ActivationError(RuntimeError):
    """Raised when activation authority or chain validation fails."""


def canonical_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha256_json(value) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def sha256_file(path: str | os.PathLike) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _load_json(path: str | os.PathLike) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _public_key_fingerprint(key) -> str:
    raw = key.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()


def load_activation_registry(path: str | os.PathLike) -> dict[str, dict]:
    """Load active activation approvers and public keys.

    ``active`` and approval-role metadata are strict typed fields. Truthy
    strings or other non-Boolean values are not accepted as approval authority.
    """
    raw = _load_json(path)
    if raw.get("schema") != ACTIVATION_REGISTRY_SCHEMA:
        raise ActivationError("activation authority registry schema mismatch")
    approvers = raw.get("approvers")
    if not isinstance(approvers, list):
        raise ActivationError("activation authority registry approvers must be a list")
    out: dict[str, dict] = {}
    for item in approvers:
        if not isinstance(item, dict) or not item.get("approver_id"):
            raise ActivationError("activation approver entry missing approver_id")
        approver_id = item["approver_id"]
        if approver_id in out:
            raise ActivationError(f"duplicate activation approver id {approver_id}")
        if not isinstance(item.get("active"), bool):
            raise ActivationError(f"activation approver {approver_id} active flag is not strictly Boolean")
        approval_types = item.get("approval_types")
        if (not isinstance(approval_types, list) or not approval_types or
                any(kind not in ACTIVATION_APPROVAL_TYPES for kind in approval_types)):
            raise ActivationError(f"activation approver {approver_id} has invalid approval_types")
        pem = item.get("public_key_pem")
        if not pem:
            raise ActivationError(f"activation approver {approver_id} missing public key")
        try:
            key = serialization.load_pem_public_key(pem.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ActivationError(f"activation approver {approver_id} public key invalid") from exc
        entry = dict(item)
        entry["_key"] = key
        entry["_fingerprint"] = _public_key_fingerprint(key)
        out[approver_id] = entry
    return out


def _signature_payload(record: dict) -> dict:
    clone = copy.deepcopy(record)
    clone.pop("activation_authentication", None)
    return clone


def attach_activation_signature(record: dict, private_key: Ed25519PrivateKey) -> dict:
    """Return an approval record with a detached Ed25519 signature."""
    out = copy.deepcopy(record)
    out.pop("activation_authentication", None)
    signature = private_key.sign(canonical_bytes(out)).hex()
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    out["activation_authentication"] = {
        "method": "ed25519",
        "approver_id": out.get("approver_id"),
        "public_key_sha256": hashlib.sha256(public_key).hexdigest(),
        "signature": signature,
    }
    return out


def verify_activation_signature(record: dict, registry_entry: dict) -> bool:
    auth = record.get("activation_authentication")
    if not isinstance(auth, dict) or auth.get("method") != "ed25519":
        return False
    approver_id = record.get("approver_id")
    if not approver_id or auth.get("approver_id") != approver_id:
        return False
    if auth.get("public_key_sha256") != registry_entry.get("_fingerprint"):
        return False
    signature_hex = auth.get("signature")
    if not isinstance(signature_hex, str):
        return False
    try:
        signature = bytes.fromhex(signature_hex)
    except ValueError:
        return False
    try:
        registry_entry["_key"].verify(
            signature, canonical_bytes(_signature_payload(record)))
    except InvalidSignature:
        return False
    return True


def activation_binding(state: dict) -> dict:
    """Bind approvals to the exact workspace security configuration."""
    storage = state.get("storage") or {}
    return {
        "study_id": state.get("study_id"),
        "workspace_id": state.get("workspace_id"),
        "mode": state.get("mode"),
        "storage_mode": storage.get("mode"),
        "payload_key_fingerprint": storage.get("payload_key_fingerprint"),
        "retention_policy_sha256": sha256_json(storage.get("retention_policy") or {}),
    }


def load_activation_chain(root: str | os.PathLike) -> list[dict]:
    path = Path(root) / ACTIVATION_CHAIN_FILE
    if not path.exists():
        return []
    records = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ActivationError(f"malformed activation approval at line {line_no}") from exc
        if not isinstance(record, dict):
            raise ActivationError(f"activation approval at line {line_no} is not an object")
        records.append(record)
    return records


def chain_head(records: list[dict]) -> str | None:
    if not records:
        return None
    return sha256_json(records[-1])


def _parse_activation_time(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("activation approval timestamp must be a non-empty ISO string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid activation approval timestamp {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("activation approval timestamp must include an explicit timezone")
    return parsed


def prepare_activation_approval(root: str | os.PathLike, state: dict, *,
                                approval_type: str, approved: bool,
                                approval_ref: str, approved_at: str,
                                approver_id: str) -> dict:
    """Prepare an unsigned approval bound to the current chain position."""
    if approval_type not in ACTIVATION_APPROVAL_TYPES:
        raise ValueError("unknown activation approval type")
    if not isinstance(approved, bool):
        raise ValueError("activation approval decision must be strictly Boolean")
    for name, value in (("approval_ref", approval_ref),
                        ("approved_at", approved_at),
                        ("approver_id", approver_id)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} is required")
    _parse_activation_time(approved_at)
    records = load_activation_chain(root)
    return {
        "schema": ACTIVATION_RECORD_SCHEMA,
        "study_id": state.get("study_id"),
        "workspace_id": state.get("workspace_id"),
        "approval_type": approval_type,
        "approved": approved,
        "approval_ref": approval_ref,
        "approved_at": approved_at,
        "approver_id": approver_id,
        "workspace_binding": activation_binding(state),
        "activation_sequence": len(records) + 1,
        "previous_approval_hash": chain_head(records),
    }


def _record_errors(record: dict, state: dict, registry: dict[str, dict],
                   expected_sequence: int, expected_previous: str | None) -> list[str]:
    errors = []
    if record.get("schema") != ACTIVATION_RECORD_SCHEMA:
        errors.append("activation approval schema mismatch")
    if record.get("approval_type") not in ACTIVATION_APPROVAL_TYPES:
        errors.append("unknown activation approval type")
    if not isinstance(record.get("approved"), bool):
        errors.append("activation approval decision is not strictly Boolean")
    try:
        _parse_activation_time(record.get("approved_at"))
    except ValueError as exc:
        errors.append(str(exc))
    if record.get("study_id") != state.get("study_id"):
        errors.append("activation approval study_id mismatch")
    if record.get("workspace_id") != state.get("workspace_id"):
        errors.append("activation approval workspace_id mismatch")
    if record.get("workspace_binding") != activation_binding(state):
        errors.append("activation approval is not bound to the current workspace security configuration")
    if record.get("activation_sequence") != expected_sequence:
        errors.append("activation approval sequence mismatch")
    if record.get("previous_approval_hash") != expected_previous:
        errors.append("activation approval previous-hash mismatch")
    approver_id = record.get("approver_id")
    entry = registry.get(approver_id)
    if entry is None:
        errors.append("activation approver is not registered")
    else:
        if entry.get("active") is not True:
            errors.append("activation approver is inactive")
        if record.get("approval_type") not in (entry.get("approval_types") or []):
            errors.append("activation approver lacks the approval type")
        if not verify_activation_signature(record, entry):
            errors.append("activation approval signature invalid")
    return errors


def append_activation_approval(root: str | os.PathLike, state: dict,
                               record: dict, registry: dict[str, dict]) -> dict:
    """Validate and append one signed approval/revocation record."""
    root = Path(root)
    records = load_activation_chain(root)
    errors = _record_errors(
        record, state, registry, len(records) + 1, chain_head(records))
    if errors:
        raise PermissionError("activation approval rejected: " + "; ".join(errors))
    with open(root / ACTIVATION_CHAIN_FILE, "ab") as fh:
        fh.write(json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n")
        fh.flush()
        os.fsync(fh.fileno())
    out = copy.deepcopy(record)
    out["activation_approval_hash"] = sha256_json(record)
    return out


def activation_chain_report(root: str | os.PathLike, state: dict,
                            registry: dict[str, dict]) -> dict:
    """Validate the activation chain and derive latest strict-Boolean state."""
    try:
        records = load_activation_chain(root)
    except ActivationError as exc:
        return {
            "valid": False,
            "errors": [str(exc)],
            "record_count": 0,
            "head": None,
            "latest_by_type": {},
        }
    errors = []
    latest: dict[str, dict] = {}
    previous = None
    for index, record in enumerate(records, 1):
        record_errors = _record_errors(record, state, registry, index, previous)
        errors.extend(f"activation record {index}: {error}" for error in record_errors)
        if not record_errors:
            latest[record["approval_type"]] = record
        previous = sha256_json(record)
    return {
        "valid": not errors,
        "errors": errors,
        "record_count": len(records),
        "head": chain_head(records),
        "latest_by_type": latest,
    }


def write_registry_snapshot(root: str | os.PathLike, registry_path: str | os.PathLike) -> str:
    data = Path(registry_path).read_bytes()
    _atomic_write_bytes(Path(root) / REGISTRY_SNAPSHOT_FILE, data)
    return hashlib.sha256(data).hexdigest()


def authenticated_activation_ready(root: str | os.PathLike, state: dict) -> bool:
    """Return True only when strict state and signed chain agree completely."""
    activation = state.get("activation") or {}
    approvals = activation.get("required_approvals") or {}
    if activation.get("activated") is not True:
        return False
    if set(approvals) != set(ACTIVATION_APPROVAL_TYPES):
        return False
    if any(value is not True for value in approvals.values()):
        return False
    try:
        records = load_activation_chain(root)
    except ActivationError:
        return False
    if activation.get("activation_chain_head") != chain_head(records):
        return False
    snapshot = Path(root) / REGISTRY_SNAPSHOT_FILE
    if not snapshot.exists():
        return False
    try:
        if activation.get("authority_registry_sha256") != sha256_file(snapshot):
            return False
        registry = load_activation_registry(snapshot)
    except (ActivationError, OSError, json.JSONDecodeError):
        return False
    report = activation_chain_report(root, state, registry)
    if not report.get("valid"):
        return False
    latest = report.get("latest_by_type") or {}
    return all((kind in latest and latest[kind].get("approved") is True)
               for kind in ACTIVATION_APPROVAL_TYPES)


def activation_validation_report(root: str | os.PathLike, state: dict) -> dict:
    """Non-raising activation status for workspace validation."""
    activation = state.get("activation") or {}
    approvals = activation.get("required_approvals") or {}
    errors = []
    if not isinstance(activation.get("activated"), bool):
        errors.append("activation activated flag is not strictly Boolean")
    for kind in ACTIVATION_APPROVAL_TYPES:
        if kind not in approvals:
            errors.append(f"required activation approval {kind} is not explicitly present")
        elif not isinstance(approvals.get(kind), bool):
            errors.append(f"required activation approval {kind} is not strictly Boolean")
    snapshot = Path(root) / REGISTRY_SNAPSHOT_FILE
    chain_exists = (Path(root) / ACTIVATION_CHAIN_FILE).exists()
    report = {"valid": True, "errors": [], "record_count": 0, "head": None, "latest_by_type": {}}
    if snapshot.exists() and chain_exists:
        try:
            registry = load_activation_registry(snapshot)
            report = activation_chain_report(root, state, registry)
        except (ActivationError, OSError, json.JSONDecodeError) as exc:
            report = {"valid": False, "errors": [str(exc)], "record_count": 0,
                      "head": None, "latest_by_type": {}}
    ready = authenticated_activation_ready(root, state)
    if activation.get("activated") is True and not ready:
        errors.append("workspace marked activated without a complete authenticated approval chain")
    if activation.get("activation_chain_head") and activation.get("activation_chain_head") != report.get("head"):
        errors.append("activation chain head does not match state commitment")
    if activation.get("authority_registry_sha256") and snapshot.exists():
        if activation.get("authority_registry_sha256") != sha256_file(snapshot):
            errors.append("activation authority registry snapshot hash mismatch")
    return {
        "ready": ready,
        "errors": errors,
        "chain_valid": report.get("valid"),
        "chain_errors": report.get("errors"),
        "record_count": report.get("record_count"),
        "head": report.get("head"),
        "latest_decisions": {
            kind: record.get("approved")
            for kind, record in (report.get("latest_by_type") or {}).items()
        },
    }
