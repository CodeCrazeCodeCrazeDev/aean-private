"""selection-closeout-v1 — pilot customer outcome + Directive-14 closeout.

Records the software-selection pilot's customer-facing outcome as
hash-chained kernel events and emits the continue/redesign/terminate
evaluation. Reads the software_selection_* tables; writes ONLY kernel
events. Never contacts the customer, purchases, provisions or moves
money — payment_executed/purchase_authorized stay structural False.
"""
from __future__ import annotations

import json
import math
import time
from typing import Any, Mapping

from .kernel import PermissionDenied

RESPONSES = ("accepted_recommendation", "rejected_recommendation",
             "purchased_independently", "no_response", "withdrew_consent")


def _slug(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value.strip()


def _case(op, venture_id: int, case_id: str):
    row = op.db.execute(
        "SELECT * FROM software_selection_cases WHERE case_id=? "
        "AND venture_id=?", (case_id, venture_id)).fetchone()
    if row is None:
        raise PermissionDenied("selection case is missing or foreign")
    return row


def _reviewed_result(op, venture_id: int, case_id: str, result_id: str):
    result = op.db.execute(
        "SELECT * FROM software_selection_results WHERE result_id=? "
        "AND case_id=? AND venture_id=?",
        (result_id, case_id, venture_id)).fetchone()
    if result is None:
        raise PermissionDenied("selection result is missing or foreign")
    review = op.db.execute(
        "SELECT * FROM software_selection_reviews WHERE result_id=? "
        "ORDER BY created_at DESC LIMIT 1", (result_id,)).fetchone()
    if review is None:
        raise ValueError("result has no human review")
    return result, review


def record_outcome(op, venture_id: int, case_id: str, *, result_id: str,
                   customer_response: str,
                   delivery_effort_minutes: float = 0,
                   delivery_cash_minor: int = 0,
                   currency: str = "KES", notes: str = "",
                   actor: str = "operator") -> dict:
    """Append one customer-outcome event for a reviewed selection case.

    Requires the result to be operator-reviewed AND approved
    (status='reviewed') — a rejected recommendation was never delivered
    to the customer, so no customer outcome can exist for it.
    """
    op.require(venture_id, "software:selection", 1, actor)
    case = _case(op, venture_id, case_id)
    result, _review = _reviewed_result(op, venture_id, case_id, result_id)
    if result["status"] != "reviewed":
        raise PermissionDenied(
            "only an approved (reviewed) recommendation can have a "
            "customer outcome")
    if customer_response not in RESPONSES:
        raise ValueError("unknown customer_response: " +
                         str(customer_response))
    effort = delivery_effort_minutes
    if isinstance(effort, bool) or not isinstance(effort, (int, float)) \
            or not math.isfinite(effort) or effort < 0:
        raise ValueError("delivery_effort_minutes must be finite >= 0")
    cash = delivery_cash_minor
    if isinstance(cash, bool) or not isinstance(cash, int) or cash < 0:
        raise ValueError("delivery_cash_minor must be an int >= 0")
    if not isinstance(currency, str) or len(currency) != 3 or \
            not currency.isalpha():
        raise ValueError("currency must be a three-letter code")
    if not isinstance(notes, str):
        raise ValueError("notes must be a string")
    with op._tx("selection_pilot_outcome", "selection_case", None, actor,
                case_id=case_id, venture_id=venture_id,
                result_id=result_id,
                customer_response=customer_response,
                delivery_effort_minutes=float(effort),
                delivery_cash_minor=cash, currency=currency,
                notes=notes):
        pass
    return {"recorded": True, "case_id": case_id,
            "customer_response": customer_response,
            "payment_executed": False, "purchase_authorized": False}


FOLLOWUP_DAYS = (14, 30)


def _outcome_events(op, venture_id: int, case_id: str) -> list[dict]:
    rows = op.db.execute(
        "SELECT data FROM events WHERE kind='selection_pilot_outcome' "
        "ORDER BY id").fetchall()
    out = []
    for row in rows:
        try:
            data = json.loads(row["data"])
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("case_id") == case_id and \
                data.get("venture_id") == venture_id:
            out.append(data)
    return out


def _outcome_times(op, venture_id: int, case_id: str) -> list[float]:
    rows = op.db.execute(
        "SELECT ts, data FROM events WHERE kind='selection_pilot_outcome' "
        "ORDER BY id").fetchall()
    out = []
    for row in rows:
        try:
            data = json.loads(row["data"])
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("case_id") == case_id and \
                data.get("venture_id") == venture_id:
            out.append(float(row["ts"]))
    return out


def followups_due(op, venture_id: int, *, today: float | None = None,
                  days=FOLLOWUP_DAYS,
                  principal_id: str | None = None) -> list[dict]:
    """Pilot cases whose follow-up checkpoint passed without an outcome.

    Anchor is the approving review's ``created_at`` — the moment the
    recommendation was delivered to the customer (labeled
    ``anchor='review_approved_at'``; there is no separate delivery
    record). A checkpoint ``d`` days out is satisfied only by an outcome
    event recorded at or after that checkpoint became due, so a day-14
    recording never silently covers the day-30 window. Read-only.
    """
    op.require_tenant_read(venture_id, principal_id, "selection")
    now = time.time() if today is None else float(today)
    horizon = sorted(int(d) for d in days)
    tables = {r["name"] for r in op.db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if "software_selection_cases" not in tables:
        return []
    cases = op.db.execute(
        "SELECT * FROM software_selection_cases WHERE venture_id=? "
        "AND status='reviewed'", (venture_id,)).fetchall()
    due = []
    for case in cases:
        case_id = case["case_id"]
        result = op.db.execute(
            "SELECT * FROM software_selection_results WHERE case_id=? "
            "AND venture_id=? AND status='reviewed' "
            "ORDER BY created_at DESC LIMIT 1",
            (case_id, venture_id)).fetchone()
        if result is None:
            continue
        review = op.db.execute(
            "SELECT created_at FROM software_selection_reviews "
            "WHERE result_id=? ORDER BY created_at DESC LIMIT 1",
            (result["result_id"],)).fetchone()
        if review is None:
            continue
        delivered_at = float(review["created_at"])
        outcome_ts = _outcome_times(op, venture_id, case_id)
        checkpoints = []
        for d in horizon:
            at = delivered_at + d * 86400.0
            if at <= now and not any(ts >= at for ts in outcome_ts):
                checkpoints.append({"day": d, "due_at": at})
        if checkpoints:
            due.append({
                "case_id": case_id,
                "customer_alias": case["customer_alias"],
                "delivered_at": delivered_at,
                "anchor": "review_approved_at",
                "due_checkpoints": checkpoints,
                "next_due_day": checkpoints[0]["day"],
            })
    return due


def closeout_report(op, venture_id: int, case_id: str, *,
                    principal_id: str | None = None) -> dict:
    """Directive-14 evaluation for one selection case.

    Read-only. Emits a conservative recommendation; never claims
    commercial viability — one pilot cannot establish it.
    """
    op.require_tenant_read(venture_id, principal_id, "selection")
    case = _case(op, venture_id, case_id)
    result = op.db.execute(
        "SELECT * FROM software_selection_results WHERE case_id=? "
        "AND venture_id=? ORDER BY created_at DESC LIMIT 1",
        (case_id, venture_id)).fetchone()
    review = None
    comparison = None
    if result is not None:
        review = op.db.execute(
            "SELECT * FROM software_selection_reviews WHERE result_id=? "
            "ORDER BY created_at DESC LIMIT 1",
            (result["result_id"],)).fetchone()
        try:
            comparison = json.loads(result["comparison_json"])
        except (TypeError, json.JSONDecodeError):
            comparison = None
    outcomes = _outcome_events(op, venture_id, case_id)
    latest = outcomes[-1] if outcomes else None
    effort = sum(o.get("delivery_effort_minutes", 0) for o in outcomes)
    cash = {}
    for o in outcomes:
        cur = o.get("currency", "?")
        cash[cur] = cash.get(cur, 0) + o.get("delivery_cash_minor", 0)

    response = latest["customer_response"] if latest else None
    review_decision = review["decision"] if review else None
    if response == "withdrew_consent":
        recommendation = "terminate"
    elif response == "accepted_recommendation" and \
            review_decision == "approve":
        recommendation = "continue"
    elif response in ("rejected_recommendation",
                      "purchased_independently"):
        recommendation = "redesign"
    else:
        recommendation = "collect_more_evidence"

    return {
        "protocol": "selection-closeout-v1",
        "case_id": case_id,
        "venture_id": venture_id,
        "case_status": case["status"],
        "result_status": result["status"] if result else None,
        "review_decision": review_decision,
        "recommended_product": (comparison or {}).get("recommended"),
        "customer_response": response,
        "outcome_event_count": len(outcomes),
        "total_delivery_effort_minutes": effort,
        "total_delivery_cash_minor_by_currency": cash,
        "recommendation": recommendation,
        "commercial_viability_established": False,
        "payment_executed": False,
        "purchase_authorized": False,
        "real_customer_outcomes": len(outcomes),
    }
