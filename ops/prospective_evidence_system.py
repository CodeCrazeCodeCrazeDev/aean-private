"""Draft-only prospective evidence system backend.

The backend models consent, enrollment, decision registration, expected and
realized outcomes, review, withdrawal and audit events. Its default mode is
``software_validation_only``: synthetic fixtures may exercise the interface,
but real participant records are refused until every activation approval is
explicitly present. It never contacts or recruits anyone.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime
from pathlib import Path

SCHEMA = "prospective-evidence-system-v1"
STATE_FILE = "protocol_state.json"
EVENTS_FILE = "events.jsonl"
VALID_MODES = {"software_validation_only", "approved_active"}
EVIDENCE_CLASSES = {"synthetic_fixture", "real_participant"}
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


def init_workspace(root: str | os.PathLike, study_id: str,
                   mode: str = "software_validation_only") -> dict:
    """Initialize an inactive validation workspace; never overwrite evidence."""
    if mode not in VALID_MODES:
        raise ValueError(f"unknown mode {mode}")
    if not study_id:
        raise ValueError("study_id is required")
    path = Path(root)
    if (path / STATE_FILE).exists() or (path / EVENTS_FILE).exists():
        raise FileExistsError("prospective evidence workspace already exists")
    path.mkdir(parents=True, exist_ok=True)
    state = {
        "schema": SCHEMA,
        "study_id": study_id,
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
    }
    _write_json(path / STATE_FILE, state)
    (path / EVENTS_FILE).write_bytes(b"")
    return state


def load_state(root: str | os.PathLike) -> dict:
    state = _load_json(Path(root) / STATE_FILE)
    if state.get("schema") != SCHEMA:
        raise ValueError("workspace schema mismatch")
    return state


def load_events(root: str | os.PathLike) -> list[dict]:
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
    return events


def _parse_time(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO string")
    text = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"invalid ISO timestamp {value!r}") from exc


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
    if kind == "review_recorded" and payload.get("verdict") not in REVIEW_VERDICTS:
        errors.append("review verdict is invalid")
    return errors


def _activation_allows_real(state: dict) -> bool:
    activation = state.get("activation", {})
    approvals = activation.get("required_approvals", {})
    return bool(activation.get("activated")) and all(approvals.values())


def append_event(root: str | os.PathLike, event: dict) -> dict:
    """Validate and append one event to the local evidence chain."""
    root = Path(root)
    state = load_state(root)
    errors = validate_event_payload(event)
    if errors:
        raise ValueError("; ".join(errors))
    if event.get("study_id") != state.get("study_id"):
        raise ValueError("event study_id does not match workspace")
    if event.get("evidence_class") == "real_participant" and not _activation_allows_real(state):
        raise PermissionError("real participant evidence is refused until activation approvals are complete")
    if state.get("mode") == "software_validation_only" and event.get("evidence_class") != "synthetic_fixture":
        raise PermissionError("software validation workspaces accept synthetic fixtures only")

    events = load_events(root)
    previous_hash = events[-1]["event_hash"] if events else None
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


def validate_workspace(root: str | os.PathLike) -> dict:
    """Validate hash integrity, references and basic temporal semantics."""
    errors = []
    warnings = []
    state = load_state(root)
    events = load_events(root)
    previous = None
    ids = set()
    decisions = {}
    outcomes = {}
    ventures = {}
    consents = {}
    consent_aliases = {}
    venture_aliases = {}
    withdrawn_aliases = {}
    for index, event in enumerate(events, 1):
        for payload_error in validate_event_payload(event):
            errors.append(f"event {index}: {payload_error}")
        body = {k: event.get(k) for k in (
            "schema", "study_id", "kind", "evidence_class", "payload",
            "sequence", "previous_hash")}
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
        prior_ids = set(ids)
        ids.add(event.get("event_id"))
        previous = event.get("event_hash")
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
            consents[payload.get("consent_id")] = event
            consent_aliases[payload.get("consent_id")] = payload.get("participant_alias")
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
                decision_time = _parse_time(decision["payload"]["decision_timestamp"])
                outcome_time = _parse_time(payload["outcome_timestamp"])
                if outcome_time <= decision_time:
                    errors.append(f"outcome for {key} is not after decision time")
            outcomes.setdefault(key, []).append(event)
        elif kind == "review_recorded":
            if payload.get("target_event_id") not in prior_ids:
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
    activation = state.get("activation", {})
    if state.get("mode") == "software_validation_only" and activation.get("activated"):
        warnings.append("validation workspace should not be marked active")
    return {
        "schema": "prospective-evidence-workspace-validation-v1",
        "study_id": state.get("study_id"),
        "mode": state.get("mode"),
        "events": len(events),
        "decisions_registered": len(decisions),
        "ventures_enrolled": len(ventures),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "activation_allows_real_participants": _activation_allows_real(state),
        "counts_toward_frozen_gate": False,
        "reason_not_counting": "workspace validation is software infrastructure; rows require real evidence, protocol activation and independent review",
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
