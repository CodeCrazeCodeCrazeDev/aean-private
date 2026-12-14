"""Metric registry + close (metrics-v1): preregistered metrics over
ledger evidence.

Per-venture registry (``data/ventures/<v>-metrics.json``): one entry
per preregistered experiment —

  {"id": "reply_rate", "proposal_id": "<event id>",
   "numerator":   {"field": "reply_class", "value": "human"},
   "denominator": {"field": "send_completed", "value": "sent"},
   "support_above": 0.30, "weaken_below": 0.05,
   "min_n": 10, "stop_after": "2026-12-15"}

``min_n`` is a registered minimum count, not a derived statistical-power
number. ``ops.metric_power``/``scripts/venture_metric_power_audit.py``
provide the read-only planning-precision screen; live preregistered values
are never rewritten by that audit.

Selectors match *evidence* events only (the denominator for outreach
is send evidence synced from executed receipts — dry-run sends are
value "dry_run" and never count). ``compute`` returns the value, the
Wilson-95% interval and an underpowered flag. ``close_if_due``
proposes the close and calls ``VentureWorkspace.record_result`` —
which itself refuses without a prior approving review and a missing
result, so the registry can never write around the operator.

A null denominator is legal: E-4 (signup rate) has no visit
denominator on the Netlify free tier — compute reports the numerator
count with ``denominator_missing`` so the caveat is structural, not
an afterthought. Evidence carrying a ``supersedes`` field is the
append-only correction mechanism: the referenced earlier evidence id is
excluded from selector counting, so corrected coding does not double
count a contact.

``compute(..., as_of=...)`` censors evidence rows by their ``known_at``
date (falling back to ledger append time only when ``known_at`` is
absent). This prevents a backdated close from silently counting evidence
that was not yet known at the stated measurement date. It is not a full
historical reconstruction of proposal/review lifecycle state, and the
close-time cutoff is not a reinterpretation of a proposal stop rule.
Send evidence uses the kernel receipt completion date as ``observed_at``
when available and records that provenance in ``observed_time_basis``.
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import date as _date
from datetime import datetime as _datetime
from datetime import timezone as _timezone


def load_registry(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        specs = json.load(f)
    for s in specs:
        for key in ("id", "proposal_id", "numerator"):
            if key not in s:
                raise ValueError(f"registry entry missing {key}: {s}")
        if s.get("denominator") is None and not str(
                s.get("denominator_caveat") or "").strip():
            raise ValueError(
                f"registry entry has no denominator and no caveat: {s}")
        if s.get("stop_after") is not None:
            _parse_iso_day(s["stop_after"], "stop_after")
    return specs


def _event_fields(event: dict) -> dict:
    fields = event.get("fields")
    return fields if isinstance(fields, dict) else {}


def match(event: dict, sel: dict | None) -> bool:
    if not isinstance(sel, dict):
        return False
    if event.get("kind") != sel.get("kind", "evidence"):
        return False
    if "ids" in sel and event.get("id") not in sel["ids"]:
        return False
    if "source_re" in sel and not re.search(
            sel["source_re"], event.get("source_id") or ""):
        return False
    if "field" in sel:
        fv = _event_fields(event).get(sel["field"])
        if not isinstance(fv, dict):
            return False
        if "value" in sel and fv.get("value") != sel["value"]:
            return False
    return True


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def _parse_iso_day(value, label: str):
    if not isinstance(value, str):
        raise ValueError(f"invalid {label} ISO date")
    try:
        return _date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid {label} ISO date") from exc


def _event_known_day(event: dict):
    if "known_at" in event:
        stamp = event.get("known_at")
        if not isinstance(stamp, str):
            return None
    else:
        created = event.get("created_at")
        stamp = created[:10] if isinstance(created, str) else ""
    try:
        return _date.fromisoformat(stamp)
    except ValueError:
        return None


def events_known_by(events: list[dict],
                    as_of: str) -> tuple[list[dict], int]:
    """Return events with evidence censored to knowledge available by as_of.

    This is an evidence-censoring view, not a full reconstruction of the
    lifecycle state at a historical date: non-evidence rows pass through
    unchanged. Evidence with missing or malformed knowledge provenance is
    excluded rather than optimistically counted.
    """
    cutoff = _parse_iso_day(as_of, "as_of")
    visible = []
    censored = 0
    for event in events:
        if event.get("kind") != "evidence":
            visible.append(event)
            continue
        known_day = _event_known_day(event)
        if known_day is not None and known_day <= cutoff:
            visible.append(event)
        else:
            censored += 1
    return visible, censored


def superseded_ids(events: list[dict]) -> set:
    out = set()
    for event in events:
        if event.get("kind") != "evidence":
            continue
        sup = _event_fields(event).get("supersedes")
        if isinstance(sup, dict) and isinstance(sup.get("value"), str):
            out.add(sup["value"])
    return out


def compute(events: list[dict], spec: dict,
            as_of: str | None = None) -> dict:
    censored_count = 0
    if as_of is not None:
        events, censored_count = events_known_by(events, as_of)
    superseded = superseded_ids(events)
    ev = [e for e in events if e.get("kind") == "evidence"
          and isinstance(e.get("id"), str) and e.get("id")
          and e.get("id") not in superseded]
    denom_sel = spec.get("denominator")
    denom_events = ([e for e in ev if match(e, denom_sel)]
                    if denom_sel is not None else [])
    n = len(denom_events) if denom_sel is not None else None
    num_matches = [e for e in ev if match(e, spec["numerator"])]
    orphaned = []
    join_on = spec.get("join_on")
    if join_on and denom_sel is not None:
        den_keys = {_event_fields(e).get(join_on, {}).get("value")
                    for e in denom_events
                    if isinstance(_event_fields(e).get(join_on), dict)}
        joined = []
        for e in num_matches:
            field = _event_fields(e).get(join_on)
            key = field.get("value") if isinstance(field, dict) else None
            (joined if key is not None and key in den_keys
             else orphaned).append(e)
        num_matches = joined
    k = len(num_matches)
    lo, hi = wilson(k, n) if n else (None, None)
    out = {"id": spec["id"], "proposal_id": spec["proposal_id"],
           "k": k, "n": n, "value": (k / n if n else None),
           "wilson_lo": lo, "wilson_hi": hi,
           "min_n": spec.get("min_n", 0),
           "underpowered": (n is not None
                            and n < spec.get("min_n", 0)),
           "denominator_missing": denom_sel is None,
           "matched_evidence": [e["id"] for e in num_matches],
           "orphaned_numerator": [e["id"] for e in orphaned]}
    if as_of is not None:
        out["evidence_as_of"] = as_of
        out["censored_ledger_evidence_count"] = censored_count
        out["evidence_censoring_scope"] = (
            "evidence_rows_only_not_lifecycle_reconstruction")
    return out


def due(spec: dict, comp: dict, today: str) -> bool:
    """A metric may close once it reaches the registered minimum count or
    its stop date passed. ``min_n`` is not derived power; the name is kept
    only for backward-compatible registry semantics."""
    if comp["n"] is not None and comp["n"] >= spec.get("min_n", 0):
        return True
    stop = spec.get("stop_after")
    return bool(stop and today >= stop)


def close_if_due(ws, spec: dict, comp: dict, observed_at: str,
                 known_at: str) -> dict:
    """Propose + record a close via the workspace guards. Returns a
    status dict; 'blocked' means the ledger refused (e.g. proposal
    not yet operator-reviewed) — that refusal is the design."""
    if any(e.get("kind") == "result"
           and e.get("proposal_id") == spec["proposal_id"]
           for e in ws.events):
        return {"status": "closed", "already": True}
    if not due(spec, comp, observed_at):
        return {"status": "not_due", "n": comp["n"],
                "min_n": spec.get("min_n"),
                "stop_after": spec.get("stop_after")}
    if comp["value"] is None:
        return {"status": "blocked",
                "reason": "no denominator — count only, not a rate"}
    return record_close(
        ws, spec["proposal_id"], comp["value"],
        source_id=(f"metric-close:{spec['id']} "
                   f"{comp['k']}/{comp['n']} wilson "
                   f"[{comp['wilson_lo']:.3f},{comp['wilson_hi']:.3f}] "
                   f"evidence {','.join(comp['matched_evidence'][:8])}"),
        observed_at=observed_at, known_at=known_at)


def record_close(ws, proposal_id: str, value: float, source_id: str,
                 observed_at: str, known_at: str) -> dict:
    try:
        ev = ws.record_result(proposal_id, value, source_id=source_id,
                              observed_at=observed_at,
                              known_at=known_at)
        return {"status": "closed", "result_id": ev["id"],
                "value": value}
    except (ValueError, PermissionError) as e:
        return {"status": "blocked", "reason": str(e)}


def sync_send_evidence(ws, op, principal_id=None) -> int:
    """Executed email_send receipts -> ledger evidence, idempotent by
    source_id. The receipt's status becomes the field value:
    'sent' / 'dry_run' / 'unknown' — only 'sent' feeds rate
    denominators, so a dry run can never inflate a metric. Automated
    mailbox self-test receipts are operational evidence and stay out of
    the customer-validation ledger entirely."""
    ledger_sources = {e.get("source_id") for e in ws.events
                      if e.get("kind") == "evidence"}
    venture = op.db.execute(
        "SELECT id FROM ventures WHERE name=?",
        (ws.venture_id,)).fetchone()
    if venture is None:
        return 0
    op.require_tenant_read(venture["id"], principal_id, "process")
    rows = op.db.execute(
        "SELECT p.id AS item_id, p.payload_json, tr.id AS receipt_id, "
        "tr.started_at, tr.completed_at, tr.result_json "
        "FROM pending_items p JOIN tool_receipts tr "
        "ON tr.id=p.receipt_id WHERE p.kind='email_send' "
        "AND p.status='executed' AND p.venture_id=? "
        "AND tr.venture_id=p.venture_id ORDER BY tr.id",
        (venture["id"],)).fetchall()
    added = 0
    for r in rows:
        src = f"kernel-receipt:{r['receipt_id']}"
        if src in ledger_sources:
            continue
        payload = json.loads(r["payload_json"])
        if (payload.get("auto_submitted")
                or str(payload.get("template_id") or "").startswith(
                    "mailbox-self-test-")):
            continue
        alias = payload.get("to_alias", "unknown")
        val = "sent"
        if r["result_json"]:
            try:
                res = json.loads(r["result_json"])
                if res.get("dry_run"):
                    val = "dry_run"
                elif res.get("status") == "unknown":
                    val = "unknown"
            except json.JSONDecodeError:
                pass
        from .inbound import today
        sync_day = today()
        observed_day = None
        time_basis = None
        time_basis_kind = "observed"
        invalid_timestamp = False
        for column in ("completed_at", "started_at"):
            raw_stamp = r[column]
            try:
                stamp = float(raw_stamp)
            except (TypeError, ValueError):
                if raw_stamp is not None:
                    invalid_timestamp = True
                continue
            if not math.isfinite(stamp) or stamp <= 0:
                invalid_timestamp = True
                continue
            try:
                candidate_day = _datetime.fromtimestamp(
                    stamp, tz=_timezone.utc).date().isoformat()
            except (OverflowError, OSError, ValueError):
                invalid_timestamp = True
                continue
            if candidate_day > sync_day:
                invalid_timestamp = True
                continue
            observed_day = candidate_day
            time_basis = f"tool_receipt_{column}"
            break
        if observed_day is None:
            observed_day = sync_day
            time_basis = ("sync_date_fallback_invalid_receipt_timestamp"
                          if invalid_timestamp else
                          "sync_date_fallback_missing_receipt_timestamp")
            time_basis_kind = "inferred"
        ws.add_evidence(
            f"Approved send to {alias} recorded ({val})",
            src, observed_day, sync_day, basis="observed",
            fields={"send_completed": {
                "value": val, "basis": "observed",
                "known_at": sync_day, "source_id": src},
                "to_alias": {
                "value": alias, "basis": "observed",
                "known_at": sync_day, "source_id": src},
                "observed_time_basis": {
                "value": time_basis, "basis": time_basis_kind,
                "known_at": sync_day, "source_id": src}})
        added += 1
    return added
