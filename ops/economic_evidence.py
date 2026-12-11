"""economic-evidence-v1 — read-only scan of what live evidence exists for
the 32 material inputs of economic-model-v1.

The economic model's inputs are all `assumed` today. This module does NOT
rewrite them: upgrading an input's basis is an operator decision requiring
judgment (e.g. whether kernel-recorded spend covers all fixed costs). What
this scan does is measure, per input:

- which upgrade path applies (measurement, provider contract, operator
  declaration, professional review, or none — scenario parameters are
  legitimately assumption-shaped forever),
- what specifically blocks the upgrade today,
- what partial measurement is already recording (e.g. acquisition spend
  numerator exists before the customer denominator can),
- and defects in the measurement machinery itself — inputs that could
  never become evidentiary because nothing records the needed data.

Read-only: no ledger, kernel, input-file or receipt writes.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import ledger_read, metrics

CONTRACT = "economic-evidence-v1"

# input -> (category, rule). Declared statically and exhaustively so a
# missing rule is a scan error, not a silent skip.
INPUT_RULES = {
    # the chosen price — a decision input, validated only by payment
    "price_per_order": ("transaction_measurement",
        "chosen price validated by recorded payments at that price; "
        "until then it is an offer hypothesis, not evidence"),
    # demand side — measurable only once real customers/orders exist
    "forecast_orders_per_month": ("funnel_measurement",
        "recorded orders per month once the first order exists"),
    "new_customers_per_month": ("funnel_measurement",
        "recorded customer acceptances per month once the first customer exists"),
    "lifetime_orders_per_customer": ("transaction_measurement",
        "repeat-order cohort history; honestly long-horizon"),
    "sales_cycle_days": ("funnel_measurement",
        "first-contact (send receipt) to acceptance timestamps once a "
        "customer converts — send receipts already carry timestamps"),
    "cash_acquisition_cost_per_customer": ("funnel_measurement",
        "acquisition spend / customers; spend numerator is recorded now, "
        "customer denominator is zero"),
    "acquisition_minutes_per_customer": ("funnel_measurement",
        "operator minutes on acquisition tasks per customer — requires "
        "operator-minute recording on acquisition work"),
    # delivery side — measurable once an order is delivered
    "delivery_minutes_per_order": ("delivery_measurement",
        "owner_minutes-style time records on delivered orders"),
    "review_minutes_per_order": ("delivery_measurement",
        "review-time records on delivered orders"),
    "support_minutes_per_order": ("delivery_measurement",
        "support-time records after delivery"),
    "rework_minutes_per_order": ("delivery_measurement",
        "rework/dispute time records on delivered orders"),
    "tool_cost_per_order": ("delivery_measurement",
        "tool receipts attributable to orders"),
    # contracts and declarations
    "operator_hourly_cost": ("operator_declaration",
        "operator declares their hourly cost basis"),
    "opening_cash": ("operator_declaration",
        "operator declares opening cash for the venture"),
    "payment_fee_rate": ("provider_contract",
        "payment provider selected; fee schedule is contractual evidence"),
    "payment_fee_fixed": ("provider_contract",
        "payment provider selected; fixed fee is contractual evidence"),
    "provider_settlement_days": ("provider_contract",
        "payment provider settlement terms, then measured settlements"),
    "vendor_cost_per_order": ("provider_contract",
        "vendor/software terms for the delivered service"),
    "vendor_payment_days": ("provider_contract",
        "vendor payment terms"),
    "collection_lag_days": ("transaction_measurement",
        "measured invoice-to-cash delays once invoices exist"),
    # rates needing transaction history
    "refund_rate": ("transaction_measurement", "recorded refunds / orders"),
    "chargeback_rate": ("transaction_measurement", "recorded chargebacks / orders"),
    "bypass_rate": ("transaction_measurement",
        "observed marketplace bypass incidents / transactions"),
    "disintermediation_rate": ("transaction_measurement",
        "observed disintermediation incidents / relationships"),
    "cold_start_loss_rate": ("transaction_measurement",
        "observed cold-start losses across early transactions"),
    "competition_volume_loss_rate": ("transaction_measurement",
        "observed volume loss attributable to competition"),
    "competition_price_pressure_rate": ("transaction_measurement",
        "observed price concessions attributable to competition"),
    # professional review — never measurable by scan alone
    "tax_reserve_rate": ("professional_review",
        "qualified tax review; the scan can never upgrade this"),
    "regulatory_reserve_per_order": ("professional_review",
        "qualified regulatory review; the scan can never upgrade this"),
    # running costs — partially measurable now
    "fixed_cost_per_month": ("cost_measurement",
        "kernel-recorded recurring spend; coverage caveat: only spend "
        "routed through kernel records is visible"),
    # capacity and scenario shape
    "operator_capacity_minutes_per_month": ("operator_declaration",
        "operator declares available capacity"),
    "horizon_months": ("scenario_parameter",
        "modeling choice — legitimately assumption-shaped; evidence does "
        "not apply"),
}


def _ro_connect(path) -> sqlite3.Connection | None:
    if path is None or not Path(path).is_file():
        return None
    try:
        return sqlite3.connect(
            "file:" + Path(path).as_posix() + "?mode=ro", uri=True)
    except sqlite3.Error:
        return None


def _kernel_facts(con) -> dict:
    facts = {"available": con is not None}
    if con is None:
        return facts
    tables = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}

    def q(sql, default=0):
        try:
            row = con.execute(sql).fetchone()
            return row[0] if row and row[0] is not None else default
        except sqlite3.Error:
            return default

    if "llm_calls" in tables:
        facts["llm_spend_total"] = q("SELECT SUM(cost_usd) FROM llm_calls")
        facts["llm_rows"] = q("SELECT COUNT(*) FROM llm_calls")
        facts["llm_unattributed"] = q(
            "SELECT COUNT(*) FROM llm_calls WHERE venture_id IS NULL")
        facts["llm_costly"] = q(
            "SELECT COUNT(*) FROM llm_calls WHERE cost_usd > 0")
        facts["llm_costly_unattributed"] = q(
            "SELECT COUNT(*) FROM llm_calls WHERE cost_usd > 0 "
            "AND venture_id IS NULL")
        facts["llm_zero_unattributed"] = q(
            "SELECT COUNT(*) FROM llm_calls WHERE cost_usd = 0 "
            "AND venture_id IS NULL")
    else:
        facts["llm_spend_total"] = facts["llm_rows"] = 0
        facts["llm_unattributed"] = 0
    facts["tool_spend_total"] = q(
        "SELECT SUM(actual_cost) FROM tool_receipts") \
        if "tool_receipts" in tables else 0
    facts["customer_events"] = q("SELECT COUNT(*) FROM customer_events") \
        if "customer_events" in tables else 0
    facts["commercial_events_table"] = "commercial_events" in tables
    if "operator_time" in tables:
        facts["operator_time_rows"] = q("SELECT COUNT(*) FROM operator_time")
        facts["operator_minutes_total"] = q(
            "SELECT SUM(minutes) FROM operator_time")
        facts["acquisition_minutes"] = q(
            "SELECT SUM(minutes) FROM operator_time "
            "WHERE activity_class='acquisition'")
    else:
        facts["operator_time_rows"] = 0
        facts["operator_minutes_total"] = 0
        facts["acquisition_minutes"] = 0
    facts["operator_time_table"] = "operator_time" in tables
    return facts


def _ledger_facts(ventures_dir) -> dict:
    """Send receipts, replies, interviews, commitments, payments across
    verified venture ledgers. Non-venture and untrusted jsonl files are
    diagnostics, not economic evidence."""
    facts = {"send_receipts": 0, "human_replies": 0, "interviews": 0,
             "commitments": 0, "payments": 0, "orders": 0,
             "ledgers_seen": 0, "ledgers_scanned": 0,
             "untrusted_ledgers": []}
    root = Path(ventures_dir)
    if not root.is_dir():
        return facts
    for path in sorted(root.glob("*.jsonl")):
        view = ledger_read.load(str(path))
        if view.venture is None:
            continue
        facts["ledgers_seen"] += 1
        if not view.ok:
            facts["untrusted_ledgers"].append({
                "path": str(path),
                "venture_id": view.venture_id,
                "chain_ok": view.chain.get("ok"),
                "semantic_ok": view.semantic_verified,
                "verification_error": view.verification_error})
            continue
        facts["ledgers_scanned"] += 1
        for row in view.events:
            if row.get("kind") != "evidence":
                continue
            fields = metrics._event_fields(row)

            def val(name):
                f = fields.get(name)
                return f.get("value") if isinstance(f, dict) else None

            if val("send_completed") == "sent":
                facts["send_receipts"] += 1
            if val("reply_class") == "human":
                facts["human_replies"] += 1
            if val("interview_completed") in (True, "yes", "done", 1):
                facts["interviews"] += 1
            if val("pilot_optin") in (True, "yes", 1):
                facts["commitments"] += 1
            if val("payment_received") in (True, "yes", 1) or \
                    val("payment_cents"):
                facts["payments"] += 1
    return facts


def scan(model_path, *, kernel_db=None, ventures_dir="data/ventures") -> dict:
    """Compose the per-input evidence report. Never raises on absent
    stores — absence is reported, not hidden."""
    try:
        model = json.loads(Path(model_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"contract": CONTRACT, "available": False,
                "reason": f"economic input unreadable: {type(exc).__name__}",
                "mutates": False, "authorizes": False}
    declared = set()
    for row in model.get("shared_provenance") or []:
        declared.update(row.get("inputs") or [])
    unknown_rules = sorted(declared - set(INPUT_RULES))
    if unknown_rules:
        return {"contract": CONTRACT, "available": False,
                "reason": "inputs lack evidence rules: " +
                          ",".join(unknown_rules),
                "mutates": False, "authorizes": False}

    con = _ro_connect(kernel_db)
    try:
        kf = _kernel_facts(con)
    finally:
        if con is not None:
            con.close()
    lf = _ledger_facts(ventures_dir)

    gaps = []
    notes = []
    if kf.get("available"):
        # The economics-relevant defect is COSTLY rows without venture
        # attribution. Zero-cost unattributed rows (observed live: bench
        # artifacts predating the scratch-db isolation) cannot distort
        # money at $0 — they are data hygiene, not a measurement gap.
        if kf.get("llm_costly_unattributed"):
            gaps.append(
                f"llm_calls: {kf['llm_costly_unattributed']} cost-bearing "
                "row(s) have venture_id NULL — that spend cannot be "
                "attributed per venture")
        if kf.get("llm_zero_unattributed"):
            notes.append(
                f"llm_calls: {kf['llm_zero_unattributed']} zero-cost "
                "unattributed row(s) — bench artifacts predating "
                "scratch-db isolation; harmless at $0, append-only "
                "history is not rewritten")
    if not kf.get("available") or not kf.get("operator_time_rows"):
        gaps.append(
            "operator minutes: no time rows recorded yet — "
            "scripts/record_operator_time.py is the feed; until it is "
            "used, minute inputs have no measurement path")

    have_customers = lf["payments"] > 0 or kf.get("customer_events", 0) > 0
    spend_now = (kf.get("llm_spend_total") or 0) + \
        (kf.get("tool_spend_total") or 0)

    inputs = {}
    for name in sorted(declared):
        category, rule = INPUT_RULES[name]
        entry = {"category": category, "rule": rule}
        if category == "scenario_parameter":
            entry["status"] = "parameter"
        elif category == "professional_review":
            entry["status"] = "blocked"
            entry["blocked_on"] = "qualified human review not recorded"
        elif category == "operator_declaration":
            entry["status"] = "blocked"
            entry["blocked_on"] = "operator has not declared this input"
        elif category == "provider_contract":
            entry["status"] = "blocked"
            entry["blocked_on"] = "no provider/terms selected"
        elif category == "cost_measurement":
            entry["status"] = "partial_measurement_active"
            entry["measurement"] = {
                "kernel_recorded_spend_usd": round(spend_now, 2),
                "coverage": "kernel-recorded spend only — provider bills "
                            "outside the kernel are invisible"}
        elif category == "funnel_measurement":
            if have_customers:
                entry["status"] = "measurable_now"
            elif name == "cash_acquisition_cost_per_customer":
                entry["status"] = "partial_measurement_active"
                entry["measurement"] = {
                    "acquisition_spend_to_date_usd": round(spend_now, 2),
                    "customer_denominator": 0,
                    "note": "numerator recording; ratio undefined until "
                            "the first customer"}
                entry["blocked_on"] = "no customers yet"
            elif name == "acquisition_minutes_per_customer":
                if kf.get("operator_time_rows"):
                    entry["status"] = "partial_measurement_active"
                    entry["measurement"] = {
                        "acquisition_minutes_to_date":
                            round(kf.get("acquisition_minutes") or 0, 1),
                        "customer_denominator": 0,
                        "basis": "reported_by_source — operator "
                                 "self-reported minutes",
                        "note": "numerator recording; ratio undefined "
                                "until the first customer"}
                    entry["blocked_on"] = "no customers yet"
                else:
                    entry["status"] = "infrastructure_gap"
                    entry["blocked_on"] = "no operator-minute recording path"
            else:
                entry["status"] = "blocked"
                entry["blocked_on"] = (
                    "no customers or conversions yet "
                    f"({lf['send_receipts']} sends, "
                    f"{lf['human_replies']} replies recorded)")
        elif category == "delivery_measurement":
            entry["status"] = "blocked"
            entry["blocked_on"] = "no delivered order exists"
        elif category == "transaction_measurement":
            entry["status"] = "blocked"
            entry["blocked_on"] = "no transactions recorded"
        inputs[name] = entry

    counts = {}
    for entry in inputs.values():
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    return {
        "contract": CONTRACT, "available": True, "mutates": False,
        "authorizes": False,
        "input_count": len(inputs),
        "status_counts": counts,
        "inputs": inputs,
        "live_evidence": {"kernel": kf, "ledgers": lf},
        "infrastructure_gaps": gaps,
        "data_quality_notes": notes,
        "upgrading_inputs_is": "an operator decision — this scan never "
                               "rewrites economic inputs or receipts",
    }


def render(report: dict) -> str:
    if not report.get("available"):
        return f"economic evidence: unavailable — {report.get('reason')}"
    lines = [f"economic evidence scan — {report['input_count']} inputs "
             "(read-only, upgrades remain operator decisions)"]
    counts = report["status_counts"]
    lines.append("  status: " + ", ".join(
        f"{k}={v}" for k, v in sorted(counts.items())))
    for name in sorted(report["inputs"]):
        e = report["inputs"][name]
        extra = e.get("blocked_on") or ""
        if "measurement" in e:
            extra = json.dumps(e["measurement"])[:110]
        lines.append(f"  [{e['status']}] {name}: {extra}")
    if report["infrastructure_gaps"]:
        lines.append("  infrastructure gaps:")
        for g in report["infrastructure_gaps"]:
            lines.append(f"    - {g}")
    return "\n".join(lines)
