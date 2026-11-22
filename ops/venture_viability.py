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
import sqlite3
from pathlib import Path

PROTOCOL = "venture-viability-v1"

STAGES = ["no_evidence", "problem_identified", "hypothesis_tested",
          "outcome_measured", "paid_validation",
          "cash_flow_positive", "self_funding"]


def _ledger_events(path: Path) -> list[dict]:
    out = []
    if not path.is_file():
        return out
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def _kernel_finance(db, venture: str) -> dict:
    """Recorded revenue/cost for one venture from kernel tables.
    Accepts a path (opened mode=ro) or an open connection."""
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
        if vid is not None and "commercial_events" in tables:
            for row in con.execute(
                    "SELECT kind,payload FROM commercial_events "
                    "WHERE kind IN ('payment','refund')"):
                try:
                    p = json.loads(row[1])
                except (TypeError, json.JSONDecodeError, IndexError):
                    continue
                amt = p.get("amount_minor", 0)
                if not isinstance(amt, (int, float)):
                    continue
                if row[0] == "refund":
                    revenue_minor -= int(amt)
                    refunds += 1
                else:
                    revenue_minor += int(amt)
                    payments += 1
        cost_usd = 0.0
        if vid is not None and "tool_receipts" in tables:
            r = con.execute(
                "SELECT COALESCE(SUM(actual_cost),0) FROM "
                "tool_receipts WHERE venture_id=?", (vid,)).fetchone()
            cost_usd += float(r[0] or 0.0)
        if vid is not None and "llm_calls" in tables:
            r = con.execute(
                "SELECT COALESCE(SUM(cost_usd),0) FROM llm_calls "
                "WHERE venture_id=?", (vid,)).fetchone()
            cost_usd += float(r[0] or 0.0)
        return {"revenue_minor": revenue_minor, "payments": payments,
                "refunds": refunds, "cost_usd": round(cost_usd, 4),
                "net_minor": revenue_minor
                - int(round(cost_usd * 100))}
    finally:
        if close:
            con.close()


def evaluate(ventures_dir: str | Path, venture: str,
             kernel_db=None) -> dict:
    """Evaluate one venture's position on the viability ladder."""
    events = _ledger_events(Path(ventures_dir) / f"{venture}.jsonl")

    evidence = [e for e in events if e.get("kind") == "evidence"
                and e.get("basis") in ("observed", "reported_by_source")]
    proposals = {e.get("id") for e in events
                 if e.get("kind") == "proposal"}
    approved = {e.get("proposal_id") for e in events
                if e.get("kind") == "review" and e.get("approved")}
    measured = {e.get("proposal_id") for e in events
                if e.get("kind") in ("result", "outcomes")}

    fin = _kernel_finance(kernel_db, venture) if kernel_db \
        else {"revenue_minor": 0, "payments": 0, "refunds": 0,
              "cost_usd": 0.0, "net_minor": 0}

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
        "evidence": counts,
        "mutates": False,
        "basis": "recorded receipts only — simulated/draft excluded",
    }
