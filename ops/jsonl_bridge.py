"""Bridge: import a VentureWorkspace JSONL audit log into the kernel DB.

The JSONL file stays the authoritative record -- every imported row
points back to `<file>#<event hash>` via the artifact locator so a
verifier can reach the original material. Imported claims enter as
DRAFT reports only: importing is reconciliation, never verification.

Provenance mapping: an event's own `basis` is preserved when it is a
kernel PROVENANCE value; `operator_input` maps to reported_by_source
(the operator is the source); `draft`, missing or unsupported bases map
to `missing` with the original basis kept in the artifact excerpt.

Re-running the import on the same file+venture is idempotent and can
repair a partially imported event: an artifact without a linked draft
report is reused for the missing report rather than skipped forever.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import time
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from aean.memory import VentureWorkspace
from .kernel import Operator, PROVENANCE, REPORT_STATUS

_BASIS_MAP = {
    "operator_input": "reported_by_source",
    "draft": "missing",
}
IMPORT_AGENT = "jsonl-import"
_MISSING_CONFIDENCE = 0.0


def _read_events(path: str | Path) -> list[dict]:
    def _bad_constant(value):
        raise ValueError(f"non-finite JSON value {value}")

    def _finite_float(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError(f"non-finite JSON value {value}")
        return parsed

    events = []
    with open(path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(
                    line, parse_constant=_bad_constant,
                    parse_float=_finite_float)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(
                    f"malformed JSONL row {line_no}: {exc}") from exc
            if not isinstance(event, dict):
                raise ValueError(f"JSONL row {line_no} is not an object")
            events.append(event)
    if not events:
        raise ValueError("venture ledger has no events")
    first = events[0]
    if (first.get("kind") != "venture"
            or not isinstance(first.get("venture_id"), str)
            or not first.get("venture_id")
            or not isinstance(first.get("business_type"), str)
            or not first.get("business_type")):
        raise ValueError("venture ledger lacks a valid genesis event")
    if sum(e.get("kind") == "venture" for e in events) != 1:
        raise ValueError("venture ledger must contain exactly one genesis event")
    return events


def _load_workspace(jsonl_path: str | Path):
    """Read and verify the ledger once; never creates a missing file."""
    events = _read_events(jsonl_path)
    previous = None
    for event in events:
        try:
            event_hash = VentureWorkspace._hash(
                {k: v for k, v in event.items() if k != "hash"})
        except (TypeError, ValueError) as exc:
            raise ValueError("venture ledger contains a malformed event") from exc
        if (event.get("previous_hash") != previous
                or event.get("hash") != event_hash):
            raise ValueError("venture audit chain is inconsistent")
        previous = event["hash"]
    return SimpleNamespace(path=str(jsonl_path), events=events,
                           venture_id=events[0]["venture_id"],
                           business_type=events[0]["business_type"])


def _ts(value, name: str) -> float | None:
    """ISO date or datetime -> epoch; malformed values fail closed."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be an ISO date/datetime")
    for candidate in (value, value + "T00:00:00"):
        try:
            ts = datetime.fromisoformat(candidate).timestamp()
        except ValueError:
            continue
        if math.isfinite(ts):
            return ts
    raise ValueError(f"{name} must be an ISO date/datetime")


def _iso_date(value, name: str) -> date | None:
    """Date-only evidence boundary; datetimes are not date evidence."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name} must be an ISO date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO date") from exc


def _date_ts(value, name: str) -> float | None:
    parsed = _iso_date(value, name)
    if parsed is None:
        return None
    return datetime(parsed.year, parsed.month, parsed.day).timestamp()


def _provenance(event: dict) -> str:
    basis = _BASIS_MAP.get(event.get("basis"),
                           event.get("basis", "missing"))
    return basis if basis in PROVENANCE else "missing"


def _claim_text(event: dict) -> str:
    for key in ("claim", "hypothesis", "metric", "reason", "summary"):
        if event.get(key):
            return f"{event['kind']}: {event[key]}"
    return f"{event['kind']}: {event.get('id', '')}"


def _excerpt(event: dict) -> str:
    keep = {k: v for k, v in event.items()
            if k not in ("hash", "previous_hash", "created_at")}
    return json.dumps(keep, sort_keys=True, default=str,
                      allow_nan=False)[:4000]


def _loc_prefix(jsonl_path: str | Path) -> str:
    return os.path.abspath(str(jsonl_path)) + "#"


_LEDGER_KINDS = {
    "venture", "evidence", "proposal", "review", "result", "outcomes",
    "correction", "reopen", "artifact", "artifact_review",
}
_SOURCE_REQUIRED_KINDS = {"evidence", "result", "outcomes"}
_RESULT_BASES = {"observed", "reported_by_source", "inferred",
                 "simulated", "proxy"}
_ARTIFACT_TYPES = {"product_spec", "outreach", "crm_note",
                   "finance_plan", "support_reply"}
_OPERATOR_INPUT_KINDS = {"venture", "review", "correction",
                         "artifact_review"}
_DRAFT_KINDS = {"proposal", "artifact"}


def _require_text(event: dict, key: str, event_id: str) -> str:
    value = event.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"event {event_id} lacks a valid {key}")
    return value


def _finite_number(value) -> bool:
    try:
        return (not isinstance(value, bool)
                and isinstance(value, (int, float))
                and math.isfinite(value))
    except (OverflowError, TypeError):
        return False


def _require_finite(event: dict, key: str, event_id: str,
                    *, low: float | None = None,
                    high: float | None = None) -> float:
    value = event.get(key)
    if (not _finite_number(value)
            or (low is not None and value < low)
            or (high is not None and value > high)):
        raise ValueError(f"event {event_id} has invalid {key}")
    return float(value)


def _require_ids(event: dict, key: str, event_id: str) -> list[str]:
    values = event.get(key)
    if (not isinstance(values, list) or not values
            or any(not isinstance(value, str) or not value.strip()
                   for value in values)):
        raise ValueError(f"event {event_id} has malformed {key}")
    if len(set(values)) != len(values):
        raise ValueError(f"event {event_id} has duplicate {key}")
    return values


def _validated_kind_fields(event: dict, kind: str, event_id: str) -> None:
    if kind == "venture":
        _require_text(event, "venture_id", event_id)
        _require_text(event, "business_type", event_id)
    elif kind == "evidence":
        _require_text(event, "claim", event_id)
        _require_text(event, "source_id", event_id)
        if event.get("basis") not in VentureWorkspace.EVIDENCE_BASIS:
            raise ValueError(f"event {event_id} has invalid basis")
        fields = event.get("fields", {})
        if not isinstance(fields, dict):
            raise ValueError(f"event {event_id} has malformed fields")
        observed = _iso_date(event.get("observed_at"), "observed_at")
        for name, entry in fields.items():
            if not isinstance(name, str) or not name:
                raise ValueError(f"event {event_id} has an invalid field name")
            if not isinstance(entry, dict):
                raise ValueError(
                    f"event {event_id} field {name} is not an object")
            if ("value" not in entry
                    or entry.get("basis") not in VentureWorkspace.EVIDENCE_BASIS
                    or not isinstance(entry.get("source_id"), str)
                    or not entry.get("source_id").strip()):
                raise ValueError(
                    f"event {event_id} field {name} lacks provenance")
            known = _iso_date(
                entry.get("known_at"), f"field {name} known_at")
            if (known is None or known > date.today()
                    or (observed is not None and known < observed)):
                raise ValueError(
                    f"event {event_id} field {name} has invalid known_at")
    elif kind == "proposal":
        _require_text(event, "hypothesis", event_id)
        _require_text(event, "metric", event_id)
        _require_text(event, "stop_rule", event_id)
        _require_finite(event, "predicted_value", event_id,
                        low=0.0, high=1.0)
        _require_finite(event, "cost_cap", event_id, low=0.0)
        _require_ids(event, "evidence_ids", event_id)
        if (not isinstance(event.get("alternatives"), list)
                or not event["alternatives"]):
            raise ValueError(f"event {event_id} lacks valid alternatives")
        if ("what_would_change" in event and
                (not isinstance(event["what_would_change"], str)
                 or not event["what_would_change"])):
            raise ValueError(
                f"event {event_id} has invalid what_would_change")
        if ("failure_modes" in event and
                (not isinstance(event["failure_modes"], list)
                 or not event["failure_modes"])):
            raise ValueError(
                f"event {event_id} has invalid failure_modes")
        if ("permissions_needed" in event
                and not isinstance(event["permissions_needed"], list)):
            raise ValueError(
                f"event {event_id} has invalid permissions_needed")
        if ("provenance" in event
                and not isinstance(event["provenance"], dict)):
            raise ValueError(f"event {event_id} has invalid provenance")
    elif kind == "review":
        _require_text(event, "proposal_id", event_id)
        _require_text(event, "reviewer", event_id)
        if not isinstance(event.get("approved"), bool):
            raise ValueError(f"event {event_id} has invalid approved")
        _require_finite(event, "approved_budget", event_id, low=0.0)
        if ("stale_premise" in event
                and not isinstance(event["stale_premise"], bool)):
            raise ValueError(f"event {event_id} has invalid stale_premise")
    elif kind == "result":
        _require_text(event, "proposal_id", event_id)
        _require_text(event, "metric", event_id)
        _require_text(event, "source_id", event_id)
        _require_finite(event, "metric_value", event_id,
                        low=0.0, high=1.0)
        if event.get("basis") not in _RESULT_BASES:
            raise ValueError(f"event {event_id} has invalid basis")
    elif kind == "outcomes":
        _require_text(event, "proposal_id", event_id)
        _require_text(event, "source_id", event_id)
        if event.get("basis") != "reported_by_source":
            raise ValueError(f"event {event_id} has invalid basis")
        metrics = event.get("metrics")
        if (not isinstance(metrics, dict) or not metrics
                or any(not isinstance(name, str) or not name
                       or not _finite_number(value)
                       for name, value in metrics.items())):
            raise ValueError(f"event {event_id} has invalid metrics")
    elif kind == "correction":
        _require_text(event, "evidence_id", event_id)
        _require_text(event, "reason", event_id)
        _require_text(event, "corrected_by", event_id)
        if (event.get("replacement_claim") is not None
                and not isinstance(event["replacement_claim"], str)):
            raise ValueError(
                f"event {event_id} has invalid replacement_claim")
    elif kind == "reopen":
        _require_text(event, "proposal_id", event_id)
        _require_text(event, "outcome_id", event_id)
        _require_text(event, "trigger", event_id)
    elif kind == "artifact":
        _require_text(event, "proposal_id", event_id)
        _require_text(event, "content", event_id)
        _require_text(event, "request_id", event_id)
        if event.get("artifact_type") not in _ARTIFACT_TYPES:
            raise ValueError(f"event {event_id} has invalid artifact_type")
        if event.get("external_actions") != 0 or isinstance(
                event.get("external_actions"), bool):
            raise ValueError(f"event {event_id} claims external actions")
    elif kind == "artifact_review":
        _require_text(event, "artifact_id", event_id)
        _require_text(event, "reviewer", event_id)
        if not isinstance(event.get("approved"), bool):
            raise ValueError(f"event {event_id} has invalid approved")
        if event.get("external_actions") != 0 or isinstance(
                event.get("external_actions"), bool):
            raise ValueError(f"event {event_id} claims external actions")

    basis = event.get("basis")
    if kind in _OPERATOR_INPUT_KINDS and basis != "operator_input":
        raise ValueError(f"event {event_id} has invalid basis")
    if kind in _DRAFT_KINDS and basis != "draft":
        raise ValueError(f"event {event_id} has invalid basis")


def _validated_fields(event: dict, loc_prefix: str) -> dict:
    kind = event.get("kind")
    event_id = event.get("id")
    event_hash = event.get("hash")
    if (kind not in _LEDGER_KINDS
            or not isinstance(event_id, str) or not event_id.strip()
            or not isinstance(event_hash, str) or not event_hash.strip()):
        raise ValueError("ledger event lacks typed kind/id/hash")
    expected_id = VentureWorkspace._hash(
        {k: v for k, v in event.items() if k not in ("hash", "id")})[:16]
    if event_id != expected_id:
        raise ValueError(f"event {event_id} has inconsistent id")
    _validated_kind_fields(event, kind, event_id)
    source_id = event.get("source_id")
    if source_id is not None and (
            not isinstance(source_id, str) or not source_id.strip()):
        raise ValueError(f"event {event_id} has malformed source_id")
    if kind in _SOURCE_REQUIRED_KINDS and not source_id:
        raise ValueError(f"event {event_id} lacks source_id")
    created = _ts(event.get("created_at"), "created_at")
    if created is None:
        raise ValueError(f"event {event_id} lacks created_at")
    Operator._past_time(created, "event created_at")
    if kind in _SOURCE_REQUIRED_KINDS:
        observed_day = _iso_date(event.get("observed_at"), "observed_at")
        known_day = _iso_date(event.get("known_at"), "known_at")
        if observed_day is None or known_day is None:
            raise ValueError(f"event {event_id} lacks observed_at/known_at")
        if observed_day > known_day or known_day > date.today():
            raise ValueError(
                f"event {event_id} has invalid observed/known dates")
        observed = _date_ts(event.get("observed_at"), "observed_at")
        known = _date_ts(event.get("known_at"), "known_at")
    else:
        observed = _ts(event.get("observed_at"), "observed_at")
        known = _ts(event.get("known_at"), "known_at")
    observed = created if observed is None else observed
    known = created if known is None else known
    Operator._past_time(observed, "artifact observed_at")
    Operator._past_time(known, "report known_at")
    confidence = event.get("confidence", _MISSING_CONFIDENCE)
    if (not _finite_number(confidence)
            or not 0 <= confidence <= 1):
        raise ValueError(f"event {event_id} has invalid confidence")
    return {
        "kind": kind, "id": event_id, "hash": event_hash,
        "locator": loc_prefix + event_hash,
        "source_id": source_id or f"jsonl:{kind}",
        "excerpt": _excerpt(event),
        "observed_at": observed,
        "claim": _claim_text(event),
        "provenance": _provenance(event),
        "confidence": confidence,
        "known_at": known,
    }


def _validate_relationships(events: list[dict]) -> None:
    """Verify append-only lifecycle references, not just row shape."""
    evidence: dict[str, dict] = {}
    proposals: dict[str, dict] = {}
    reviews: dict[str, dict] = {}
    results: dict[str, dict] = {}
    outcome_records: dict[str, dict] = {}
    artifacts: dict[str, dict] = {}
    artifact_reviews: set[str] = set()
    request_ids: set[str] = set()
    positions: dict[str, int] = {}
    corrections: list[tuple[str, int]] = []

    for index, event in enumerate(events):
        kind, event_id = event["kind"], event["id"]
        positions[event_id] = index
        if kind == "evidence":
            evidence[event_id] = event
        elif kind == "proposal":
            missing = [eid for eid in event["evidence_ids"]
                       if eid not in evidence]
            if missing:
                raise ValueError(
                    f"proposal {event_id} cites missing evidence {missing}")
            proposals[event_id] = event
        elif kind == "review":
            proposal = proposals.get(event["proposal_id"])
            if proposal is None:
                raise ValueError(
                    f"review {event_id} cites missing proposal")
            if event["proposal_id"] in reviews:
                raise ValueError(
                    f"proposal {event['proposal_id']} has duplicate reviews")
            if (event["approved"] and
                    event["approved_budget"] > proposal["cost_cap"]):
                raise ValueError(
                    f"review {event_id} approves budget above cap")
            if not event["approved"] and event["approved_budget"] != 0:
                raise ValueError(
                    f"review {event_id} rejects with a nonzero budget")
            stale = any(
                corrected_id in proposal["evidence_ids"]
                and positions[event["proposal_id"]] < correction_index < index
                for corrected_id, correction_index in corrections)
            if event.get("stale_premise", False) != stale:
                raise ValueError(
                    f"review {event_id} has inconsistent stale_premise")
            reviews[event["proposal_id"]] = event
        elif kind == "result":
            proposal = proposals.get(event["proposal_id"])
            review = reviews.get(event["proposal_id"])
            if proposal is None:
                raise ValueError(
                    f"result {event_id} cites missing proposal")
            if event["proposal_id"] in results:
                raise ValueError(
                    f"proposal {event['proposal_id']} has duplicate results")
            if review is None or not review["approved"]:
                raise ValueError(
                    f"result {event_id} has no approved review")
            if event["metric"] != proposal["metric"]:
                raise ValueError(
                    f"result {event_id} metric does not match proposal")
            result_day = _iso_date(event["observed_at"], "observed_at")
            proposal_day = _iso_date(
                proposal["created_at"][:10], "proposal created_at")
            if result_day < proposal_day:
                raise ValueError(
                    f"result {event_id} predates its proposal")
            results[event["proposal_id"]] = event
            outcome_records[event_id] = event
        elif kind == "outcomes":
            if (event["proposal_id"] not in proposals
                    or event["proposal_id"] not in reviews
                    or not reviews[event["proposal_id"]]["approved"]):
                raise ValueError(
                    f"outcomes {event_id} has no approved proposal")
            outcome_records[event_id] = event
        elif kind == "correction":
            if event["evidence_id"] not in evidence:
                raise ValueError(
                    f"correction {event_id} cites missing evidence")
            corrections.append((event["evidence_id"], index))
        elif kind == "reopen":
            outcome = outcome_records.get(event["outcome_id"])
            if event["proposal_id"] not in proposals or outcome is None:
                raise ValueError(
                    f"reopen {event_id} cites missing proposal/outcome")
            if outcome["proposal_id"] != event["proposal_id"]:
                raise ValueError(
                    f"reopen {event_id} links a different proposal")
        elif kind == "artifact":
            if event["proposal_id"] not in proposals:
                raise ValueError(
                    f"artifact {event_id} cites missing proposal")
            if event["request_id"] in request_ids:
                raise ValueError(
                    f"artifact {event_id} reuses request_id")
            request_ids.add(event["request_id"])
            artifacts[event_id] = event
        elif kind == "artifact_review":
            if event["artifact_id"] not in artifacts:
                raise ValueError(
                    f"artifact_review {event_id} cites missing artifact")
            if event["artifact_id"] in artifact_reviews:
                raise ValueError(
                    f"artifact {event['artifact_id']} has duplicate reviews")
            artifact_reviews.add(event["artifact_id"])


def _expected_fields(events: list[dict], loc_prefix: str) -> list[dict]:
    rows = [_validated_fields(event, loc_prefix) for event in events]
    ids = [row["id"] for row in rows]
    hashes = [row["hash"] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("ledger contains duplicate event ids")
    if len(set(hashes)) != len(hashes):
        raise ValueError("ledger contains duplicate event hashes")
    _validate_relationships(events)
    return rows


def _venture_id(kernel: Operator, name: str) -> int | None:
    rows = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=? ORDER BY id",
        (name,)).fetchall()
    if len(rows) > 1:
        raise ValueError(
            f"ledger venture name is ambiguous in kernel: {name}")
    return rows[0]["id"] if rows else None


def _artifact_rows(kernel: Operator, venture_id: int,
                   loc_prefix: str) -> list[dict]:
    return [dict(r) for r in kernel.db.execute(
        "SELECT id,source_id,locator,content_hash,excerpt,observed_at,"
        "stored_at FROM artifacts "
        "WHERE venture_id=? AND substr(locator,1,?)=?",
        (venture_id, len(loc_prefix), loc_prefix))]


def _artifact_by_locator(rows: list[dict]) -> dict[str, list[dict]]:
    by_locator: dict[str, list[dict]] = {}
    for row in rows:
        by_locator.setdefault(row["locator"], []).append(row)
    return by_locator


def _report_rows(kernel: Operator, venture_id: int) -> list[dict]:
    rows = []
    for row in kernel.db.execute(
            "SELECT id,status,claim,provenance,confidence,known_at,"
            "evidence,task_id,opportunity_id,verifier_id,verified_at,"
            "created_at,content_hash FROM reports "
            "WHERE agent_id=? AND venture_id=?",
            (IMPORT_AGENT, venture_id)):
        item = dict(row)
        try:
            evidence = json.loads(item["evidence"] or "[]")
        except (TypeError, json.JSONDecodeError):
            evidence = None
        item["evidence_ids"] = evidence
        rows.append(item)
    return rows


def _reports_by_artifact(rows: list[dict]) -> dict[int, list[dict]]:
    by_artifact: dict[int, list[dict]] = {}
    for row in rows:
        if not isinstance(row["evidence_ids"], list):
            continue
        for aid in row["evidence_ids"]:
            if isinstance(aid, int) and not isinstance(aid, bool):
                by_artifact.setdefault(aid, []).append(row)
    return by_artifact


def _artifact_shape_valid(row: dict) -> bool:
    try:
        Operator._past_time(row["stored_at"], "artifact stored_at")
    except (TypeError, ValueError, OverflowError):
        return False
    return row["content_hash"] is None


def _artifact_matches(row: dict, expected: dict) -> bool:
    return (_artifact_shape_valid(row)
            and row["source_id"] == expected["source_id"]
            and row["excerpt"] == expected["excerpt"]
            and row["observed_at"] == expected["observed_at"])


def _report_matches(row: dict, expected: dict, artifact_id: int) -> bool:
    return (row["status"] == "draft"
            and row["claim"] == expected["claim"]
            and row["provenance"] == expected["provenance"]
            and row["confidence"] == expected["confidence"]
            and row["known_at"] == expected["known_at"]
            and row["evidence_ids"] == [artifact_id])


def _report_shape_valid(row: dict) -> bool:
    try:
        Operator._probability(row["confidence"], "report confidence")
        Operator._past_time(row["known_at"], "report known_at")
        Operator._past_time(row["created_at"], "report created_at")
    except (TypeError, ValueError, OverflowError):
        return False
    ids = row["evidence_ids"]
    if not (isinstance(row["claim"], str) and row["claim"]
            and row["provenance"] in PROVENANCE
            and row["status"] in REPORT_STATUS
            and row["task_id"] is None
            and row["opportunity_id"] is None
            and row["verifier_id"] is None
            and row["verified_at"] is None
            and isinstance(ids, list) and len(ids) == 1
            and isinstance(ids[0], int) and not isinstance(ids[0], bool)
            and ids[0] > 0):
        return False
    expected_hash = Operator._hash(
        row["claim"], row["provenance"], ids, row["known_at"])
    return row["content_hash"] == expected_hash


def _store_imported_claim(kernel: Operator, venture_id: int,
                          row: dict) -> tuple[int, int]:
    """Atomically store one artifact and its draft report.

    Public helpers intentionally commit separately; the bridge needs the
    pair to be all-or-nothing so a report validation failure cannot leave
    an artifact that looks imported without its claim.
    """
    kernel.require_active_venture(venture_id)
    kernel._nonempty_text(row["source_id"], "artifact source_id")
    kernel._nonempty_text(row["claim"], "report claim")
    if not isinstance(row["locator"], str) or not row["locator"]:
        raise ValueError("artifact locator must be non-empty text")
    if not isinstance(row["excerpt"], str):
        raise ValueError("artifact excerpt must be text")
    Operator._past_time(row["observed_at"], "artifact observed_at")
    Operator._past_time(row["known_at"], "report known_at")
    kernel.require_tenant_access(
        venture_id, IMPORT_AGENT, "research:write", 1)
    try:
        cur = kernel.db.execute(
            "INSERT INTO artifacts(venture_id,source_id,locator,"
            "content_hash,excerpt,observed_at,stored_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (venture_id, row["source_id"], row["locator"], None,
             row["excerpt"], row["observed_at"], time.time()))
        aid = cur.lastrowid
        rid = kernel._insert_report(
            venture_id, IMPORT_AGENT, row["claim"], row["provenance"],
            row["confidence"], [aid], row["known_at"])
        kernel._append_event(
            "artifact_stored", "artifact", None, IMPORT_AGENT,
            kernel._canonical_json({"venture_id": venture_id,
                                    "source_id": row["source_id"]}))
        kernel._append_event(
            "report_submitted", "report", None, IMPORT_AGENT,
            kernel._canonical_json({"venture_id": venture_id,
                                    "provenance": row["provenance"],
                                    "opportunity_id": None}))
        kernel.db.commit()
    except Exception:
        kernel.db.rollback()
        raise
    return aid, rid


def _validate_existing_import(expected: list[dict],
                              artifact_rows: list[dict],
                              reports: list[dict]) -> None:
    """Fail before writes if existing bridge state is inconsistent."""
    expected_locators = {row["locator"]: row for row in expected}
    artifact_by_loc = _artifact_by_locator(artifact_rows)
    artifact_ids = {row["id"] for row in artifact_rows}

    malformed_artifacts = [row["id"] for row in artifact_rows
                           if not _artifact_shape_valid(row)]
    if malformed_artifacts:
        raise ValueError(
            f"malformed imported artifacts: {malformed_artifacts}")
    unexpected = [row["id"] for row in artifact_rows
                  if row["locator"] not in expected_locators]
    if unexpected:
        raise ValueError(
            f"unexpected artifacts for this ledger: {unexpected}")
    for row in expected:
        matches = artifact_by_loc.get(row["locator"], [])
        if len(matches) > 1:
            raise ValueError(
                f"duplicate artifact locator {row['locator']}")
        if matches and not _artifact_matches(matches[0], row):
            raise ValueError(
                f"artifact {matches[0]['id']} does not match ledger "
                f"event {row['id']}")

    malformed = [row["id"] for row in reports
                 if not _report_shape_valid(row)]
    if malformed:
        raise ValueError(f"malformed imported reports: {malformed}")
    unlinked = [row["id"] for row in reports
                if row["evidence_ids"][0] not in artifact_ids]
    if unlinked:
        raise ValueError(f"imported reports cite foreign artifacts: "
                         f"{unlinked}")
    non_draft = [row["id"] for row in reports
                 if row["status"] != "draft"]
    if non_draft:
        raise ValueError(f"imported reports are not drafts: {non_draft}")

    report_links = _reports_by_artifact(reports)
    for artifact_id, linked in report_links.items():
        if len(linked) != 1:
            raise ValueError(
                f"artifact {artifact_id} has duplicate imported reports")
        artifact = next(row for row in artifact_rows
                        if row["id"] == artifact_id)
        expected_row = expected_locators[artifact["locator"]]
        if not _report_matches(linked[0], expected_row, artifact_id):
            raise ValueError(
                f"report {linked[0]['id']} does not match ledger event "
                f"{expected_row['id']}")


def import_venture_workspace(kernel: Operator, jsonl_path: str,
                             venture_name: str | None = None) -> dict:
    """Import one workspace log. Returns a reconciliation report."""
    ws = _load_workspace(jsonl_path)
    if venture_name is not None:
        if not isinstance(venture_name, str) or not venture_name:
            raise ValueError("venture_name must be non-empty text")
        if venture_name != ws.venture_id:
            raise ValueError(
                "venture_name must match the ledger genesis venture_id")
    name = ws.venture_id
    loc_prefix = _loc_prefix(jsonl_path)
    expected = _expected_fields(ws.events, loc_prefix)

    vid = _venture_id(kernel, name)
    artifact_rows = (_artifact_rows(kernel, vid, loc_prefix)
                     if vid is not None else [])
    reports = _report_rows(kernel, vid) if vid is not None else []
    _validate_existing_import(expected, artifact_rows, reports)

    role = kernel.agent_role(IMPORT_AGENT)
    if role is not None and role != "importer":
        raise ValueError(f"{IMPORT_AGENT} has conflicting role {role}")
    if vid is None:
        vid = kernel.create_venture(name)
    if role is None:
        kernel.register_agent(IMPORT_AGENT, role="importer")

    artifacts = _artifact_by_locator(artifact_rows)
    report_links = _reports_by_artifact(reports)

    counts, repaired, skipped = {}, 0, 0
    for row in expected:
        artifact_rows = artifacts.get(row["locator"], [])
        if len(artifact_rows) > 1:
            raise ValueError(
                f"duplicate artifact locator {row['locator']}")
        if artifact_rows:
            artifact = artifact_rows[0]
            if not _artifact_matches(artifact, row):
                raise ValueError(
                    f"artifact {artifact['id']} does not match ledger event "
                    f"{row['id']}")
            aid = artifact["id"]
            repaired += 1
        else:
            aid, _rid = _store_imported_claim(kernel, vid, row)
            artifact = {"id": aid, "locator": row["locator"],
                        "source_id": row["source_id"],
                        "excerpt": row["excerpt"],
                        "observed_at": row["observed_at"]}
            artifacts.setdefault(row["locator"], []).append(artifact)
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
            continue

        linked = report_links.get(aid, [])
        if linked:
            skipped += 1
            continue
        kernel.submit_report(
            vid, IMPORT_AGENT, row["claim"], row["provenance"],
            confidence=row["confidence"], evidence=[aid],
            known_at=row["known_at"])
        report_links.setdefault(aid, []).append({
            "claim": row["claim"], "provenance": row["provenance"],
            "confidence": row["confidence"], "known_at": row["known_at"],
            "evidence_ids": [aid], "status": "draft"})
        counts[row["kind"]] = counts.get(row["kind"], 0) + 1

    return {"venture_id": vid, "venture": name,
            "imported": counts, "skipped_existing": skipped,
            "reused_artifacts": repaired,
            "total_events": len(ws.events),
            "hash_chain": "verified",
            "reports_status": "draft_only"}


def reconcile(kernel: Operator, jsonl_path: str) -> dict:
    """Post-import check: every ledger event has a matching artifact and
    exactly one matching draft report, with both chains verified.

    Both checks are scoped to the ledger's signed genesis venture. A
    malformed ledger or kernel row fails closed in the returned report;
    this function never writes or mutates either store.
    """
    errors: list[str] = []
    try:
        ws = _load_workspace(jsonl_path)
        loc_prefix = _loc_prefix(jsonl_path)
        expected = _expected_fields(ws.events, loc_prefix)
    except (OSError, ValueError, TypeError) as exc:
        return {"events": 0, "venture": None, "venture_id": None,
                "missing_artifacts": [], "duplicate_artifacts": [],
                "unexpected_artifacts": [], "mismatched_artifacts": [],
                "missing_reports": [], "duplicate_reports": [],
                "mismatched_reports": [], "malformed_artifacts": [],
                "malformed_reports": [], "unlinked_import_reports": 0,
                "auto_verified_reports": 0,
                "event_chain": {"ok": False, "reason": "not checked"},
                "jsonl_chain": "invalid",
                "linked_artifact_reports": 0,
                "errors": [str(exc)], "ok": False}

    try:
        vid = _venture_id(kernel, ws.venture_id)
        artifact_rows = (_artifact_rows(kernel, vid, loc_prefix)
                         if vid is not None else [])
        reports = _report_rows(kernel, vid) if vid is not None else []
    except (sqlite3.Error, AttributeError, TypeError, ValueError) as exc:
        return {"events": len(ws.events),
                "venture": ws.venture_id, "venture_id": None,
                "missing_artifacts": [row["id"] for row in expected],
                "duplicate_artifacts": [],
                "unexpected_artifacts": [],
                "mismatched_artifacts": [],
                "missing_reports": [], "duplicate_reports": [],
                "mismatched_reports": [], "malformed_reports": [],
                "malformed_artifacts": [],
                "unlinked_import_reports": 0,
                "auto_verified_reports": 0,
                "event_chain": {"ok": False, "reason": "not checked"},
                "jsonl_chain": "verified",
                "linked_artifact_reports": 0,
                "errors": [f"kernel store unreadable: {exc}"],
                "ok": False}
    report_links = _reports_by_artifact(reports)

    artifact_by_loc = _artifact_by_locator(artifact_rows)
    expected_locators = {row["locator"] for row in expected}
    expected_artifact_ids = {row["id"] for row in artifact_rows
                             if row["locator"] in expected_locators}
    unexpected_artifacts = [row["id"] for row in artifact_rows
                            if row["locator"] not in expected_locators]
    missing_artifacts, duplicate_artifacts = [], []
    missing_reports, duplicate_reports = [], []
    mismatched_artifacts, mismatched_reports = [], []
    malformed_artifacts = [row["id"] for row in artifact_rows
                           if not _artifact_shape_valid(row)]
    malformed_reports = [row["id"] for row in reports
                         if not _report_shape_valid(row)]
    linked_artifact_ids = set()
    for row in reports:
        if isinstance(row["evidence_ids"], list):
            linked_artifact_ids.update(
                aid for aid in row["evidence_ids"]
                if aid in expected_artifact_ids)

    for row in expected:
        artifacts = artifact_by_loc.get(row["locator"], [])
        if not artifacts:
            missing_artifacts.append(row["id"])
            missing_reports.append(row["id"])
            continue
        if len(artifacts) > 1:
            duplicate_artifacts.append(row["id"])
        if any(not _artifact_matches(artifact, row)
               for artifact in artifacts):
            mismatched_artifacts.append(row["id"])
        linked = [(artifact["id"], report)
                  for artifact in artifacts
                  for report in report_links.get(artifact["id"], [])]
        if not linked:
            missing_reports.append(row["id"])
        elif len({report["id"] for _aid, report in linked}) > 1:
            duplicate_reports.append(row["id"])
        if not any(_report_matches(report, row, aid)
                   for aid, report in linked):
            mismatched_reports.append(row["id"])

    auto_verified = sum(row["status"] != "draft" for row in reports)
    unlinked_reports = sum(
        not isinstance(row["evidence_ids"], list)
        or not any(aid in expected_artifact_ids
                   for aid in row["evidence_ids"])
        for row in reports)
    try:
        chain = kernel.verify_event_chain()
    except Exception as exc:
        chain = {"ok": False, "reason": type(exc).__name__}
    for label, values in (
            ("missing_artifacts", missing_artifacts),
            ("duplicate_artifacts", duplicate_artifacts),
            ("unexpected_artifacts", unexpected_artifacts),
            ("mismatched_artifacts", mismatched_artifacts),
            ("missing_reports", missing_reports),
            ("duplicate_reports", duplicate_reports),
            ("mismatched_reports", mismatched_reports)):
        if values:
            errors.append(f"{label}: {sorted(set(values))}")
    if malformed_artifacts:
        errors.append(f"malformed_artifacts: {malformed_artifacts}")
    if malformed_reports:
        errors.append(f"malformed_reports: {malformed_reports}")
    if unlinked_reports:
        errors.append(f"unlinked_import_reports: {unlinked_reports}")
    if auto_verified:
        errors.append(f"auto_verified_reports: {auto_verified}")
    if not chain.get("ok"):
        errors.append("kernel event chain invalid")
    return {"events": len(ws.events),
            "venture": ws.venture_id, "venture_id": vid,
            "missing_artifacts": missing_artifacts,
            "duplicate_artifacts": duplicate_artifacts,
            "unexpected_artifacts": unexpected_artifacts,
            "mismatched_artifacts": mismatched_artifacts,
            "missing_reports": missing_reports,
            "duplicate_reports": duplicate_reports,
            "mismatched_reports": mismatched_reports,
            "malformed_artifacts": malformed_artifacts,
            "malformed_reports": malformed_reports,
            "unlinked_import_reports": unlinked_reports,
            "auto_verified_reports": auto_verified,
            "event_chain": chain,
            "jsonl_chain": "verified",
            "linked_artifact_reports": len(linked_artifact_ids),
            "errors": errors,
            "ok": (not missing_artifacts and not errors)}
