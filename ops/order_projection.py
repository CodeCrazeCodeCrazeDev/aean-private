"""order-projection-v1 — read-only canonical projection over the two
order stores (work-order-v1 JSON catalog and outcome_orders SQLite).

Implements the MKT-06 next_change from audit/marketplace_architecture_v1:
"build a read-only canonical projection before any migration". This
module NEVER writes: work orders are loaded through
WorkOrderRegistry.load (contract-checked), outcome orders are read with
a SQLite read-only URI — OutcomeOrderService is deliberately not
constructed because its __init__ runs schema DDL.

Canonical lifecycle (one vocabulary for both stores):
    quoted -> awaiting_consent -> authorized -> executing -> in_review
        -> accepted -> settlement_candidate -> settled
    side states: paused, rejected, disputed, refunded, cancelled,
        expired, unmapped

States absent from a store's map are reported under `unmapped` with
their raw value — never guessed into a canonical state.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

PROTOCOL = "order-projection-v1"

CANONICAL_STATES = (
    "quoted", "awaiting_consent", "authorized", "executing", "in_review",
    "paused", "accepted", "settlement_candidate", "settled", "rejected",
    "disputed", "refunded", "cancelled", "expired", "unmapped",
)

# work-order-v1 raw states -> canonical (ops/work_orders.py STATES)
WORK_ORDER_MAP = {
    "quoted": "quoted",
    "awaiting_consent": "awaiting_consent",
    "authorized": "authorized",
    "executing": "executing",
    "review": "in_review",
    "accepted": "accepted",
    "settlement_candidate": "settlement_candidate",
    "settled": "settled",
    "rejected": "rejected",
    "disputed": "disputed",
    "refunded": "refunded",
    "cancelled": "cancelled",
    "expired": "expired",
}

# outcome-order raw states -> canonical (ops/outcome_orders.py;
# ACTIVE_ORDER_STATES plus observed terminal statuses)
OUTCOME_ORDER_MAP = {
    "quoted": "quoted",
    "authorized": "authorized",
    "executing": "executing",
    "review": "in_review",
    "paused_evidence_change": "paused",
    "accepted": "accepted",
    "settlement_candidate": "settlement_candidate",
    "settled": "settled",
    "rejected": "rejected",
    "disputed": "disputed",
    "refunded": "refunded",
    "cancelled": "cancelled",
    "expired": "expired",
}

_SOURCE_MAPS = {"work_order": WORK_ORDER_MAP,
                "outcome_order": OUTCOME_ORDER_MAP}


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return float(value)


def canonical_state(source: str, raw_state: str) -> tuple[str, bool]:
    """(canonical_state, mapped). Unmapped raws stay visible, never
    coerced — a state this projection does not know is evidence of
    schema drift, not something to normalize away."""
    table = _SOURCE_MAPS.get(source)
    if table is None:
        raise ValueError(f"unknown order source {source!r}")
    mapped = table.get(raw_state)
    if mapped is None:
        return "unmapped", False
    return mapped, True


def _row(order_id: str, source: str, *, venture_id, raw_state: str,
         created_at, updated_at, amount, currency, customer,
         package_id=None, package_version=None, extra=None) -> dict:
    canonical, mapped = canonical_state(source, raw_state)
    row = {
        "order_id": order_id,
        "source": source,
        "venture_id": venture_id,
        "canonical_state": canonical,
        "raw_state": raw_state,
        "mapped": mapped,
        "created_at": created_at,
        "updated_at": updated_at,
        "amount": _finite(amount),
        "currency": currency if isinstance(currency, str) else None,
        "customer": customer if isinstance(customer, str) else None,
        "package_id": package_id,
        "package_version": package_version,
    }
    if extra:
        row["detail"] = extra
    return row


def project_work_orders(registry_or_path) -> list[dict]:
    """Project a WorkOrderRegistry (or a catalog path to load) into
    canonical rows. Read-only: registry.load only parses the JSON doc."""
    from .work_orders import WorkOrderRegistry

    if isinstance(registry_or_path, (str, Path)):
        registry = WorkOrderRegistry.load(str(registry_or_path))
    else:
        registry = registry_or_path
    rows = []
    for wo_id, wo in registry._orders.items():
        rows.append(_row(
            wo_id, "work_order",
            venture_id=wo.get("venture_id") or wo.get("tenant"),
            raw_state=str(wo.get("state", "quoted")),
            created_at=_finite(wo.get("created_at")),
            updated_at=_finite(wo.get("updated_at")
                               or wo.get("created_at")),
            amount=wo.get("approved_budget"),
            currency=wo.get("currency"),
            customer=wo.get("customer"),
            package_id=wo.get("package_id"),
            package_version=wo.get("version"),
            extra={k: wo[k] for k in ("goal", "deadline", "capacity")
                   if k in wo} or None,
        ))
    return rows


def project_outcome_orders(db_path) -> list[dict]:
    """Project the outcome_orders table via a SQLite read-only
    connection. Never constructs OutcomeOrderService (its ctor writes
    schema DDL). A missing table yields zero rows, not an error — an
    empty store is a valid projection."""
    path = Path(db_path)
    if not path.exists():
        return []
    uri = f"file:{path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "outcome_orders" not in tables:
            return []
        last_tx = {}
        if "outcome_order_transitions" in tables:
            for r in con.execute(
                    "SELECT order_id, to_status, reason, actor,"
                    " created_at FROM outcome_order_transitions"
                    " ORDER BY id"):
                last_tx[r["order_id"]] = dict(r)
        rows = []
        for r in con.execute(
                "SELECT order_id, venture_id, package_id,"
                " package_version, customer_id, budget_cap, currency,"
                " status, created_at, updated_at"
                " FROM outcome_orders ORDER BY created_at"):
            tx = last_tx.get(r["order_id"])
            rows.append(_row(
                r["order_id"], "outcome_order",
                venture_id=r["venture_id"],
                raw_state=str(r["status"]),
                created_at=_finite(r["created_at"]),
                updated_at=_finite(r["updated_at"]),
                amount=r["budget_cap"],
                currency=r["currency"],
                customer=r["customer_id"],
                package_id=r["package_id"],
                package_version=r["package_version"],
                extra={"last_transition": tx} if tx else None,
            ))
        return rows
    finally:
        con.close()


def summarize(rows: list[dict]) -> dict:
    """Per-venture canonical-state histogram + unmapped list. Pure
    derivation over the projected rows."""
    per_venture: dict[str, dict[str, int]] = {}
    unmapped = []
    for row in rows:
        vid = str(row.get("venture_id"))
        bucket = per_venture.setdefault(vid, {})
        state = row["canonical_state"]
        bucket[state] = bucket.get(state, 0) + 1
        if not row["mapped"]:
            unmapped.append({
                "order_id": row["order_id"], "source": row["source"],
                "venture_id": row.get("venture_id"),
                "raw_state": row["raw_state"],
            })
    return {"per_venture": per_venture, "unmapped": unmapped,
            "total_orders": len(rows)}


def project(*, work_orders=None, outcome_db=None) -> dict:
    """Canonical projection entry point. Both inputs optional; absent
    stores contribute zero rows. Returns the protocol document —
    mutates:false and authorizes:false are structural."""
    rows: list[dict] = []
    if work_orders is not None:
        rows.extend(project_work_orders(work_orders))
    if outcome_db is not None:
        rows.extend(project_outcome_orders(outcome_db))
    rows.sort(key=lambda r: (str(r.get("venture_id")),
                             str(r.get("created_at")), r["order_id"]))
    return {
        "protocol_id": PROTOCOL,
        "mutates": False,
        "authorizes": False,
        "payment_executed": False,
        "canonical_states": list(CANONICAL_STATES),
        "orders": rows,
        "summary": summarize(rows),
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
