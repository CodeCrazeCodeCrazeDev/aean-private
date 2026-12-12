"""Fail-closed export from prospective evidence events to canonical rows.

The exporter is deliberately conservative. Synthetic validation workspaces may
be exported only when explicitly requested, and those rows remain marked
synthetic and ineligible. Real-participant workspaces require complete protocol
activation, an export authorization manifest and an independent reviewer
registry. Hash chaining is used only as an integrity commitment; it is not
treated as confidentiality, authenticity or regulatory compliance by itself.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature

from ops.decision_corpus import sha256_text, validate_rows, write_jsonl_atomic
from ops.prospective_activation import (
    ACTIVATION_CHAIN_FILE,
    REGISTRY_SNAPSHOT_FILE,
    activation_binding,
    chain_head,
    load_activation_chain,
)
from ops.prospective_evidence_system import (
    EVENTS_FILE,
    REQUIRED_RETENTION_FIELDS,
    STATE_FILE,
    STORAGE_SEPARATED,
    activation_ready,
    canonical_bytes,
    load_events,
    load_state,
    validate_workspace,
    _parse_time,
)
from ops.prospective_secure_store import (
    CERT_DIR,
    KEY_DIR,
    PAYLOAD_DIR,
    SecurePayloadError,
    SecurePayloadStore,
)
from ops.research_resources import atomic_write_json

EXPORT_SCHEMA = "prospective-canonical-export-v1"
MANIFEST_SCHEMA = "prospective-canonical-export-manifest-v1"
AUDIT_SCHEMA = "prospective-canonical-export-audit-v1"
REVIEWER_REGISTRY_SCHEMA = "prospective-reviewer-registry-v1"
AUTHORIZATION_SCHEMA = "prospective-export-authorization-v1"
DEFAULT_SOURCE_ID = "aean-prospective-operator-ledger"
SYNTHETIC_SOURCE_VERSION = "software-validation-fixture-v1"
REVIEW_ROLE = "independent_qualification_review"
EXPORT_AUTHORITY_ROLE = "export_authorization"


class ExportError(RuntimeError):
    """Raised when an export cannot be produced without compromising evidence."""


def _load_json(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _derived_id(source_id: str, kind: str, *parts) -> str:
    material = "|".join([source_id, kind] + [str(part) for part in parts])
    return sha256_text(material)[:24]


def _signature_payload(payload: dict) -> dict:
    clone = copy.deepcopy(payload)
    clone.pop("reviewer_authentication", None)
    return clone


def attach_review_signature(payload: dict, private_key: Ed25519PrivateKey) -> dict:
    """Return a copy of a review payload with an Ed25519 detached signature.

    This helper exists for controlled fixtures and operator-side tooling. The
    exporter verifies signatures; it never possesses or needs private keys.
    """
    signed_payload = _signature_payload(payload)
    signature = private_key.sign(canonical_bytes(signed_payload)).hex()
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    out = copy.deepcopy(payload)
    out.pop("reviewer_authentication", None)
    out["reviewer_authentication"] = {
        "method": "ed25519",
        "public_key_sha256": hashlib.sha256(public_key).hexdigest(),
        "signature": signature,
    }
    return out


def _public_key_fingerprint(key) -> str:
    raw = key.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()


def load_reviewer_registry(path: str | Path) -> dict[str, dict]:
    """Load active independent reviewers and their public keys.

    The registry stores public keys only. A reviewer event is accepted only
    when the reviewer id is active, has the qualification-review role and the
    payload signature verifies against the registered key.
    """
    if path is None:
        return {}
    raw = _load_json(path)
    if raw.get("schema") != REVIEWER_REGISTRY_SCHEMA:
        raise ExportError("reviewer registry schema mismatch")
    reviewers = raw.get("reviewers")
    if not isinstance(reviewers, list):
        raise ExportError("reviewer registry reviewers must be a list")
    out: dict[str, dict] = {}
    for item in reviewers:
        if not isinstance(item, dict) or not item.get("reviewer_id"):
            raise ExportError("reviewer entry missing reviewer_id")
        reviewer_id = item["reviewer_id"]
        if reviewer_id in out:
            raise ExportError(f"duplicate reviewer id {reviewer_id}")
        pem = item.get("public_key_pem")
        if not pem:
            raise ExportError(f"reviewer {reviewer_id} missing public key")
        try:
            key = serialization.load_pem_public_key(pem.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ExportError(f"reviewer {reviewer_id} public key invalid") from exc
        entry = dict(item)
        entry["_key"] = key
        entry["_fingerprint"] = _public_key_fingerprint(key)
        out[reviewer_id] = entry
    return out


def verify_review_signature(payload: dict, registry_entry: dict) -> bool:
    auth = payload.get("reviewer_authentication")
    if not isinstance(auth, dict) or auth.get("method") != "ed25519":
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
            signature, canonical_bytes(_signature_payload(payload)))
    except InvalidSignature:
        return False
    return True


def _authorization_signature_payload(payload: dict) -> dict:
    clone = copy.deepcopy(payload)
    clone.pop("authorization_authentication", None)
    return clone


def attach_authorization_signature(payload: dict, private_key: Ed25519PrivateKey,
                                   signer_id: str) -> dict:
    """Return an export authorization with a detached Ed25519 signature.

    The exporter verifies this signature against an active registry entry with
    the export-authorization role. As with review signatures, private keys stay
    outside the exporter.
    """
    out = copy.deepcopy(payload)
    out.pop("authorization_authentication", None)
    out["authorization_signer_id"] = signer_id
    signed_payload = _authorization_signature_payload(out)
    signature = private_key.sign(canonical_bytes(signed_payload)).hex()
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    out["authorization_authentication"] = {
        "method": "ed25519",
        "signer_id": signer_id,
        "public_key_sha256": hashlib.sha256(public_key).hexdigest(),
        "signature": signature,
    }
    return out


def verify_authorization_signature(payload: dict, registry: dict[str, dict]) -> bool:
    auth = payload.get("authorization_authentication")
    if not isinstance(auth, dict) or auth.get("method") != "ed25519":
        return False
    signer_id = payload.get("authorization_signer_id")
    if not signer_id or auth.get("signer_id") != signer_id:
        return False
    entry = registry.get(signer_id)
    if entry is None or entry.get("active") is not True:
        return False
    if EXPORT_AUTHORITY_ROLE not in (entry.get("roles") or []):
        return False
    if auth.get("public_key_sha256") != entry.get("_fingerprint"):
        return False
    signature_hex = auth.get("signature")
    if not isinstance(signature_hex, str):
        return False
    try:
        signature = bytes.fromhex(signature_hex)
    except ValueError:
        return False
    try:
        entry["_key"].verify(
            signature, canonical_bytes(_authorization_signature_payload(payload)))
    except InvalidSignature:
        return False
    return True


def bind_authorization_to_workspace(payload: dict, state: dict,
                                    workspace: str | Path) -> dict:
    """Bind an export authorization to the authenticated activation state.

    The binding intentionally does not include the append-only evidence-event
    head: adding evidence must not invalidate export permission. It does bind
    the workspace, storage/retention configuration, activation chain position
    and activation-authority snapshot, so a reused or stale approval cannot be
    transplanted to a differently controlled workspace.
    """
    workspace = Path(workspace)
    out = copy.deepcopy(payload)
    out["study_id"] = state.get("study_id")
    out["workspace_id"] = state.get("workspace_id")
    out["workspace_binding"] = activation_binding(state)
    out["activation_chain_head"] = chain_head(load_activation_chain(workspace))
    snapshot = workspace / REGISTRY_SNAPSHOT_FILE
    out["activation_authority_registry_sha256"] = (
        hashlib.sha256(snapshot.read_bytes()).hexdigest() if snapshot.exists() else None)
    return out


def load_authorization(path: str | Path, state: dict, workspace: str | Path,
                       registry: dict[str, dict]) -> dict:
    raw = _load_json(path)
    if raw.get("schema") != AUTHORIZATION_SCHEMA:
        raise PermissionError("export authorization schema mismatch")
    if raw.get("study_id") != state.get("study_id"):
        raise PermissionError("export authorization study_id mismatch")
    if raw.get("workspace_id") != state.get("workspace_id"):
        raise PermissionError("export authorization workspace mismatch")
    if raw.get("workspace_binding") != activation_binding(state):
        raise PermissionError("export authorization is not bound to the current workspace security configuration")
    if raw.get("activation_chain_head") != chain_head(load_activation_chain(workspace)):
        raise PermissionError("export authorization activation chain binding is stale")
    snapshot = Path(workspace) / REGISTRY_SNAPSHOT_FILE
    snapshot_sha256 = (hashlib.sha256(snapshot.read_bytes()).hexdigest()
                       if snapshot.exists() else None)
    if raw.get("activation_authority_registry_sha256") != snapshot_sha256:
        raise PermissionError("export authorization activation authority binding mismatch")
    approvals = raw.get("approvals") or {}
    required = [
        "operator_protocol_approval",
        "ethics_privacy_review",
        "independent_schema_review",
        "independent_qualification_review",
    ]
    if not all(approvals.get(key) is True for key in required):
        raise PermissionError("export authorization approvals incomplete")
    license_info = raw.get("license") or {}
    if not license_info.get("license_id") or not license_info.get("restrictions"):
        raise PermissionError("export authorization lacks license id/restrictions")
    if raw.get("privacy_status") not in {"deidentified", "public_nonpersonal", "aggregate"}:
        raise PermissionError("export authorization lacks valid privacy status")
    if not raw.get("source_id") or not raw.get("source_version"):
        raise PermissionError("export authorization lacks source identity/version")
    if not verify_authorization_signature(raw, registry):
        raise PermissionError("export authorization signature invalid or signer unauthorized")
    return raw


def _event_time(payload: dict) -> str | None:
    for key in ("recorded_at", "enrolled_at", "decision_timestamp",
                "outcome_timestamp", "reviewed_at", "requested_at",
                "executed_at"):
        if payload.get(key):
            return payload[key]
    return None


def _workspace_head(events: list[dict]) -> tuple[int, str | None]:
    if not events:
        return 0, None
    return len(events), events[-1].get("event_hash")


def _index_events(events: list[dict]) -> dict:
    idx = {
        "consents": {}, "enrollments": {}, "decisions": {}, "outcomes": {},
        "expected_outcomes": {}, "reviews_by_target": {}, "withdrawals": {},
        "duplicate_enrollments": [], "events_by_id": {},
    }
    for event in events:
        kind = event.get("kind")
        payload = event.get("payload") or {}
        idx["events_by_id"][event.get("event_id")] = event
        if kind == "consent_recorded":
            idx["consents"][payload.get("consent_id")] = event
        elif kind == "venture_enrolled":
            venture = payload.get("venture_id")
            if venture in idx["enrollments"]:
                idx["duplicate_enrollments"].append(venture)
            idx["enrollments"][venture] = event
        elif kind == "decision_registered":
            key = (payload.get("venture_id"), payload.get("decision_id"))
            idx["decisions"][key] = event
        elif kind == "expected_outcome_registered":
            key = (payload.get("venture_id"), payload.get("decision_id"))
            idx["expected_outcomes"].setdefault(key, []).append(event)
        elif kind == "outcome_recorded":
            key = (payload.get("venture_id"), payload.get("decision_id"))
            idx["outcomes"].setdefault(key, []).append(event)
        elif kind == "review_recorded":
            idx["reviews_by_target"].setdefault(payload.get("target_event_id"), []).append(event)
        elif kind in {"withdrawal_requested", "withdrawal_executed"}:
            alias = payload.get("participant_alias")
            when = payload.get("requested_at") or payload.get("executed_at")
            previous = idx["withdrawals"].get(alias)
            if previous is None or (when or "") < (previous or ""):
                idx["withdrawals"][alias] = when
    return idx


def _participant_for_venture(venture: str, enrollment: dict, idx: dict) -> str | None:
    consent_id = (enrollment.get("payload") or {}).get("consent_id")
    consent = idx["consents"].get(consent_id)
    if consent is None:
        return None
    return (consent.get("payload") or {}).get("participant_alias")


def _valid_independent_review(target_event: dict, idx: dict,
                              reviewers: dict[str, dict]) -> tuple[bool, list[str]]:
    problems = []
    target_event_id = target_event.get("event_id")
    target_event_hash = target_event.get("event_hash")
    latest_valid_by_reviewer = {}
    for review in idx["reviews_by_target"].get(target_event_id, []):
        payload = review.get("payload") or {}
        reviewer_id = payload.get("reviewer_id")
        if payload.get("target_event_hash") != target_event_hash:
            problems.append(f"review for {target_event_id} does not bind the full target event hash")
            continue
        target_time_text = _event_time(target_event.get("payload") or {})
        reviewed_at_text = payload.get("reviewed_at")
        try:
            if target_time_text and reviewed_at_text:
                if _parse_time(reviewed_at_text) < _parse_time(target_time_text):
                    problems.append(f"review for {target_event_id} predates the target event timestamp")
                    continue
        except ValueError:
            problems.append(f"review for {target_event_id} has temporally invalid timestamps")
            continue
        entry = reviewers.get(reviewer_id)
        if entry is None:
            problems.append(f"unregistered reviewer {reviewer_id}")
            continue
        if entry.get("active") is not True:
            problems.append(f"inactive reviewer {reviewer_id}")
            continue
        if REVIEW_ROLE not in (entry.get("roles") or []):
            problems.append(f"reviewer {reviewer_id} lacks {REVIEW_ROLE}")
            continue
        if not verify_review_signature(payload, entry):
            problems.append(f"invalid reviewer signature for {reviewer_id}")
            continue
        latest_valid_by_reviewer[reviewer_id] = payload
    accepted = bool(latest_valid_by_reviewer) and all(
        payload.get("verdict") == "accepted"
        for payload in latest_valid_by_reviewer.values())
    return accepted, problems


def _missing_data(decision_payload: dict, outcome_payload: dict) -> list[str]:
    missing = []
    if not decision_payload.get("alternatives"):
        missing.append("available alternatives not documented")
    if not decision_payload.get("constraints"):
        missing.append("decision constraints not documented")
    if not decision_payload.get("rationale"):
        missing.append("decision rationale not documented")
    if not outcome_payload.get("description"):
        missing.append("outcome description not documented")
    return missing


def _source_refs(*payloads: dict) -> list[str]:
    refs = []

    def walk(value):
        if isinstance(value, dict):
            for key, sub in value.items():
                if key in {"source_ref", "document_ref", "storage_ref"} and sub:
                    refs.append(str(sub))
                else:
                    walk(sub)
        elif isinstance(value, list):
            for sub in value:
                walk(sub)

    for payload in payloads:
        walk(payload)
    return sorted(set(refs))


EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_CANDIDATE_PATTERN = re.compile(r"(?<![A-Za-z0-9])(?:\+?\d[\d\s().-]{8,}\d)(?![A-Za-z0-9])")
IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _walk_strings(value, path="$"):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, sub in value.items():
            yield from _walk_strings(sub, f"{path}.{key}")
    elif isinstance(value, list):
        for index, sub in enumerate(value):
            yield from _walk_strings(sub, f"{path}[{index}]")


def _finding(kind, row_id, path, matched):
    return {
        "type": kind,
        "record_id": row_id,
        "json_path": path,
        "matched_value_sha256": hashlib.sha256(matched.encode("utf-8")).hexdigest(),
    }


def scan_direct_identifiers(rows: list[dict], protected_local_values: set[str]) -> list[dict]:
    """Conservative export scan; findings are hashed, never copied raw."""
    findings = []
    protected = {str(value) for value in protected_local_values if value}
    for row in rows:
        row_id = row.get("record_id")
        for path, text in _walk_strings(row):
            for match in EMAIL_PATTERN.finditer(text):
                findings.append(_finding("email_like_identifier", row_id, path, match.group(0)))
            for match in IP_PATTERN.finditer(text):
                findings.append(_finding("ip_like_identifier", row_id, path, match.group(0)))
            for match in PHONE_CANDIDATE_PATTERN.finditer(text):
                digits = re.sub(r"\D", "", match.group(0))
                if 10 <= len(digits) <= 15:
                    findings.append(_finding("phone_like_identifier", row_id, path, match.group(0)))
            for local in protected:
                if len(local) < 2:
                    continue
                token = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(local) + r"(?![A-Za-z0-9_-])")
                for match in token.finditer(text):
                    findings.append(_finding("raw_workspace_identifier", row_id, path, match.group(0)))
    dedup = {}
    for item in findings:
        key = (item["type"], item["record_id"], item["json_path"], item["matched_value_sha256"])
        dedup[key] = item
    return sorted(dedup.values(), key=lambda item: (
        item["record_id"] or "", item["json_path"], item["type"]))


def small_cell_risk_scan(rows: list[dict]) -> dict:
    venture_counts = {}
    for row in rows:
        venture_counts[row.get("venture_id")] = venture_counts.get(row.get("venture_id"), 0) + 1
    sparse = {sha256_text(str(venture)): count
              for venture, count in venture_counts.items() if count < 5}
    return {
        "schema": "prospective-export-small-cell-scan-v1",
        "unique_ventures": len(venture_counts),
        "ventures_with_fewer_than_5_rows_hashed": sparse,
        "manual_small_cell_review_required_before_publication": bool(sparse) or len(venture_counts) < 20,
        "automated_scan_limitations": "heuristic only; it does not measure re-identification risk from combinations of quasi-identifiers or external auxiliary data",
    }


def _export_decision_identity(source_id: str, key: tuple, decision_event: dict,
                              secure_storage: bool) -> tuple[str, str]:
    """Return non-reversing export identifiers for one decision.

    Separated-storage real-evidence events already carry keyed HMAC reference
    commitments. Reusing them avoids publishing unsalted hashes of low-entropy
    local venture/decision identifiers. Inline software-validation fixtures do
    not contain participant data and retain the deterministic test namespace.
    """
    venture_local, decision_local = key
    if secure_storage:
        refs = decision_event.get("reference_commitments") or {}
        venture_id = refs.get("venture_ref")
        decision_id = refs.get("decision_ref")
        if not venture_id or not decision_id:
            raise ExportError("secure decision event lacks keyed export reference commitments")
        return venture_id, decision_id
    return (_derived_id(source_id, "venture", venture_local),
            _derived_id(source_id, "decision", venture_local, decision_local))


def _canonical_row(source_id: str, source_version: str, license_info: dict,
                   privacy_status: str, synthetic: bool, key: tuple,
                   decision_event: dict, outcome_event: dict,
                   expected_events: list[dict], consent_event: dict,
                   enrollment_event: dict, independent_review_status: str,
                   secure_storage: bool) -> dict:
    venture_local, decision_local = key
    decision_payload = decision_event["payload"]
    outcome_payload = outcome_event["payload"]
    venture_id, decision_id = _export_decision_identity(
        source_id, key, decision_event, secure_storage)
    outcome_event_id = outcome_event.get("event_id")
    record_id = _derived_id(source_id, "record", decision_id, outcome_event_id)
    metrics = []
    for metric in outcome_payload.get("metrics") or []:
        copied = copy.deepcopy(metric)
        if not copied.get("measurement_method") and outcome_payload.get("measurement_method"):
            copied["measurement_method"] = outcome_payload["measurement_method"]
        metrics.append(copied)
    registered_expected = []
    for expected_event in expected_events:
        expected_payload = expected_event.get("payload") or {}
        item = {name: copy.deepcopy(expected_payload[name])
                for name in ("metric", "expected_value", "unit", "horizon",
                             "observation_window", "notes")
                if name in expected_payload}
        item["event_ref"] = expected_event.get("event_id")
        item["event_hash"] = expected_event.get("event_hash")
        registered_expected.append(item)
    row = {
        "record_id": record_id,
        "source_id": source_id,
        "source_version": source_version,
        "source_row_id": outcome_event_id,
        "venture_id": venture_id,
        "decision_id": decision_id,
        "decision_timestamp": decision_payload.get("decision_timestamp"),
        "decision_interval": decision_payload.get("decision_interval"),
        "pre_decision_state": copy.deepcopy(decision_payload.get("pre_decision_state") or []),
        "decision_actor": decision_payload.get("actor"),
        "assignment_type": decision_payload.get("assignment_type") or "observational",
        "action": {
            "description": (decision_payload.get("action") or {}).get("description"),
            "type": (decision_payload.get("action") or {}).get("type"),
            "parameters": (decision_payload.get("action") or {}).get("parameters"),
            "alternatives": copy.deepcopy(decision_payload.get("alternatives")),
            "constraints": copy.deepcopy(decision_payload.get("constraints")),
            "basis": decision_payload.get("action_basis") or
                     (decision_payload.get("action") or {}).get("basis"),
            "source_ref": decision_payload.get("action_source_ref") or
                          (decision_payload.get("action") or {}).get("source_ref"),
        },
        "outcome_timestamp": outcome_payload.get("outcome_timestamp"),
        "outcome_interval": outcome_payload.get("outcome_interval"),
        "outcome": {
            "description": outcome_payload.get("description") or
                           f"realized outcome recorded for decision {decision_id}",
            "metrics": metrics,
            "measurement_method": outcome_payload.get("measurement_method"),
            "basis": outcome_payload.get("basis"),
        },
        "decision_expectations": {
            "embedded": copy.deepcopy(decision_payload.get("expected_outcomes") or []),
            "registered": registered_expected,
        },
        "missing_data": _missing_data(decision_payload, outcome_payload),
        "evidence_provenance": {
            "workspace_study_id": decision_event.get("study_id"),
            "event_refs": {
                "consent": consent_event.get("event_id"),
                "enrollment": enrollment_event.get("event_id"),
                "decision": decision_event.get("event_id"),
                "expected_outcomes": [event.get("event_id") for event in expected_events],
                "outcome": outcome_event.get("event_id"),
            },
            "event_hashes": {
                "consent": consent_event.get("event_hash"),
                "enrollment": enrollment_event.get("event_hash"),
                "decision": decision_event.get("event_hash"),
                "expected_outcomes": [event.get("event_hash") for event in expected_events],
                "outcome": outcome_event.get("event_hash"),
            },
            "document_refs": _source_refs(decision_payload, outcome_payload,
                                          *[event.get("payload") or {}
                                            for event in expected_events]),
            "collector": "prospective-evidence-workspace",
        },
        "license": copy.deepcopy(license_info),
        "privacy_status": privacy_status,
        "independent_review_status": independent_review_status,
    }
    if synthetic:
        row["synthetic"] = True
    return row


def _sha256_file_stream(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _events_file_sha256(workspace: str | Path) -> str:
    return _sha256_file_stream(Path(workspace) / EVENTS_FILE)


def _workspace_control_sha256(workspace: str | Path) -> str:
    """Digest activation, protocol and secure-storage control state."""
    workspace = Path(workspace)
    digest = hashlib.sha256()

    def add_file(relative: str, path: Path) -> None:
        digest.update(relative.encode("utf-8") + b"\x00")
        if path.exists() and path.is_file():
            digest.update(b"present\x00")
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(chunk)
        else:
            digest.update(b"absent\x00")

    for relative in (STATE_FILE, ACTIVATION_CHAIN_FILE, REGISTRY_SNAPSHOT_FILE):
        add_file(relative, workspace / relative)
    for directory in (PAYLOAD_DIR, KEY_DIR, CERT_DIR):
        base = workspace / directory
        files = sorted((path for path in base.rglob("*") if path.is_file()),
                       key=lambda path: path.relative_to(workspace).as_posix()) if base.exists() else []
        for path in files:
            add_file(path.relative_to(workspace).as_posix(), path)
    return digest.hexdigest()


def _unchanged(workspace: str | Path, sequence: int, head: str | None,
               events_sha256: str, control_sha256: str) -> bool:
    current_events = load_events(workspace)
    current_sequence, current_head = _workspace_head(current_events)
    return (current_sequence == sequence and current_head == head and
            _events_file_sha256(workspace) == events_sha256 and
            _workspace_control_sha256(workspace) == control_sha256)


def export_workspace(workspace: str | Path, rows_out: str | Path,
                     manifest_out: str | Path, *, allow_synthetic: bool = False,
                     reviewer_registry_path: str | Path | None = None,
                     authorization_path: str | Path | None = None,
                     secure_store: SecurePayloadStore | None = None) -> dict:
    """Export a validated workspace to canonical rows plus a reproducible manifest.

    Integrity/authorization failures raise before output. Row-level scientific
    failures are represented in the manifest and never become eligible merely
    because the canonical schema is satisfied.
    """
    workspace = Path(workspace)
    state = load_state(workspace)
    secure_storage = (state.get("storage") or {}).get("mode") == STORAGE_SEPARATED
    if secure_storage and secure_store is None:
        raise ExportError("separated encrypted workspace export requires the external payload key")
    if (state.get("security_incident") or {}).get("active"):
        raise PermissionError("workspace is quarantined by an active security incident")
    validation = validate_workspace(workspace, secure_store=secure_store)
    if not validation["valid"]:
        raise ExportError("workspace validation failed: " + "; ".join(validation["errors"]))
    if secure_storage and not validation.get("security", {}).get("semantic_validation_performed"):
        raise ExportError("secure workspace semantic validation was not performed")
    try:
        events = load_events(workspace, secure_store=secure_store)
    except SecurePayloadError as exc:
        raise ExportError(f"secure payload reconstruction failed: {exc}") from exc
    sequence, head = _workspace_head(events)
    events_sha256 = _events_file_sha256(workspace)
    control_sha256 = _workspace_control_sha256(workspace)
    study_id = state.get("study_id")
    synthetic_mode = state.get("mode") == "software_validation_only"
    classes = {event.get("evidence_class") for event in events}
    reviewers = load_reviewer_registry(reviewer_registry_path) if reviewer_registry_path else {}
    reviewer_registry_sha256 = (hashlib.sha256(Path(reviewer_registry_path).read_bytes()).hexdigest()
                                if reviewer_registry_path else None)
    authorization_sha256 = None
    if synthetic_mode:
        if not allow_synthetic:
            raise PermissionError("synthetic export requires explicit allow_synthetic")
        if classes - {"synthetic_fixture"}:
            raise ExportError("synthetic workspace contains non-synthetic evidence")
        source_id = DEFAULT_SOURCE_ID
        source_version = SYNTHETIC_SOURCE_VERSION
        license_info = {
            "license_id": "synthetic-fixture-no-real-evidence",
            "restrictions": ["software validation only", "not evidence", "no training or qualification use"],
        }
        privacy_status = "public_nonpersonal"
        authorization = None
    else:
        if not activation_ready(workspace):
            raise PermissionError("real export requires complete authenticated workspace activation approvals")
        if authorization_path is None:
            raise PermissionError("real export requires an authorization manifest")
        if reviewer_registry_path is None:
            raise PermissionError("real export requires a reviewer registry")
        authorization = load_authorization(authorization_path, state, workspace, reviewers)
        authorization_sha256 = hashlib.sha256(Path(authorization_path).read_bytes()).hexdigest()
        source_id = authorization["source_id"]
        source_version = authorization["source_version"]
        license_info = authorization["license"]
        privacy_status = authorization["privacy_status"]
        if "real_participant" not in classes:
            raise ExportError("active workspace has no real participant evidence")
        if "synthetic_fixture" in classes:
            raise ExportError("active real-evidence workspace contains synthetic contamination")

    idx = _index_events(events)
    if idx["duplicate_enrollments"]:
        raise ExportError("duplicate venture enrollment identities detected")

    rows = []
    exclusions = []
    protected_local_values = set()
    review_security = {
        "review_events_seen": sum(len(v) for v in idx["reviews_by_target"].values()),
        "invalid_or_unauthorized_review_events": 0,
    }

    def exclusion(key: tuple, decision_event: dict, reason: str) -> dict:
        venture_id, decision_id = _export_decision_identity(
            source_id, key, decision_event, secure_storage)
        return {
            "venture_id": venture_id,
            "decision_id": decision_id,
            "reason": reason,
        }

    for key in sorted(idx["decisions"]):
        decision_event = idx["decisions"][key]
        outcome_events = idx["outcomes"].get(key, [])
        venture = key[0]
        enrollment = idx["enrollments"].get(venture)
        if enrollment is None:
            exclusions.append(exclusion(key, decision_event, "missing enrollment"))
            continue
        consent_id = (enrollment.get("payload") or {}).get("consent_id")
        consent = idx["consents"].get(consent_id)
        if consent is None:
            exclusions.append(exclusion(key, decision_event, "missing consent"))
            continue
        consent_payload = consent.get("payload") or {}
        if consent_payload.get("status") != "consented":
            exclusions.append(exclusion(key, decision_event, "consent is not active"))
            continue
        participant = _participant_for_venture(venture, enrollment, idx)
        protected_local_values.update(str(value) for value in (
            participant, consent_id, venture, key[1]) if value)
        if participant in idx["withdrawals"]:
            exclusions.append(exclusion(key, decision_event, "participant withdrawal recorded before export"))
            continue
        if not outcome_events:
            exclusions.append(exclusion(key, decision_event, "no linked outcome"))
            continue
        decision_review_ok, decision_review_problems = _valid_independent_review(
            decision_event, idx, reviewers)
        review_security["invalid_or_unauthorized_review_events"] += len(decision_review_problems)
        for outcome_event in outcome_events:
            outcome_review_ok, outcome_review_problems = _valid_independent_review(
                outcome_event, idx, reviewers)
            review_security["invalid_or_unauthorized_review_events"] += len(outcome_review_problems)
            independent = "passed" if decision_review_ok and outcome_review_ok else "pending"
            rows.append(_canonical_row(
                source_id, source_version, license_info, privacy_status,
                synthetic_mode, key, decision_event, outcome_event,
                idx["expected_outcomes"].get(key, []), consent, enrollment,
                independent, secure_storage))

    direct_identifier_findings = scan_direct_identifiers(rows, protected_local_values)
    if direct_identifier_findings:
        raise ExportError(
            "direct identifier scan failed; export aborted before write: " +
            json.dumps(direct_identifier_findings, sort_keys=True))
    small_cell_scan = small_cell_risk_scan(rows)
    validation_report = validate_rows(rows, registry_sources={source_id},
                                      ledger_limit=None)
    row_results = {
        row.get("record_id"): {
            "status": example.get("status"),
            "errors": example.get("errors"),
            "pending_reasons": example.get("pending_reasons"),
        }
        for row, example in zip(rows, validation_report["qualification_ledger_examples"])
    }
    unique_decision_ids = {row.get("decision_id") for row in rows}
    accepted_decision_ids = set()
    for row, example in zip(rows, validation_report["qualification_ledger_examples"]):
        if example.get("status") == "accepted":
            accepted_decision_ids.add(row.get("decision_id"))
    repeated_outcome_rows = max(0, len(rows) - len(unique_decision_ids))
    if synthetic_mode:
        classification = "software_validation_only_not_eligible"
    elif validation_report["row_counts"]["rejected"]:
        classification = "rejected_not_eligible"
    elif validation_report["row_counts"]["pending"]:
        classification = "pending_independent_review_not_eligible"
    elif rows and validation_report["row_counts"]["accepted"] == len(rows):
        classification = "eligible_subject_to_frozen_gate_and_independent_qualification"
    else:
        classification = "empty_not_eligible"

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "export_schema": EXPORT_SCHEMA,
        "study_id": study_id,
        "workspace_mode": state.get("mode"),
        "source_id": source_id,
        "source_version": source_version,
        "input_event_count": len(events),
        "exported_through_sequence": sequence,
        "workspace_head_event_hash": head,
        "workspace_events_file_sha256": events_sha256,
        "workspace_control_state_sha256": control_sha256,
        "reviewer_registry_sha256": reviewer_registry_sha256,
        "export_authorization_sha256": authorization_sha256,
        "row_count": len(rows),
        "unique_decision_count": len(unique_decision_ids),
        "repeated_outcome_association_rows": repeated_outcome_rows,
        "eligible_unique_decisions": len(accepted_decision_ids),
        "independent_sample_interpretation": "unique decisions, not outcome rows; repeated outcome associations must not be counted as independent decision samples",
        "excluded_decisions": exclusions,
        "rows_sha256": None,
        "row_results": row_results,
        "validation_report": validation_report,
        "review_security": review_security,
        "direct_identifier_scan": {
            "performed": True,
            "finding_count": len(direct_identifier_findings),
            "findings_are_hashed_not_raw": True,
        },
        "small_cell_risk_scan": small_cell_scan,
        "dataset_eligibility_classification": classification,
        "eligible_rows": validation_report["row_counts"]["accepted"],
        "counts_toward_frozen_gate": False if synthetic_mode else classification.startswith("eligible_subject"),
        "usable_for_training": False,
        "usable_for_training_reason": "synthetic fixture" if synthetic_mode else "requires separate training authorization, dataset/license approval and independent qualification review",
        "privacy_deletion_model": {
            "hash_chain_role": "integrity commitment only; not confidentiality, authenticity or erasure",
            "participant_data_in_immutable_events_allowed": False,
            "workspace_storage_mode": (state.get("storage") or {}).get("mode"),
            "participant_payloads_in_immutable_events": (state.get("storage") or {}).get("mode") != STORAGE_SEPARATED,
            "real_use_requirement": "erasable participant-bearing payloads must be separated from non-identifying commitments before activation",
            "withdrawn_rows_in_this_export": sum(1 for x in exclusions if "withdrawal" in x.get("reason", "")),
        },
    }
    if not _unchanged(workspace, sequence, head, events_sha256, control_sha256):
        raise RuntimeError("workspace changed during export before write")
    rows_digest = write_jsonl_atomic(rows_out, rows)
    if not _unchanged(workspace, sequence, head, events_sha256, control_sha256):
        raise RuntimeError("workspace changed during export after row write")
    manifest["rows_sha256"] = rows_digest
    atomic_write_json(manifest_out, manifest)
    return manifest


def allow_real_activation_ready(state: dict) -> bool:
    """Strict structural state check; cryptographic readiness requires activation_ready(root)."""
    activation = state.get("activation") or {}
    approvals = activation.get("required_approvals") or {}
    storage = state.get("storage") or {}
    retention = storage.get("retention_policy") or {}
    retention_ready = not REQUIRED_RETENTION_FIELDS - set(retention.keys())
    return (activation.get("activated") is True and bool(approvals) and
            all(value is True for value in approvals.values())
            and storage.get("mode") == STORAGE_SEPARATED and retention_ready
            and not (state.get("security_incident") or {}).get("active"))


def audit_export(workspace: str | Path, rows_path: str | Path,
                 manifest_path: str | Path) -> dict:
    """Re-check an exported bundle against the current workspace state."""
    errors = []
    warnings = []
    if not Path(rows_path).exists():
        errors.append("rows file missing")
        rows_bytes = b""
    else:
        rows_bytes = Path(rows_path).read_bytes()
    if not Path(manifest_path).exists():
        raise ExportError("export manifest missing; rows are not a verified export")
    manifest = _load_json(manifest_path)
    if manifest.get("schema") != MANIFEST_SCHEMA:
        errors.append("export manifest schema mismatch")
    rows_digest = hashlib.sha256(rows_bytes).hexdigest() if rows_bytes else None
    if rows_digest != manifest.get("rows_sha256"):
        errors.append("rows sha256 mismatch")
    try:
        events = load_events(workspace)
        sequence, head = _workspace_head(events)
        events_file_sha256 = _events_file_sha256(workspace)
    except (OSError, ValueError) as exc:
        errors.append(f"workspace unreadable: {exc}")
        events = []
        sequence, head = 0, None
        events_file_sha256 = None
    try:
        control_sha256 = _workspace_control_sha256(workspace)
    except OSError:
        control_sha256 = None
    control_changed = (manifest.get("workspace_control_state_sha256") is not None and
                       control_sha256 != manifest.get("workspace_control_state_sha256"))
    stale = (sequence != manifest.get("exported_through_sequence") or
             head != manifest.get("workspace_head_event_hash") or
             events_file_sha256 != manifest.get("workspace_events_file_sha256") or
             control_changed)
    if stale:
        warnings.append("workspace changed after export; export is stale")
    start = int(manifest.get("exported_through_sequence") or 0)
    later_withdrawals = []
    for event in events[start:]:
        if event.get("kind") in {"withdrawal_requested", "withdrawal_executed"}:
            refs = event.get("reference_commitments") or {}
            item = {
                "event_id": event.get("event_id"),
                "kind": event.get("kind"),
            }
            if (event.get("payload") or {}).get("participant_alias"):
                item["participant_alias"] = event["payload"]["participant_alias"]
            if refs.get("participant_ref"):
                item["participant_ref"] = refs["participant_ref"]
            later_withdrawals.append(item)
    if later_withdrawals:
        warnings.append("withdrawal recorded after export; exported rows require deletion or regeneration review")
    validation = validate_workspace(workspace) if events else {"valid": False, "errors": ["workspace unavailable"]}
    if not validation.get("valid"):
        errors.extend("workspace invalid: " + err for err in validation.get("errors", []))
    usable = False
    reason = "synthetic or non-eligible export" if manifest.get("workspace_mode") == "software_validation_only" else "stale/withdrawn/invalid export cannot be used"
    return {
        "schema": AUDIT_SCHEMA,
        "rows_path": str(rows_path),
        "manifest_path": str(manifest_path),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "stale": stale,
        "withdrawal_after_export": bool(later_withdrawals),
        "later_withdrawals": later_withdrawals,
        "dataset_eligibility_classification": manifest.get("dataset_eligibility_classification"),
        "usable_for_training": usable,
        "usable_for_training_reason": reason,
        "counts_toward_frozen_gate": False,
    }
