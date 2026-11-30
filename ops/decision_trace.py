"""decision-trace-v1 — read-only end-to-end decision trace projection.

Closes the visibility half of the architecture gap "no universal
correlation id spans cognition, approval, provider receipt and delayed
outcome across stores" (audit/full_system_architecture_v1.json,
cross-cutting control end_to_end_decision_trace). It does NOT close the
write side: no migration, no backfill, no inference of links that are
not explicitly recorded.

Canonical trace root
--------------------
A decision trace is rooted at a venture-ledger ``proposal`` event. The
``trace_id`` IS the proposal's event id — already a content hash of the
hash-chained ledger, so no new id namespace, no allocation authority
and no migration is needed. Any record that wants to join the trace
carries the key explicitly:

  * kernel approval items: ``payload["trace_id"]`` (or legacy
    ``payload["proposal_id"]``) equal to the root event id;
  * ledger events: ``proposal_id`` (review / result / outcomes /
    artifact / reopen), as before.

Canonical stages (spine order):
    proposal -> review -> approval_request -> operator_decision
        -> execution -> receipt -> outcome

Records without an explicit key are reported as ``unlinked`` — never
guessed into a trace. Kernel rows whose key names a proposal no ledger
contains are ``orphan_approvals`` (visible, not an error: ledgers may
live outside the scanned directory). Ordering violations (outcome
dated before its proposal) are counted, not credited.

This module NEVER writes. Ledgers are read as text; the kernel is
opened through a SQLite read-only URI and Approvals/Operator are not
constructed.
"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping

PROTOCOL = "decision-trace-v1"

STAGES = (
    "proposal", "review", "approval_request", "operator_decision",
    "execution", "receipt", "outcome",
)

DECIDED_STATUSES = {"approved", "rejected", "executed", "failed"}
EXECUTED_STATUSES = {"executed", "failed"}
SIMULATED_BASES = {"simulated", "counterfactual"}


def trace_id_for_proposal(proposal_event: Mapping[str, Any]) -> str:
    """The trace id of a proposal event is its ledger event id."""
    tid = proposal_event.get("id")
    if not isinstance(tid, str) or not tid:
        raise ValueError("proposal event has no id — cannot root a trace")
    return tid


def trace_key(payload: Mapping[str, Any]) -> str | None:
    """Explicit trace key carried by a record, or None. Never inferred."""
    if not isinstance(payload, Mapping):
        return None
    for key in ("trace_id", "proposal_id"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def attach_trace_id(payload: Mapping[str, Any], proposal_id: str) -> dict:
    """Return a copy of payload carrying the explicit trace key.

    Writers (queue_approval, marketplace bridge, future cognition)
    adopt the seam by embedding the key at request time — the payload
    hash binding then covers the linkage exactly as it covers every
    other payload field. Refuses conflicting keys rather than
    overwriting them: one payload, one trace.
    """
    if not isinstance(proposal_id, str) or not proposal_id:
        raise ValueError("proposal_id is required to attach a trace")
    existing = trace_key(payload)
    if existing is not None and existing != proposal_id:
        raise ValueError(
            f"payload already carries trace key {existing!r}; "
            "refusing to rebind a trace")
    out = dict(payload)
    out["trace_id"] = proposal_id
    return out


def executive_proposal_binding(decision: Mapping[str, Any]) -> dict:
    """Derive draft provenance from an Executive result before trace linking.

    An operator must still review any later approval. This record only
    lets the checkpoint reconcile the chosen action and payload.
    """
    from .approvals import EXECUTE_KINDS, payload_hash

    stages = decision.get("stages", [])
    challenges = [stage for stage in stages if stage.get("stage") == "candidate_challenge"]
    selected = [stage for stage in stages if stage.get("stage") == "decide"]
    if (decision.get("action_authorized") is not False or len(challenges) != 1
            or len(selected) != 1 or challenges[0].get("survives") is not True):
        raise ValueError("successful advisory candidate challenge required")

    candidate = challenges[0].get("candidate", {})
    chosen = {key: value for key, value in selected[0].items()
              if key not in {"stage", "ranked", "rejected_candidates"}}
    action = candidate.get("action")
    payload = candidate.get("payload")
    if (candidate != chosen or not isinstance(action, str)
            or action not in EXECUTE_KINDS or decision.get("verdict") != action
            or not isinstance(payload, dict) or {"trace_id", "proposal_id"} & payload.keys()):
        raise ValueError("challenged candidate must match the selected action before trace binding")
    return {"version": 1, "action": action, "payload_sha256": payload_hash(payload)}


def _day(value: Any) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def _events(path: Path) -> list[dict]:
    out = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def _load_kernel(kernel_db: Path) -> list[dict]:
    uri = f"file:{kernel_db.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, venture_id, kind, status, payload_json,"
            " receipt_id, created_at, decided_at, decided_by"
            " FROM pending_items ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        rows = []
    receipts: dict[int, dict] = {}
    try:
        for row in conn.execute(
                "SELECT id, tool, status, completed_at"
                " FROM tool_receipts").fetchall():
            receipts[row["id"]] = dict(row)
    except sqlite3.OperationalError:
        pass
    conn.close()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item.pop("payload_json") or "{}")
        except json.JSONDecodeError:
            item["payload"] = {}
        rcpt = receipts.get(item.get("receipt_id") or -1)
        item["receipt"] = rcpt
        items.append(item)
    return items


def collect(ventures_dir: str | Path,
            kernel_db: str | Path | None = None) -> dict:
    """Build the read-only trace projection over ledgers + kernel."""
    root = Path(ventures_dir)
    kernel_items: list[dict] = []
    if kernel_db is not None and Path(kernel_db).exists():
        kernel_items = _load_kernel(Path(kernel_db))

    # index kernel approvals by their explicit trace key
    keyed: dict[str, list[dict]] = {}
    unlinked_items: list[dict] = []
    for item in kernel_items:
        key = trace_key(item["payload"])
        if key is None:
            unlinked_items.append(item)
        else:
            keyed.setdefault(key, []).append(item)

    ventures: dict[str, dict] = {}
    known_trace_ids: set[str] = set()
    totals = {stage: 0 for stage in STAGES}
    totals["proposals"] = 0
    gap_counts = {
        "no_review": 0, "no_approval_link": 0, "no_operator_decision": 0,
        "no_execution": 0, "no_receipt": 0, "no_outcome": 0,
        "ordering_violation": 0,
    }

    for path in sorted(root.glob("*.jsonl")):
        events = _events(path)
        traces = []
        for event in events:
            if event.get("kind") != "proposal":
                continue
            tid = trace_id_for_proposal(event)
            known_trace_ids.add(tid)
            simulated = event.get("basis") in SIMULATED_BASES

            reviews = [e for e in events
                       if e.get("kind") == "review"
                       and e.get("proposal_id") == tid]
            outcomes = [e for e in events
                        if e.get("kind") in ("result", "outcomes")
                        and e.get("proposal_id") == tid]

            ordering_violation = False
            proposal_day = _day(event.get("created_at"))
            if proposal_day is not None:
                for outcome in outcomes:
                    outcome_day = (_day(outcome.get("known_at"))
                                   or _day(outcome.get("observed_at"))
                                   or _day(outcome.get("created_at")))
                    if outcome_day is not None and outcome_day < proposal_day:
                        ordering_violation = True

            approvals = keyed.get(tid, [])
            decided = [a for a in approvals
                       if a.get("status") in DECIDED_STATUSES]
            executed = [a for a in approvals
                        if a.get("status") in EXECUTED_STATUSES]
            receipts = [a for a in executed if a.get("receipt")]

            stages = {
                "proposal": {"present": True, "event_id": tid},
                "review": {"present": bool(reviews),
                           "count": len(reviews)},
                "approval_request": {"present": bool(approvals),
                                     "count": len(approvals),
                                     "link": "explicit_trace_key"
                                     if approvals else "none"},
                "operator_decision": {"present": bool(decided),
                                      "count": len(decided)},
                "execution": {"present": bool(executed),
                              "count": len(executed)},
                "receipt": {"present": bool(receipts),
                            "count": len(receipts)},
                "outcome": {"present": bool(outcomes)
                            and not ordering_violation,
                            "count": len(outcomes)},
            }
            gaps = []
            if not reviews:
                gaps.append("no_review")
            if not approvals:
                gaps.append("no_approval_link")
            elif not decided:
                gaps.append("no_operator_decision")
            if approvals and not executed:
                gaps.append("no_execution")
            if executed and not receipts:
                gaps.append("no_receipt")
            if ordering_violation:
                gaps.append("ordering_violation")
            elif not outcomes:
                gaps.append("no_outcome")

            for stage in STAGES:
                if stages[stage]["present"]:
                    totals[stage] += 1
            totals["proposals"] += 1
            for gap in gaps:
                gap_counts[gap] += 1

            traces.append({
                "trace_id": tid,
                "simulated_basis": simulated,
                "metric": event.get("metric"),
                "hypothesis": (event.get("hypothesis") or "")[:120],
                "stages": stages,
                "gaps": gaps,
                "reopened": any(
                    e.get("kind") == "reopen"
                    and e.get("proposal_id") == tid for e in events),
            })

        if traces:
            reached = {stage: sum(1 for t in traces
                                  if t["stages"][stage]["present"])
                       for stage in STAGES}
            ventures[path.stem] = {
                "proposals": len(traces),
                "traces": traces,
                "coverage": {stage: reached[stage] / len(traces)
                             for stage in STAGES},
            }

    orphan_approvals = [
        {"id": item["id"], "kind": item["kind"],
         "trace_key": trace_key(item["payload"])}
        for key, items in keyed.items()
        if key not in known_trace_ids
        for item in items
    ]

    return {
        "protocol": PROTOCOL,
        "mutates": False,
        "authorizes": False,
        "ventures_dir": str(root),
        "kernel_db": str(kernel_db) if kernel_db else None,
        "ventures": ventures,
        "kernel": {
            "approvals_total": len(kernel_items),
            "linked": sum(len(v) for k, v in keyed.items()
                          if k in known_trace_ids),
            "unlinked": len(unlinked_items),
            "orphan_approvals": orphan_approvals,
        },
        "totals": totals,
        "gap_counts": gap_counts,
        "trace_root": "venture-ledger proposal event id (content hash)",
        "link_rule": "explicit trace_id/proposal_id only — never inferred",
    }


def render(report: Mapping[str, Any]) -> str:
    lines = [
        f"decision-trace-v1 — ventures: {len(report['ventures'])}, "
        f"proposals: {report['totals']['proposals']}, "
        f"kernel approvals: {report['kernel']['approvals_total']} "
        f"(linked {report['kernel']['linked']}, "
        f"unlinked {report['kernel']['unlinked']}, "
        f"orphan {len(report['kernel']['orphan_approvals'])})",
    ]
    for name, venture in sorted(report["ventures"].items()):
        cov = venture["coverage"]
        lines.append(
            f"  {name}: {venture['proposals']} proposals — "
            + " ".join(f"{stage} {cov[stage]:.0%}" for stage in STAGES))
        for trace in venture["traces"]:
            gaps = ",".join(trace["gaps"]) or "complete-chain-so-far"
            lines.append(f"    {trace['trace_id'][:12]} {gaps}")
    return "\n".join(lines)


def resume_checkpoint(ventures_dir: str | Path, kernel_db: str | Path,
                      venture: str, proposal_id: str) -> dict:
    """Replay one proposal's operator checkpoint from its durable records."""
    from contextlib import closing
    from datetime import timezone

    from .approvals import payload_hash
    from .ledger_read import load_venture

    report = {"protocol": "ucr-proposal-resume-v1", "venture": venture,
              "proposal_id": proposal_id, "mutates": False,
              "authorizes": False, "references": {}}

    def checkpoint(state: str) -> dict:
        return {**report, "state": state}

    try:
        ledger = load_venture(str(ventures_dir), venture)
    except (OSError, ValueError, TypeError, AttributeError):
        return checkpoint("ledger_unavailable_or_invalid")
    if not ledger.ok or ledger.venture_id != venture:
        return checkpoint("ledger_unavailable_or_invalid")

    indexed = {event["id"]: (index, event)
               for index, event in enumerate(ledger.events)}
    if proposal_id not in indexed or indexed[proposal_id][1]["kind"] != "proposal":
        return checkpoint("proposal_missing")
    position, proposal = indexed[proposal_id]
    report["references"]["proposal"] = proposal_id
    evidence_ids = proposal.get("evidence_ids")
    if not isinstance(evidence_ids, list) or not all(
            isinstance(key, str) for key in evidence_ids):
        return checkpoint("evidence_missing")
    premises = [indexed.get(key) for key in evidence_ids]
    if (not premises or any(
            entry is None or entry[0] >= position or entry[1]["kind"] != "evidence"
            for entry in premises)):
        return checkpoint("evidence_missing")
    if not any(entry[1].get("basis") in ("observed", "reported_by_source")
               for entry in premises):
        return checkpoint("evidence_missing")
    report["references"]["evidence"] = [entry[1]["id"] for entry in premises]

    later = ledger.events[position + 1:]
    if any(e["kind"] == "correction"
           and e.get("evidence_id") in report["references"]["evidence"] for e in later):
        return checkpoint("evidence_requires_review")
    linked = [e for e in later if e.get("proposal_id") == proposal_id]
    reviews = [e for e in linked if e["kind"] == "review"]
    if not reviews:
        return checkpoint("awaiting_ledger_review")
    if len(reviews) != 1:
        return checkpoint("review_requires_reconciliation")
    review = reviews[0]
    report["references"]["review"] = review["id"]
    if review.get("approved") is not True:
        return checkpoint("review_rejected")

    try:
        uri = Path(kernel_db).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN")
            ventures = conn.execute("SELECT id FROM ventures WHERE name=?",
                                    (venture,)).fetchall()
            if len(ventures) != 1:
                return checkpoint("kernel_venture_unresolved")
            vid = ventures[0]["id"]
            approvals = [
                (row, payload) for row in conn.execute(
                    "SELECT * FROM pending_items WHERE venture_id=? ORDER BY id", (vid,))
                if isinstance(payload := json.loads(row["payload_json"]), dict)
                and trace_key(payload) == proposal_id
            ]
            if not approvals:
                return checkpoint("awaiting_approval_request")
            if len(approvals) != 1:
                return checkpoint("approval_requires_reconciliation")
            item, payload = approvals[0]
            report["references"]["approval"] = item["id"]
            if payload_hash(payload) != item["payload_hash"]:
                return checkpoint("approval_requires_reconciliation")
            provenance = proposal.get("provenance") or {}
            if "executive_binding" in provenance:
                binding = provenance["executive_binding"]
                body = {key: value for key, value in payload.items() if key != "trace_id"}
                expected = {"version": 1, "action": item["kind"],
                            "payload_sha256": payload_hash(body)}
                if binding != expected or payload.get("trace_id") != proposal_id:
                    return checkpoint("challenged_payload_requires_reconciliation")
                report["references"]["challenged_payload_sha256"] = expected["payload_sha256"]
            status = item["status"]
            if status in ("rejected", "expired"):
                return checkpoint("approval_" + status)
            if status == "pending":
                return checkpoint("awaiting_operator_decision")
            attempts = conn.execute(
                "SELECT t.id AS task_id,r.id AS receipt_id,r.status AS receipt_status "
                "FROM tasks t LEFT JOIN tool_receipts r "
                "ON r.task_id=t.id AND r.venture_id=t.venture_id "
                "WHERE t.venture_id=? AND t.kind=? "
                "AND CASE WHEN json_valid(t.payload) THEN json(t.payload) END=? "
                "ORDER BY t.id,r.id",
                (vid, f"approval:{item['kind']}",
                 json.dumps({"approval_id": item["id"]}, separators=(",", ":"))),
            ).fetchall()
            if status != "executed" or len(attempts) != 1:
                report["execution_attempts"] = [dict(row) for row in attempts]
                return checkpoint("execution_requires_reconciliation")

            receipt = conn.execute(
                "SELECT r.id, r.started_at, r.completed_at, r.result_json, t.payload "
                "FROM tool_receipts r "
                "JOIN tasks t ON t.id=r.task_id AND t.venture_id=r.venture_id "
                "WHERE r.id=? AND r.task_id=? AND r.venture_id=? "
                "AND r.tool=? AND r.idempotency_key=? "
                "AND r.status='completed' AND r.completed_at IS NOT NULL",
                (item["receipt_id"], item["task_id"], vid, item["kind"],
                 f"approval-{item['id']}")).fetchone()
            if not receipt or json.loads(receipt["payload"]) != {"approval_id": item["id"]}:
                return checkpoint("execution_requires_reconciliation")
            timestamps = (item["created_at"], item["decided_at"],
                          receipt["started_at"], receipt["completed_at"])
            if (item["decided_by"] != "operator"
                    or not all(type(value) in (int, float) and 0 < value < math.inf
                               for value in timestamps)
                    or not all(a <= b for a, b in zip(timestamps, timestamps[1:]))):
                report["execution_attempts"] = [dict(row) for row in attempts]
                return checkpoint("execution_requires_reconciliation")
            effect = json.loads(receipt["result_json"] or "null")
            if (not isinstance(effect, dict) or effect.get("status") != "completed"
                    or effect.get("dry_run", False) is not False):
                return checkpoint("execution_requires_reconciliation")
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return checkpoint("kernel_unavailable_or_invalid")

    report["references"]["receipt"] = receipt["id"]
    results = [e for e in linked if e["kind"] == "result"]
    if not results:
        return checkpoint("awaiting_outcome")
    if len(results) != 1:
        return checkpoint("outcome_requires_reconciliation")
    result = results[0]
    try:
        completed = datetime.fromtimestamp(receipt["completed_at"], timezone.utc)
        recorded = datetime.fromisoformat(result["created_at"])
        observed = date.fromisoformat(result["observed_at"])
        known = date.fromisoformat(result["known_at"])
        if recorded < completed or not completed.date() <= observed <= known <= recorded.date():
            return checkpoint("outcome_requires_reconciliation")
        if indexed[result["id"]][0] <= indexed[review["id"]][0]:
            return checkpoint("outcome_requires_reconciliation")
        metric = proposal["metric"]
        if (not isinstance(metric, str) or not metric or result.get("metric") != metric
                or result.get("basis") not in ("observed", "reported_by_source")
                or not isinstance(result.get("source_id"), str) or not result["source_id"]):
            return checkpoint("outcome_requires_reconciliation")
        measured, predicted = result["metric_value"], proposal["predicted_value"]
        if not all(type(value) in (int, float) and 0 <= value <= 1
                   for value in (measured, predicted)):
            return checkpoint("outcome_requires_reconciliation")
        error = round(measured - predicted, 6)
        if not math.isfinite(error):
            return checkpoint("outcome_requires_reconciliation")
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return checkpoint("outcome_requires_reconciliation")
    report["references"]["result"] = result["id"]
    report["prediction_error"] = error
    try:
        report["belief_update"] = _outcome_belief_update(
            ledger.events, position, proposal, result, known)
    except (KeyError, TypeError, ValueError, OverflowError):
        report["belief_update"] = {"status": "historical_evidence_requires_reconciliation"}
    return checkpoint("outcome_attributed")


def _outcome_belief_update(events, proposal_position, proposal, result, known):
    """Project one attributable empirical delta using the existing estimator."""
    from dataclasses import asdict

    from belief.summary import metric_stream, summarize

    metric = proposal["metric"]
    proposal_day = date.fromisoformat(proposal["created_at"][:10])
    corrected = {event.get("evidence_id") for event in events
                 if event.get("kind") == "correction"}
    historical = []
    for event in events[:proposal_position]:
        if event["kind"] != "evidence" or event["id"] in corrected:
            continue
        entry = event.get("fields", {}).get(metric)
        if not entry or entry.get("basis") not in ("observed", "reported_by_source"):
            continue
        observed_day = date.fromisoformat(event["observed_at"])
        known_day = date.fromisoformat(entry["known_at"])
        if not observed_day <= known_day <= proposal_day:
            continue
        value = entry["value"]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("historical metric must be finite")
        historical.append({**event, "fields": {metric: entry}})
    before = summarize(metric_stream(historical), today=known).get(metric)
    after = summarize(metric_stream([*historical, result]), today=known)[metric]
    return {"status": "projected", "metric": metric,
            "known_at": known.isoformat(), "result_id": result["id"],
            "before": asdict(before) if before is not None else None,
            "after": asdict(after)}
