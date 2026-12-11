"""venture-viability-v1 — read-only venture stage evaluator.

Places each venture on the self-sustaining ladder using ONLY recorded
receipts — ledger events, kernel commercial/tool/llm records.
No estimates, no simulated basis.

Stages (cumulative; each needs the evidence listed):
  0 no_evidence        — nothing recorded
  1 problem_identified — >=1 observed/reported evidence event
  2 hypothesis_tested  — >=1 proposal with an approved review
  3 outcome_measured   — >=1 proposal with result/outcomes event
  4 paid_validation    — >=1 recorded customer payment
  5 cash_flow_positive — recorded revenue > recorded cost
  6 self_funding       — net positive AND >=2 recorded payments
                         (repeat revenue is the sustainability signal)

``evaluate`` returns the furthest stage reached, per-stage evidence
counts, and the specific gaps blocking the next stage — the honest
answer to "where is this venture on the path to self-sustaining?"
Read-only; mutates nothing.
"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from . import ledger_read

PROTOCOL = "venture-viability-v1"

STAGES = ["no_evidence", "problem_identified", "hypothesis_tested",
          "outcome_measured", "paid_validation",
          "cash_flow_positive", "self_funding"]


def _ledger_view(path: Path) -> ledger_read.LedgerView:
    return ledger_read.load(str(path))


def _ledger_events(view: ledger_read.LedgerView,
                   as_of: str | None = None) -> list[dict]:
    if not view.ok:
        return []
    out = []
    for e in view.events:
        if as_of is not None:
            # day granularity: an event counts toward as_of only
            # when its recorded date is not after the cutoff;
            # undated events cannot be placed and are excluded
            d = str(e.get("created_at") or "")[:10]
            if not d or d > as_of:
                continue
        out.append(e)
    return out


def _ledger_report(view: ledger_read.LedgerView) -> dict:
    return {"ok": view.ok,
            "chain_ok": view.chain["ok"],
            "semantic_ok": view.semantic_verified,
            "verification_error": view.verification_error,
            "warnings": view.warnings,
            "events": len(view.events)}


def _as_of_epoch(as_of: str) -> float:
    """Exclusive upper bound (epoch) covering the whole as_of day,
    UTC — matches the day granularity of ledger created_at dates."""
    d = date.fromisoformat(str(as_of)[:10])
    return datetime(d.year, d.month, d.day,
                    tzinfo=timezone.utc).timestamp() + 86400


def _kernel_finance(db, venture: str,
                    as_of_ts: float | None = None) -> dict:
    """Recorded revenue/cost for one venture from kernel tables.
    Accepts a path (opened mode=ro) or an open connection.
    as_of_ts (exclusive epoch bound) time-slices finance rows so a
    historical stage cannot see payments/costs recorded later;
    rows without a usable timestamp are excluded under as_of."""
    con = db
    close = False
    if isinstance(db, (str, Path)):
        con = sqlite3.connect(
            f"file:{Path(db).as_posix()}?mode=ro", uri=True)
        close = True
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        vrow = con.execute(
            "SELECT id FROM ventures WHERE name=?", (venture,)).fetchone()
        vid = vrow[0] if vrow else None
        revenue_minor, payments, refunds = 0, 0, 0
        pay_args: list = []
        pay_clause = ""
        if as_of_ts is not None:
            pay_clause = " AND created_at<?"
            pay_args = [as_of_ts]
        if vid is not None and "commercial_events" in tables:
            for row in con.execute(
                    "SELECT kind,payload FROM commercial_events "
                    "WHERE venture_id=? AND kind IN ('payment','refund')"
                    + pay_clause,
                    [vid, *pay_args]):
                try:
                    p = json.loads(row[1])
                except (TypeError, json.JSONDecodeError, IndexError):
                    continue
                amt = p.get("amount_minor", 0)
                if not isinstance(amt, (int, float)) \
                        or isinstance(amt, bool) \
                        or not math.isfinite(amt):
                    continue
                if row[0] == "refund":
                    revenue_minor -= int(amt)
                    refunds += 1
                else:
                    revenue_minor += int(amt)
                    payments += 1
        cost_usd = 0.0
        if vid is not None and "tool_receipts" in tables:
            args: list = [vid]
            clause = ""
            if as_of_ts is not None:
                clause = (" AND COALESCE(completed_at,started_at)<?")
                args.append(as_of_ts)
            r = con.execute(
                "SELECT COALESCE(SUM(actual_cost),0) FROM "
                "tool_receipts WHERE venture_id=?" + clause, args)
            cost_usd += float(r.fetchone()[0] or 0.0)
        if vid is not None and "llm_calls" in tables:
            args = [vid]
            clause = ""
            if as_of_ts is not None:
                clause = " AND created_at<?"
                args.append(as_of_ts)
            r = con.execute(
                "SELECT COALESCE(SUM(cost_usd),0) FROM llm_calls "
                "WHERE venture_id=?" + clause, args)
            cost_usd += float(r.fetchone()[0] or 0.0)
        return {"revenue_minor": revenue_minor, "payments": payments,
                "refunds": refunds, "cost_usd": round(cost_usd, 4),
                "net_minor": revenue_minor
                - int(round(cost_usd * 100))}
    finally:
        if close:
            con.close()


def evaluate(ventures_dir: str | Path, venture: str,
             kernel_db=None, as_of: str | None = None) -> dict:
    """Evaluate one venture's position on the viability ladder.
    as_of (YYYY-MM-DD) reconstructs the stage from receipts knowable
    on that date — ledger events by created_at, kernel finance rows
    by timestamp; day granularity, UTC."""
    if not ledger_read.VID_RE.match(venture or ""):
        return {
            "protocol_id": PROTOCOL,
            "venture": venture,
            "stage": STAGES[0],
            "stage_index": 0,
            "next_stage": STAGES[1],
            "blocking_gap": f"invalid venture id: {venture!r}",
            "trusted": False,
            "ledger": {"path": None, "ok": False,
                       "verification_error":
                           f"invalid venture id: {venture!r}"},
            "evidence": {"evidence_records": 0, "proposals": 0,
                         "approved_proposals": 0,
                         "measured_proposals": 0,
                         "payments_recorded": 0, "refunds_recorded": 0,
                         "revenue_minor": 0, "cost_usd": 0.0,
                         "net_minor": 0},
            "mutates": False,
            "basis": "trusted recorded receipts only — simulated/draft "
                     "and untrusted ledger rows excluded",
        }
    view = _ledger_view(Path(ventures_dir) / f"{venture}.jsonl")
    events = _ledger_events(view, as_of=as_of)

    evidence = [e for e in events if e.get("kind") == "evidence"
                and e.get("basis") in ("observed", "reported_by_source")]
    proposals = {e.get("id") for e in events
                 if e.get("kind") == "proposal"
                 and e.get("id") is not None}
    approved = {e.get("proposal_id") for e in events
                if e.get("kind") == "review" and e.get("approved")
                and e.get("proposal_id") is not None}
    measured = {e.get("proposal_id") for e in events
                if e.get("kind") in ("result", "outcomes")
                and e.get("proposal_id") is not None}

    fin = (_kernel_finance(kernel_db, venture,
                           as_of_ts=(_as_of_epoch(as_of)
                                     if as_of else None))
           if kernel_db else
           {"revenue_minor": 0, "payments": 0, "refunds": 0,
            "cost_usd": 0.0, "net_minor": 0})

    counts = {
        "evidence_records": len(evidence),
        "proposals": len(proposals),
        "approved_proposals": len(approved & proposals),
        "measured_proposals": len(measured & proposals),
        "payments_recorded": fin["payments"],
        "refunds_recorded": fin["refunds"],
        "revenue_minor": fin["revenue_minor"],
        "cost_usd": fin["cost_usd"],
        "net_minor": fin["net_minor"],
    }

    # cumulative stage determination
    stage = 0
    if counts["evidence_records"] > 0:
        stage = 1
    if counts["approved_proposals"] > 0:
        stage = 2
    if counts["measured_proposals"] > 0:
        stage = 3
    if counts["payments_recorded"] > 0:
        stage = 4
    if fin["net_minor"] > 0:
        stage = 5
    if fin["net_minor"] > 0 and fin["payments"] >= 2:
        stage = 6

    gap_for_next = {
        0: "no observed/reported evidence recorded",
        1: "no approved (reviewed) proposal",
        2: "no proposal has a recorded result/outcome",
        3: "no recorded customer payment",
        4: "recorded costs meet or exceed revenue",
        5: "needs >=2 recorded payments for repeat-revenue signal",
    }
    next_stage = STAGES[stage + 1] if stage + 1 < len(STAGES) else None
    return {
        "protocol_id": PROTOCOL,
        "venture": venture,
        "stage": STAGES[stage],
        "stage_index": stage,
        "next_stage": next_stage,
        "blocking_gap": gap_for_next.get(stage) if next_stage else None,
        "trusted": view.ok,
        "ledger": _ledger_report(view),
        "evidence": counts,
        "mutates": False,
        "basis": "trusted recorded receipts only — simulated/draft and "
                 "untrusted ledger rows excluded",
    }


def trend(ventures_dir: str | Path, venture: str,
          kernel_db=None) -> dict:
    """Stage-transition history: evaluate the ladder as-of each
    distinct ledger event date and keep only the dates where the
    stage actually changed — the venture's measured climb toward
    self-funding. Finance stages are time-sliced by kernel
    timestamps, so paid/cash stages appear at their real dates.
    Read-only."""
    if not ledger_read.VID_RE.match(venture or ""):
        return {"protocol_id": PROTOCOL, "venture": venture,
                "transitions": [{"as_of": "now", "stage": STAGES[0],
                                 "stage_index": 0}],
                "trusted": False,
                "ledger": {"path": None, "ok": False,
                           "verification_error":
                               f"invalid venture id: {venture!r}"},
                "mutates": False,
                "basis": "as-of reconstruction from trusted recorded "
                         "receipts only — day granularity, UTC; 'now' "
                         "marks the current evaluation, not a "
                         "reconstructed date"}
    view = _ledger_view(Path(ventures_dir) / f"{venture}.jsonl")
    days = sorted({
        str(e.get("created_at") or "")[:10]
        for e in _ledger_events(view)
        if str(e.get("created_at") or "")[:10]})
    transitions = []
    prev = None
    for d in days:
        ev = evaluate(ventures_dir, venture, kernel_db=kernel_db,
                      as_of=d)
        if ev["stage_index"] != prev:
            transitions.append({"as_of": d, "stage": ev["stage"],
                                "stage_index": ev["stage_index"]})
            prev = ev["stage_index"]
    # finance-only movement (e.g. a recorded payment with no new
    # ledger event) has no ledger date to sample — surface it at the
    # current evaluation, labeled "now": the stage is known today,
    # the exact transition date is not reconstructed
    cur = evaluate(ventures_dir, venture, kernel_db=kernel_db)
    if not transitions or cur["stage_index"] != \
            transitions[-1]["stage_index"]:
        transitions.append({"as_of": "now", "stage": cur["stage"],
                            "stage_index": cur["stage_index"]})
    return {"protocol_id": PROTOCOL, "venture": venture,
            "transitions": transitions,
            "trusted": view.ok,
            "ledger": _ledger_report(view),
            "mutates": False,
            "basis": "as-of reconstruction from trusted recorded receipts "
                     "only — day granularity, UTC; 'now' marks the "
                     "current evaluation, not a reconstructed date"}
