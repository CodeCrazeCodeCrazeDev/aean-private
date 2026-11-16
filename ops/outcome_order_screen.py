"""Read-only operator view for one evidence-bound outcome order."""

from __future__ import annotations

import json
from typing import Any


def build_order_screen(service, order_id: str, venture_id: int, *,
                       principal_id: str | None = None) -> dict[str, Any]:
    replay = service.replay_order(
        order_id, venture_id, principal_id=principal_id)
    reviews = replay["operator_reviews"]
    acceptance = next(
        (row for row in reversed(reviews)
         if row["decision"] in ("accept", "reject", "dispute")), None)
    approvals = [row for row in reviews
                 if row["decision"] == "evidence_reauthorized"]
    corrections = [row for row in replay["transitions"]
                   if row["reason"] in
                   ("supporting_claim_superseded", "supporting_claim_deleted")]
    return {
        "order_id": order_id,
        "venture_id": venture_id,
        "status": replay["current_status"],
        "contract": replay["contract"],
        "contract_hash": replay["contract_hash"],
        "consent": replay["consent"],
        "evidence": replay["dependencies"],
        "corrections": corrections,
        "approvals": approvals,
        "budget": replay["budget"],
        "task": replay["task"],
        "deliveries": replay["delivery_receipts"],
        "acceptance": acceptance,
        "outcomes": replay["outcomes"],
        "disputes": replay["disputes"],
        "refunds": replay["refunds"],
        "settlements": replay["settlements"],
        "finalizations": replay["finalizations"],
        "deletions": replay["deletions"],
        "event_chain_valid": replay["event_chain_valid"],
    }


def render_order_markdown(screen: dict[str, Any]) -> str:
    lines = [
        f"# Outcome order {screen['order_id']}",
        "",
        f"- Status: **{screen['status']}**",
        f"- Venture: `{screen['venture_id']}`",
        f"- Contract hash: `{screen['contract_hash']}`",
        f"- Consent: `{screen['consent']['status']}`"
        f" (expires: {screen['consent']['expires_at'] or 'not recorded'})",
        f"- Event chain: {'valid' if screen['event_chain_valid'] else 'BROKEN'}",
        "",
        "## Contract",
        "",
        "```json",
        json.dumps(screen["contract"], indent=2, sort_keys=True),
        "```",
        "",
        "## Evidence and corrections",
        "",
    ]
    if screen["evidence"]:
        lines.extend([
            "| Decision | Claim | Subject | Value | State | Verification | Source |",
            "|---|---|---|---|---|---|---|",
        ])
        for row in screen["evidence"]:
            value = json.dumps(row["value"], sort_keys=True)
            unit = " ".join(str(v) for v in
                            (row.get("currency"), row.get("units"), row.get("period"))
                            if v)
            lines.append(
                f"| {row['decision_kind']} | {row['claim_id']} | {row['subject']} | "
                f"{value} {unit} | {row['claim_status']} | "
                f"{row['verification_status']} | {row['source_id']} |")
    else:
        lines.append("No retained order evidence.")
    lines.extend(["", "Corrections:"])
    if screen["corrections"]:
        for row in screen["corrections"]:
            lines.append(f"- {row['reason']}: {json.dumps(row['data'], sort_keys=True)}")
    else:
        lines.append("- None recorded.")
    task = screen["task"] or {}
    lines.extend([
        "",
        "## Approval, budget and task",
        "",
        f"- Budget cap: {screen['budget']['cap']} {screen['budget']['currency']}",
        f"- Task status: {task.get('status', 'not created')}",
        f"- Cost incurred: {task.get('cost_incurred', 0)}",
        f"- Budget reserved: {task.get('budget_reserved', 0)}",
        f"- Reauthorization reviews: {len(screen['approvals'])}",
        "",
        "## Delivery and acceptance",
        "",
        f"- Delivery receipts: {len(screen['deliveries'])}",
        f"- Acceptance decision: "
        f"{screen['acceptance']['decision'] if screen['acceptance'] else 'not made'}",
        f"- Outcome records: {len(screen['outcomes'])}",
        f"- Open disputes: "
        f"{sum(1 for row in screen['disputes'] if row['status'] == 'open')}",
        f"- Refund records: {len(screen['refunds'])}",
        f"- Settlement candidates/finals: {len(screen['settlements'])}/"
        f"{len(screen['finalizations'])}",
        f"- Deletion records: {len(screen['deletions'])}",
        "",
    ])
    return "\n".join(lines)
