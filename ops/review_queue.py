"""review-queue-v1 — the operator's "needs a decision" inbox for the
marketplace.

Spec: docs/32_REVIEW_QUEUE_V1.md. Aggregates items already waiting in
existing registries — packages in operator_review, listed packages
with stale evidence, issued quotes, work orders in review/disputed/
settlement_candidate, open disputes, reopen requests — into one
deterministic, oldest-first queue. Pure read: it mutates nothing,
authorizes nothing, and every item cites the registry state it came
from. Approval items stay in ops/approvals — this queue is the
catalog-side view, not a second approval system.
"""
from __future__ import annotations

import time
from typing import Any

CONTRACT = "review-queue-v1"

# fixed queue order = review urgency; within a queue, oldest first
QUEUES = ("dispute_open", "wo_disputed", "reopen_requested",
          "stale_evidence", "package_review", "wo_review",
          "settlement_pending", "quote_awaiting_response")


def _item(queue: str, rid: str, since: float | None, detail: str,
          **refs) -> dict[str, Any]:
    return {"queue": queue, "id": rid, "since": since,
            "detail": detail, "refs": refs}


def review_queue(packages=None, quotes=None, work_orders=None,
                 disputes=None, outcomes=None) -> dict[str, Any]:
    """Aggregate pending-review items across bound registries.

    Every argument optional; unbound stores contribute nothing (the
    queue reports which stores were read under `sources`)."""
    items: list[dict[str, Any]] = []
    sources = {"packages": packages is not None,
               "quotes": quotes is not None,
               "work_orders": work_orders is not None,
               "disputes": disputes is not None,
               "outcomes": outcomes is not None}

    if packages is not None:
        for e in packages.list():
            pid, ver = e["package_id"], e["version"]
            if e["state"] == "operator_review":
                items.append(_item(
                    "package_review", f"{pid}@v{ver}",
                    (e.get("history") or [{}])[-1].get("ts"),
                    "package awaiting operator review for listing",
                    package_id=pid, version=ver))
            elif e["state"] == "listed":
                stale = packages.staleness(pid, ver)
                if stale["bound"] and stale["stale"]:
                    items.append(_item(
                        "stale_evidence", f"{pid}@v{ver}",
                        (e.get("history") or [{}])[-1].get("ts"),
                        "listed package has invalidated evidence "
                        "dependencies — delist or re-verify",
                        package_id=pid, version=ver,
                        stale_claims=[c["claim_id"]
                                      for c in stale["stale"]]))

    if quotes is not None:
        for q in quotes.list("issued"):
            items.append(_item(
                "quote_awaiting_response", q["quote_id"],
                q.get("issued_at") or q.get("created_at"),
                f"quote {q['quote_id']} issued to {q['customer']} "
                "awaits acceptance decision",
                quote_id=q["quote_id"], package_id=q["package_id"],
                customer=q["customer"], amount=q.get("amount"),
                currency=q.get("currency")))

    if work_orders is not None:
        for wo in work_orders.list():
            wid = wo["work_order_id"]
            state = wo["state"]
            if state == "review":
                items.append(_item(
                    "wo_review", wid, wo.get("updated_at")
                    or wo.get("created_at"),
                    f"work order {wid} delivered, awaiting acceptance "
                    "review", work_order_id=wid,
                    package_id=wo["package_id"]))
            elif state == "disputed":
                items.append(_item(
                    "wo_disputed", wid, wo.get("updated_at")
                    or wo.get("created_at"),
                    f"work order {wid} disputed — resolve via "
                    "dispute flow", work_order_id=wid,
                    package_id=wo["package_id"]))
            elif state == "settlement_candidate":
                items.append(_item(
                    "settlement_pending", wid,
                    wo.get("updated_at") or wo.get("created_at"),
                    f"work order {wid} at settlement_candidate — "
                    "operator settlement decision pending",
                    work_order_id=wid, package_id=wo["package_id"]))

    if disputes is not None:
        for d in disputes.list("open"):
            items.append(_item(
                "dispute_open", d["dispute_id"], d.get("opened_at"),
                f"dispute {d['dispute_id']} open on "
                f"{d['work_order_id']}: {d['reason'][:120]}",
                dispute_id=d["dispute_id"],
                work_order_id=d["work_order_id"]))

    if outcomes is not None:
        for rec in outcomes.list(kind="reopen"):
            items.append(_item(
                "reopen_requested", rec["record_id"],
                rec.get("created_at"),
                f"reopen requested on {rec['work_order_id']}: "
                f"{rec.get('reason', '')[:120]}",
                record_id=rec["record_id"],
                work_order_id=rec["work_order_id"]))

    order = {q: i for i, q in enumerate(QUEUES)}
    items.sort(key=lambda it: (order.get(it["queue"], 99),
                               it["since"]
                               if it["since"] is not None else 0.0,
                               it["id"]))
    counts: dict[str, int] = {}
    for it in items:
        counts[it["queue"]] = counts.get(it["queue"], 0) + 1

    return {
        "contract": CONTRACT,
        "generated_at": time.time(),
        "sources": sources,
        "items": items,
        "counts": counts,
        "total": len(items),
        "advisory_only": True,
        "mutates": False,
        "authorizes": False,
    }
