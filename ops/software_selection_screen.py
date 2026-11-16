"""Read-only operator view for one software-selection case.

The screen deliberately exposes evidence currentness and review state while
keeping purchase/provisioning authority structurally false.  It does not offer
mutation helpers; the cockpit remains an inspection surface.
"""

from __future__ import annotations

import json
import time
from typing import Any


def build_selection_screen(service, case_id: str, venture_id: int,
                           result_id: str | None = None, *,
                           principal_id: str | None = None) -> dict[str, Any]:
    """Build a venture-scoped case view from authoritative database rows."""
    service.op.require_tenant_read(
        venture_id, principal_id, "selection")
    case = service._case(venture_id, case_id)  # ownership check
    requirements = json.loads(case["requirements_json"])

    if result_id is None:
        result = service.op.db.execute(
            "SELECT * FROM software_selection_results "
            "WHERE venture_id=? AND case_id=? ORDER BY created_at DESC,result_id DESC "
            "LIMIT 1", (venture_id, case_id)).fetchone()
    else:
        result = service.op.db.execute(
            "SELECT * FROM software_selection_results "
            "WHERE venture_id=? AND case_id=? AND result_id=?",
            (venture_id, case_id, result_id)).fetchone()
        if result is None:
            # Match the service's fail-closed behavior without revealing whether
            # a result exists in another venture.
            raise PermissionError("selection result is missing or foreign")

    replay = None
    comparison = None
    candidate_keys: set[tuple[str, int]] = set()
    if result is not None:
        replay = service.replay(
            result["result_id"], case_id, venture_id,
            principal_id=principal_id)
        comparison = replay["comparison"]
        candidate_keys = {
            (row["product_id"], int(row["version"]))
            for row in comparison.get("candidates", [])
        }
    else:
        candidate_keys = {
            (row["product_id"], int(row["version"]))
            for row in service.op.db.execute(
                "SELECT product_id,version FROM software_products "
                "WHERE venture_id=? ORDER BY product_id,version",
                (venture_id,)).fetchall()
        }

    now = time.time()
    claims = []
    for row in service.op.db.execute(
            "SELECT * FROM software_product_claims WHERE venture_id=? "
            "ORDER BY product_id,product_version,subject,created_at,claim_id",
            (venture_id,)).fetchall():
        if (row["product_id"], int(row["product_version"])) not in candidate_keys:
            continue
        state, value, reason = service._claim_state(row, now)
        claims.append({
            "claim_id": row["claim_id"],
            "product_id": row["product_id"],
            "product_version": row["product_version"],
            "subject": row["subject"],
            "value": json.loads(row["value_json"]),
            "asserted_by": row["asserted_by"],
            "source_id": row["source_id"],
            "report_id": row["report_id"],
            "provenance": row["provenance"],
            "valid_until": row["valid_until"],
            "supersedes": row["supersedes"],
            "status": row["status"],
            "currentness": state,
            "currentness_reason": reason,
            "current_value": value,
        })

    offers = []
    for row in service.op.db.execute(
            "SELECT * FROM software_offers WHERE venture_id=? "
            "ORDER BY product_id,product_version,amount_minor,offer_id",
            (venture_id,)).fetchall():
        if (row["product_id"], int(row["product_version"])) not in candidate_keys:
            continue
        state, reason = service._offer_state(row, now)
        offers.append({
            "offer_id": row["offer_id"],
            "product_id": row["product_id"],
            "product_version": row["product_version"],
            "vendor_id": row["vendor_id"],
            "payment_recipient_id": row["payment_recipient_id"],
            "amount_minor": row["amount_minor"],
            "currency": row["currency"],
            "billing_period": row["billing_period"],
            "resale_rights_status": row["resale_rights_status"],
            "source_id": row["source_id"],
            "report_id": row["report_id"],
            "status": row["status"],
            "currentness": state,
            "currentness_reason": reason,
        })

    corrections = [row for row in claims if row["supersedes"]]
    reviews = [] if replay is None else replay["reviews"]
    acceptance = reviews[-1] if reviews else None
    consent_current = (
        case["consent_status"] == "active" and
        float(case["consent_expires_at"]) > now
    )
    return {
        "case_id": case_id,
        "venture_id": venture_id,
        "customer_alias": case["customer_alias"],
        "status": case["status"],
        "requirements": requirements,
        "consent": {
            "reference": case["consent_ref"],
            "status": case["consent_status"],
            "expires_at": case["consent_expires_at"],
            "current": consent_current,
        },
        "budget": {
            "amount_minor": case["budget_minor"],
            "currency": case["currency"],
            "billing_period": case["billing_period"],
        },
        "result_id": None if result is None else result["result_id"],
        "result_status": None if result is None else result["status"],
        "decision": None if result is None else result["decision"],
        "comparison": comparison,
        "claims": claims,
        "offers": offers,
        "corrections": corrections,
        "reviews": reviews,
        "acceptance": acceptance,
        "current": None if replay is None else replay["current"],
        "currentness_failures": [] if replay is None else replay["failures"],
        "event_chain_valid": service.op.verify_event_chain()["ok"],
        "task_status": "not_applicable_advisory_only",
        "purchase_authorized": False,
        "purchase_or_provisioning_executed": False,
    }


def render_selection_markdown(screen: dict[str, Any]) -> str:
    """Render the same authority-bounded view for the operator CLI."""
    consent = screen["consent"]
    budget = screen["budget"]
    lines = [
        f"# Software selection {screen['case_id']}",
        "",
        f"- Venture: `{screen['venture_id']}`",
        f"- Customer: `{screen['customer_alias']}`",
        f"- Case status: **{screen['status']}**",
        f"- Consent: `{consent['status']}`; current={consent['current']}; "
        f"expires={consent['expires_at']}",
        f"- Budget: {budget['amount_minor']} {budget['currency']} / "
        f"{budget['billing_period']}",
        f"- Audit chain: {'valid' if screen['event_chain_valid'] else 'BROKEN'}",
        "- Purchase authority: **none**",
        "- Purchase/provisioning executed: **false**",
        "",
        "## Requirements",
        "",
        "```json",
        json.dumps(screen["requirements"], indent=2, sort_keys=True),
        "```",
        "",
        "## Decision and review",
        "",
        f"- Result: `{screen['result_id'] or 'not compared'}`",
        f"- Decision: `{screen['decision'] or 'not compared'}`",
        f"- Result current: `{screen['current']}`",
        f"- Currentness failures: "
        f"{', '.join(screen['currentness_failures']) or 'none'}",
        f"- Operator review: "
        f"{screen['acceptance']['decision'] if screen['acceptance'] else 'not reviewed'}",
        "",
        "## Candidate comparison",
        "",
    ]
    candidates = ((screen["comparison"] or {}).get("candidates", []))
    if candidates:
        lines.extend([
            "| Product | Eligible | Score | Offer | Exclusions |",
            "|---|---:|---:|---|---|",
        ])
        for row in candidates:
            offer = row.get("offer")
            offer_text = "none" if not offer else (
                f"{offer['amount_minor']} {offer['currency']} / "
                f"{offer['billing_period']} ({offer['offer_id']})")
            lines.append(
                f"| {row['product_id']} v{row['version']} | "
                f"{row['eligible']} | {row['score']} | {offer_text} | "
                f"{', '.join(row['exclusion_reasons']) or 'none'} |")
    else:
        lines.append("No evaluated candidates.")
    lines.extend(["", "## Evidence and corrections", ""])
    if screen["claims"]:
        lines.extend([
            "| Claim | Product | Subject | Value | Provenance | State | Source |",
            "|---|---|---|---|---|---|---|",
        ])
        for row in screen["claims"]:
            correction = (f"; corrects {row['supersedes']}"
                          if row["supersedes"] else "")
            state = (f"{row['status']}/{row['currentness']}"
                     f"{correction}")
            lines.append(
                f"| {row['claim_id']} | {row['product_id']} v"
                f"{row['product_version']} | {row['subject']} | "
                f"{json.dumps(row['value'], sort_keys=True)} | "
                f"{row['provenance']} | {state} | {row['source_id']} / "
                f"report {row['report_id']} |")
    else:
        lines.append("No retained claims for these candidates.")
    lines.extend([
        "",
        f"Explicit corrections: {len(screen['corrections'])}",
        "",
        "A quality review does not authorize purchase, provisioning, "
        "installation, vendor contact or payment.",
    ])
    return "\n".join(lines)
