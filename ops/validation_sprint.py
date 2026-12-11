"""validation-sprint-v1 — read-only scoring of the aean-beta validation pack.

The validation pack's decision rule is operator-owned but its inputs are
already structured in the venture ledger: real send receipts, operator-coded
reply evidence, interview/problem/pilot fields, and commitment strength.
This module turns those rows into one honest measurement snapshot. It does
not infer reply content, record payments, close metrics, or make the
stop/pivot decision for the operator.

Counting discipline:

- ``send_completed=sent`` counts a send receipt; ``dry_run`` and
  ``unknown`` never count. A hard-bounce evidence row removes that alias
  from the contacted horizon count, while the receipt stays visible.
  Absence of bounce evidence is not proof of delivery.
- append-only corrections are honored through the same ``supersedes``
  exclusion as ``ops.metrics``.
- when several active reply rows exist for one alias, the latest *coded*
  row is used for contact state and the ambiguity is reported rather than
  hidden; uncoded rows still count as operator-coding debt even when an
  earlier coded row exists.
- commitment fields are reported demand signals, not receipts; this report
  can never establish revenue or payment.
"""
from __future__ import annotations

import datetime as _dt
import math
from pathlib import Path

from . import ledger_read, metrics

PROTOCOL = "validation-sprint-v1"
CONTACTED_HORIZON = 20
DAY_HORIZON = 14
WEAK_ACCESS_TALKS = 5
PROBLEM_INTERVIEWS = 3
STRONG_COMMITMENTS = frozenset(
    {"scheduled_paid_start", "deposit_commitment", "payment_commitment"})
CODED_FIELDS = ("problem_confirmed", "pilot_optin", "interview_completed",
                "commitment_type")
SPRINT_FIELDS = frozenset(CODED_FIELDS + ("reply_class", "send_completed"))


def applies(registry: list[dict] | None) -> bool:
    """Whether a metric registry declares the outreach/validation evidence
    vocabulary this sprint scores. Registries with unrelated metrics must not
    acquire a misleading 20-contact/14-day interpretation."""
    for spec in registry or []:
        for selector in (spec.get("numerator"), spec.get("denominator")):
            if (isinstance(selector, dict)
                    and selector.get("field") in SPRINT_FIELDS):
                return True
    return False


def _parse_day(value):
    if not isinstance(value, str):
        return None
    try:
        return _dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def _today(today=None):
    if today:
        return _dt.date.fromisoformat(str(today)[:10])
    return _dt.date.today()


def _field(event: dict, name: str):
    value = metrics._event_fields(event).get(name)
    return value.get("value") if isinstance(value, dict) else None


def _field_entry(event: dict, name: str) -> dict:
    value = metrics._event_fields(event).get(name)
    return value if isinstance(value, dict) else {}


def _event_day(event: dict):
    return (_parse_day(event.get("observed_at"))
            or _parse_day(event.get("known_at")))


def _coded(event: dict) -> bool:
    fields = metrics._event_fields(event)
    return any(isinstance(fields.get(name), dict) for name in CODED_FIELDS)


def _active_evidence(events: list[dict]) -> list[dict]:
    superseded = metrics.superseded_ids(events)
    return [e for e in events if e.get("kind") == "evidence"
            and isinstance(e.get("id"), str) and e.get("id")
            and e.get("id") not in superseded]


def _send_rows(active: list[dict]) -> dict:
    by_alias: dict[str, list[dict]] = {}
    for event in active:
        status = _field(event, "send_completed")
        alias = _field(event, "to_alias")
        if not isinstance(alias, str) or not alias or status not in {
                "sent", "dry_run", "unknown"}:
            continue
        by_alias.setdefault(alias, []).append({
            "status": status, "date": _event_day(event),
            "evidence_id": event.get("id"),
            "source_id": event.get("source_id")})
    return by_alias


def _reply_rows(active: list[dict]) -> tuple[dict, list[str]]:
    grouped: dict[str, list[dict]] = {}
    ambiguous = []
    for event in active:
        if _field(event, "reply_class") != "human":
            continue
        alias = _field(event, "to_alias")
        if not isinstance(alias, str) or not alias:
            continue
        grouped.setdefault(alias, []).append(event)
    chosen = {}
    for alias, rows in grouped.items():
        coded = [e for e in rows if _coded(e)]
        uncoded_rows = [e for e in rows if not _coded(e)]
        use = coded[-1] if coded else rows[-1]
        if len(rows) > 1:
            ambiguous.append(alias)
        chosen[alias] = {
            "event": use,
            "coded": bool(coded),
            "active_reply_rows": len(rows),
            "all_evidence_ids": [e.get("id") for e in rows],
            "uncoded_reply_rows": len(uncoded_rows),
            "uncoded_reply_evidence_ids":
                [e.get("id") for e in uncoded_rows],
        }
    return chosen, ambiguous


def _bounce_rows(active: list[dict]) -> dict:
    """Hard-bounce evidence by alias. inbound-v1 writes reply_class=bounce
    only for permanent failures; an alias with no send receipt is input
    quality, not funnel evidence."""
    by_alias: dict[str, list[dict]] = {}
    for event in active:
        if _field(event, "reply_class") != "bounce":
            continue
        alias = _field(event, "to_alias")
        if not isinstance(alias, str) or not alias:
            continue
        by_alias.setdefault(alias, []).append(event)
    return by_alias


def _money_totals(rows: list[dict]) -> dict:
    totals: dict[str, float] = {}
    for row in rows:
        if row["commitment_type"] not in STRONG_COMMITMENTS:
            continue
        amount = row.get("commitment_amount")
        currency = row.get("commitment_currency")
        if (isinstance(amount, (int, float))
                and not isinstance(amount, bool)
                and math.isfinite(amount)
                and isinstance(currency, str)):
            totals[currency] = round(totals.get(currency, 0.0)
                                     + amount, 2)
    return totals


def report(events: list[dict], venture: str = "aean-beta",
           today=None) -> dict:
    """Build the validation-sprint measurement snapshot from ledger events."""
    day = _today(today)
    active = _active_evidence(events)
    sends = _send_rows(active)
    replies, ambiguous = _reply_rows(active)
    bounces = _bounce_rows(active)

    send_status_counts = {"sent": 0, "dry_run": 0, "unknown": 0}
    rows = []
    aliases = sorted(set(sends) | set(replies) | set(bounces))
    for alias in aliases:
        send_rows = sends.get(alias, [])
        for sr in send_rows:
            send_status_counts[sr["status"]] += 1
        sent_rows = [s for s in send_rows if s["status"] == "sent"]
        sent = bool(sent_rows)
        sent_dates = [s["date"] for s in sent_rows if s["date"]]
        reply = replies.get(alias)
        bounce_rows = bounces.get(alias, [])
        bounced = bool(bounce_rows)
        ev = reply["event"] if reply else {}
        row = {
            "alias": alias,
            "send_receipt": sent,
            "bounced": bounced,
            "contacted": sent and not bounced,
            "bounce_evidence_ids": [e.get("id") for e in bounce_rows],
            "bounce_without_send": bool(bounce_rows and not sent),
            "send_count": len(sent_rows),
            "first_sent": min(sent_dates).isoformat() if sent_dates else None,
            "last_sent": max(sent_dates).isoformat() if sent_dates else None,
            "send_statuses": [s["status"] for s in send_rows],
            "send_evidence_ids": [s["evidence_id"] for s in send_rows],
            "send_source_ids": [s["source_id"] for s in send_rows],
            "replied": reply is not None,
            "reply_coded": bool(reply and reply["coded"]),
            "reply_without_send": bool(reply and not sent),
            "active_reply_rows": reply["active_reply_rows"] if reply else 0,
            "uncoded_reply_rows":
                reply["uncoded_reply_rows"] if reply else 0,
            "uncoded_reply_evidence_ids":
                reply["uncoded_reply_evidence_ids"] if reply else [],
            "problem_confirmed": _field(ev, "problem_confirmed"),
            "pilot_optin": _field(ev, "pilot_optin"),
            "interview_completed": _field(ev, "interview_completed"),
            "commitment_type": _field(ev, "commitment_type") or "unclear",
            "commitment_amount": _field(ev, "commitment_amount"),
            "commitment_currency": _field(ev, "commitment_currency"),
            "workaround": _field(ev, "workaround") or "",
            "cost_time": _field(ev, "cost_time") or "",
            "reply_evidence_id": ev.get("id"),
            "reply_source_id": ev.get("source_id"),
            "reply_evidence_ids": reply["all_evidence_ids"] if reply else [],
            "provenance": {
                name: {k: _field_entry(ev, name).get(k)
                       for k in ("basis", "known_at", "source_id")
                       if _field_entry(ev, name).get(k) is not None}
                for name in CODED_FIELDS if _field_entry(ev, name)
            },
        }
        rows.append(row)

    contacted_rows = [r for r in rows if r["contacted"]]
    reply_rows = [r for r in contacted_rows if r["replied"]]
    uncoded_reply_count = sum(r["uncoded_reply_rows"] for r in reply_rows)
    uncoded_aliases = [r["alias"] for r in reply_rows
                       if r["uncoded_reply_rows"]]
    without_send = [r for r in rows if r["reply_without_send"]]
    send_receipt_rows = [r for r in rows if r["send_receipt"]]
    hard_bounce_rows = [r for r in send_receipt_rows if r["bounced"]]
    bounce_without_send = [r for r in rows if r["bounce_without_send"]]
    interviews = [r for r in reply_rows if r["interview_completed"] is True]
    problem_interviews = [r for r in interviews
                          if r["problem_confirmed"] is True]
    cost_or_workaround = [r for r in problem_interviews
                          if r["workaround"] or r["cost_time"]]
    pilot_optin = [r for r in reply_rows if r["pilot_optin"] is True]
    strong_rows = [r for r in reply_rows
                   if r["commitment_type"] in STRONG_COMMITMENTS]
    strong_after_problem = [r for r in strong_rows
                            if r["problem_confirmed"] is True]
    verbal = [r for r in reply_rows
              if r["commitment_type"] == "verbal_interest"]

    first_dates = [_parse_day(r["first_sent"]) for r in contacted_rows
                   if r.get("first_sent")]
    first_sent = min(first_dates) if first_dates else None
    days_since = (day - first_sent).days if first_sent else None
    horizon_reasons = []
    if len(contacted_rows) >= CONTACTED_HORIZON:
        horizon_reasons.append(f"{CONTACTED_HORIZON} contacted")
    if days_since is not None and days_since >= DAY_HORIZON:
        horizon_reasons.append(f"{DAY_HORIZON} days since first send")
    horizon_due = bool(horizon_reasons)

    weak_access = len(interviews) < WEAK_ACCESS_TALKS
    wrong_problem = len(problem_interviews) < PROBLEM_INTERVIEWS
    no_demand = len(strong_after_problem) < 1
    continue_met = (len(problem_interviews) >= PROBLEM_INTERVIEWS
                    and len(strong_after_problem) >= 1)
    triggered = []
    if horizon_due and not continue_met:
        if weak_access:
            triggered.append("weak_access_or_weak_pain")
        if wrong_problem:
            triggered.append("wrong_problem")
        if no_demand:
            triggered.append("no_demand")

    if not contacted_rows:
        recommendation = "not_started"
    elif not horizon_due:
        recommendation = "collecting_evidence"
    elif continue_met:
        recommendation = "continue_signal_only_not_product_market_fit"
    elif weak_access:
        recommendation = "stop_or_change_segment"
    elif wrong_problem:
        recommendation = "stop_or_change_problem_hypothesis"
    elif no_demand:
        recommendation = "do_not_build_subscription_product"
    else:
        recommendation = "operator_review_required_unclear_evidence"

    unclear_counts = {
        "problem_confirmed": sum(
            1 for r in reply_rows if r["problem_confirmed"] not in (True, False)),
        "pilot_optin": sum(
            1 for r in reply_rows if r["pilot_optin"] not in (True, False)),
        "interview_completed": sum(
            1 for r in reply_rows if r["interview_completed"] not in (True, False)),
        "commitment_type": sum(
            1 for r in reply_rows if r["commitment_type"] in (None, "unclear")),
    }
    ignored_send_evidence = [
        e.get("id") for e in active
        if _field(e, "send_completed") in {"sent", "dry_run", "unknown"}
        and not isinstance(_field(e, "to_alias"), str)]
    ignored_reply_evidence = [
        e.get("id") for e in active
        if _field(e, "reply_class") == "human"
        and not isinstance(_field(e, "to_alias"), str)]

    # momentum: evidence-accumulation facts reconstructed from ledger
    # dates. Facts only — the ledger going quiet is not proof nothing
    # happened (the operator may not have ingested), and accumulation
    # is not proof of progress (evidence can be negative).
    evidence_days = []
    sends_7d = replies_7d = bounces_7d = 0
    for event in active:
        d = _event_day(event)
        if d is None:
            continue
        is_send = _field(event, "send_completed") in \
            {"sent", "dry_run", "unknown"}
        is_reply = _field(event, "reply_class") in ("human", "bounce")
        if not (is_send or is_reply):
            continue
        evidence_days.append(d)
        age = (day - d).days
        if 0 <= age < 7:
            if is_send and _field(event, "send_completed") == "sent":
                sends_7d += 1
            if is_reply:
                if _field(event, "reply_class") == "human":
                    replies_7d += 1
                else:
                    bounces_7d += 1
    # inbox coverage: an inbound evidence row (bounce or reply) is
    # proof the mailbox was inspected up to that day — nothing enters
    # the ledger without ingestion. Silence before the last inbound
    # row is measured; silence after it is unmeasured. With no inbound
    # rows at all, "0 replies" carries no information either way.
    inbound_days = []
    for event in active:
        if _field(event, "reply_class") in ("human", "bounce"):
            d = _event_day(event)
            if d is not None:
                inbound_days.append(d)
    last_inbound = max(inbound_days) if inbound_days else None
    inbox_coverage = {
        "last_inbound_evidence_day": (last_inbound.isoformat()
                                      if last_inbound else None),
        "days_since_inbound_evidence": ((day - last_inbound).days
                                        if last_inbound else None),
        "note": ("inbound evidence is proof of mailbox inspection — "
                 "reply-silence up to the last inbound day is measured "
                 "signal; anything after it is an unmeasured window; "
                 "no inbound rows at all means silence is unmeasured, "
                 "not evidence of absence"),
    }
    momentum = {
        "first_evidence_day": min(evidence_days).isoformat()
            if evidence_days else None,
        "last_evidence_day": max(evidence_days).isoformat()
            if evidence_days else None,
        "days_since_last_evidence": (day - max(evidence_days)).days
            if evidence_days else None,
        "sends_last_7d": sends_7d,
        "replies_last_7d": replies_7d,
        "bounces_last_7d": bounces_7d,
        "as_of": day.isoformat(),
        "note": "accumulation facts only — no new ledger evidence is "
                "not proof nothing happened (replies may be uningested), "
                "and accumulation is not proof of progress",
    }

    return {
        "protocol_id": PROTOCOL,
        "venture": venture,
        "trusted": True,
        "as_of": day.isoformat(),
        "momentum": momentum,
        "inbox_coverage": inbox_coverage,
        "horizon": {
            "contacted_target": CONTACTED_HORIZON,
            "day_target": DAY_HORIZON,
            "due": horizon_due,
            "reasons": horizon_reasons,
            "first_sent": first_sent.isoformat() if first_sent else None,
            "days_since_first_sent": days_since,
        },
        "counts": {
            "contacted_aliases": len(contacted_rows),
            "send_receipt_aliases": len(send_receipt_rows),
            "hard_bounce_aliases": len(hard_bounce_rows),
            "send_events": dict(send_status_counts),
            "replied_aliases": len(reply_rows),
            "uncoded_replies": uncoded_reply_count,
            "reply_without_send_aliases": len(without_send),
            "interviews_completed": len(interviews),
            "problem_confirming_interviews": len(problem_interviews),
            "problem_interviews_with_cost_or_workaround":
                len(cost_or_workaround),
            "pilot_optins": len(pilot_optin),
            "verbal_interest_only": len(verbal),
            "strong_commitments": len(strong_rows),
            "strong_commitments_after_problem_confirm":
                len(strong_after_problem),
        },
        "decision_rule": {
            "weak_access_threshold": WEAK_ACCESS_TALKS,
            "problem_interview_threshold": PROBLEM_INTERVIEWS,
            "strong_commitment_threshold": 1,
            "triggered_stop_screens": triggered,
            "continue_signal_met": continue_met,
            "recommendation": recommendation,
            "interpretation": (
                "operator-coded problem_confirmed is used as the repeated-"
                "pain signal; commitment rows are reported demand signals, "
                "not payment receipts"),
        },
        "reported_commitment_totals": _money_totals(reply_rows),
        "input_quality": {
            "superseded_evidence_ids": len(metrics.superseded_ids(events)),
            "ambiguous_reply_aliases": ambiguous,
            "uncoded_reply_aliases": uncoded_aliases,
            "reply_without_send_aliases": [r["alias"] for r in without_send],
            "bounce_without_send_aliases":
                [r["alias"] for r in bounce_without_send],
            "ignored_send_evidence_ids": ignored_send_evidence,
            "ignored_reply_evidence_ids": ignored_reply_evidence,
            "unclear_counts": unclear_counts,
        },
        "contacts": rows,
        "payment_recorded": False,
        "financial_receipt": False,
        "mutates": False,
        "authorizes": False,
        "decides_for_operator": False,
        "basis": "operator-coded ledger evidence, executed send receipts, "
                 "and hard-bounce evidence only",
    }


def load_report(ventures_dir: str, venture: str = "aean-beta",
                today=None) -> dict:
    view = ledger_read.load_venture(ventures_dir, venture)
    trusted = view.ok
    doc = report(view.events if trusted else [],
                 venture=venture, today=today)
    doc["trusted"] = trusted
    if not trusted:
        doc["decision_rule"]["recommendation"] = "ledger_repair_required"
        doc["decision_rule"]["interpretation"] = (
            "ledger rows remain diagnostics only until integrity and "
            "lifecycle validation pass")
    doc["ledger"] = {"path": str(Path(view.path)),
                     "ok": view.ok,
                     "chain_ok": view.chain.get("ok"),
                     "semantic_ok": view.semantic_verified,
                     "verification_error": view.verification_error,
                     "chain": view.chain,
                     "warnings": view.warnings}
    return doc


def format_text(doc: dict) -> str:
    counts = doc["counts"]
    horizon = doc["horizon"]
    rule = doc["decision_rule"]
    lines = [
        f"validation sprint ({doc['protocol_id']}) — {doc['venture']} "
        f"as of {doc['as_of']}",
        f"contacted {counts['contacted_aliases']}/"
        f"{horizon['contacted_target']} "
        f"({counts['send_receipt_aliases']} send receipts, "
        f"{counts['hard_bounce_aliases']} hard bounce"
        f"{'s' if counts['hard_bounce_aliases'] != 1 else ''}); "
        f"replies {counts['replied_aliases']}; "
        f"interviews {counts['interviews_completed']}; "
        f"problem-positive interviews {counts['problem_confirming_interviews']}; "
        f"strong commitments after problem confirmation "
        f"{counts['strong_commitments_after_problem_confirm']}",
        f"horizon due: {horizon['due']}"
        + (f" ({', '.join(horizon['reasons'])})" if horizon["reasons"] else ""),
        f"recommendation: {rule['recommendation']}",
        f"triggered stop screens: {', '.join(rule['triggered_stop_screens']) or 'none'}",
        "payment recorded: false — commitments are reported demand signals, not receipts",
    ]
    if doc.get("trusted") is False:
        ledger = doc.get("ledger") or {}
        lines.insert(
            1, "ledger untrusted: "
            f"chain={ledger.get('chain_ok')} "
            f"semantics={ledger.get('semantic_ok')} "
            f"({ledger.get('verification_error') or 'verification failed'})")
    iq = doc["input_quality"]
    quality = []
    if counts["uncoded_replies"]:
        quality.append(f"{counts['uncoded_replies']} uncoded reply(ies)")
    if iq["ambiguous_reply_aliases"]:
        quality.append("ambiguous active replies: "
                       + ",".join(iq["ambiguous_reply_aliases"]))
    if iq["reply_without_send_aliases"]:
        quality.append("reply without send: "
                       + ",".join(iq["reply_without_send_aliases"]))
    if iq["bounce_without_send_aliases"]:
        quality.append("bounce without send: "
                       + ",".join(iq["bounce_without_send_aliases"]))
    unclear = iq["unclear_counts"]
    if any(unclear.values()):
        quality.append("unclear fields: " + ", ".join(
            f"{k}={v}" for k, v in unclear.items() if v))
    if quality:
        lines.append("input quality: " + "; ".join(quality))
    return "\n".join(lines)
