"""weekly_report -- one-page operator report for a venture
(weekly-report-v1). Writes data/ventures/<v>-weekly-<ISO week>.md.
Read-only over ledger + kernel + private stores.

    PYTHONPATH=. python scripts/weekly_report.py --venture aean-beta \
        --db data/kernel-beta.sqlite --private data/private
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.founder_tick import tick  # noqa: E402
from ops.ledger_read import VID_RE, load_venture  # noqa: E402
from ops.metrics import compute, load_registry  # noqa: E402


def build(args) -> dict:
    view = load_venture(args.ventures_dir, args.venture)
    registry_path = os.path.join(
        args.ventures_dir, f"{args.venture}-metrics.json")
    registry = (load_registry(registry_path)
                if os.path.exists(registry_path) else [])
    validation = None
    if registry:
        from ops.validation_sprint import applies, report
        if applies(registry):
            validation = report(view.events, venture=args.venture)
    pending, spend, op_minutes = [], 0.0, 0.0
    op, vid = None, None
    raw_book = None
    try:
        if args.db and os.path.exists(args.db):
            from ops.kernel import Operator
            from ops.approvals import Approvals
            op = Operator(args.db)
            row = op.db.execute(
                "SELECT id FROM ventures WHERE name=?",
                (args.venture,)).fetchone()
            if row:
                vid = row["id"]
                op.require_tenant_read(vid, getattr(args, "principal", None), "venture")
                appr = Approvals(op)
                pending = appr.pending(vid, principal_id=getattr(args, "principal", None))
                hist = appr.history(vid, principal_id=getattr(args, "principal", None))
                op_minutes = round(sum(
                    (h["decision_seconds"] or 0) for h in hist) / 60, 1)
                op.require_tenant_read(vid, getattr(args, "principal", None), "process")
                r = op.db.execute(
                    "SELECT COALESCE(SUM(actual_cost),0) s FROM "
                    "tool_receipts WHERE venture_id=?", (vid,)).fetchone()
                spend = r["s"] or 0.0
        ctx = {"ledger": view, "registry": registry, "pending": pending}
        if validation:
            ctx["validation_sprint"] = validation
        contacts_db = os.path.join(args.private, "contacts.sqlite")
        if os.path.exists(contacts_db):
            from ops.contacts import ContactBook
            raw_book = ContactBook(contacts_db)
            book = raw_book
            if op is not None:
                from ops.tenant_contacts import TenantContactBridge
                book = TenantContactBridge(op, raw_book).scoped_or_legacy(
                    vid if vid is not None else -1, getattr(args, "principal", None),
                    expected_label=args.venture)
            contacts = book.list(args.venture)
            ctx["contacts"] = {
                "total": len(contacts),
                "eligible": sum(1 for c in contacts
                                if not c.get("suppressed")),
                "suppressed": sum(1 for c in contacts
                                  if c.get("suppressed"))}
            raw_book.close()
            raw_book = None
        if op is not None:
            if vid is not None:
                from ops.selection_closeout import followups_due
                ctx["selection_followups"] = followups_due(
                    op, vid, principal_id=getattr(args, "principal", None))
            from ops.operator_time import totals as _time_totals
            ctx["operator_time"] = _time_totals(
                op, vid, principal_id=getattr(args, "principal", None))
            op.db.close()
            op = None
        from ops import venture_lifecycle as vl
        lifecycle = vl.project_venture(
            args.ventures_dir, args.venture,
            kernel_db=(args.db if args.db and os.path.exists(args.db)
                       else None),
            marketplace_dir=(args.marketplace
                             if getattr(args, "marketplace", None)
                             and os.path.isdir(args.marketplace) else None))
        ctx["lifecycle"] = lifecycle
        from ops.self_development import scan as _self_dev
        ctx["self_development"] = _self_dev(
            args.ventures_dir,
            kernel_db=(args.db if args.db and os.path.exists(args.db)
                       else None),
            marketplace_dir=(getattr(args, "marketplace", None)
                             if getattr(args, "marketplace", None)
                             and os.path.isdir(args.marketplace)
                             else None))
        # Measurement must never crash the report — and an unreadable
        # measurement must never render as absent. `available: False`
        # plus an `unreadable` note keeps the failure visible.
        try:
            from ops.learning_readiness import scan as _lr_scan
            ctx["learning_readiness"] = _lr_scan(
                args.ventures_dir, args.venture)
        except Exception as e:
            ctx["learning_readiness"] = {
                "available": False, "unreadable": str(e)[:160]}
        try:
            from ops.economic_evidence import scan as _econ_scan
            model_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "data", "economics",
                "software_selection_economic_model_v1.json")
            if os.path.exists(model_path):
                ctx["economic_evidence"] = _econ_scan(
                    model_path,
                    kernel_db=(args.db if args.db and os.path.exists(args.db)
                               else None),
                    ventures_dir=args.ventures_dir)
        except Exception as e:
            ctx["economic_evidence"] = {
                "available": False, "unreadable": str(e)[:160]}
        recs = tick(ctx)
        from scripts.sleep_cycle import stage_marketplace
        mkt = stage_marketplace(getattr(args, "marketplace",
                                        "data/marketplace"))
        from ops.decision_corpus import collect as _corpus
        corpus = _corpus(args.ventures_dir)
        try:
            from ops.calibration import scan as _cal_scan
            calibration = _cal_scan(args.ventures_dir)
        except Exception:  # measurement must never crash the report
            calibration = {"available": False}
        return {"view": view, "registry": registry, "recs": recs,
                "validation_sprint": validation,
                "pending": pending, "spend": spend,
                "op_minutes": op_minutes,
                "contacts": ctx.get("contacts", {}),
                "marketplace": mkt, "lifecycle": lifecycle,
                "self_development": ctx.get("self_development"),
                "learning_readiness": ctx.get("learning_readiness"),
                "economic_evidence": ctx.get("economic_evidence"),
                "operator_time": ctx.get("operator_time"),
                "corpus": corpus,
                "calibration": calibration,
                "args": args}
    finally:
        if raw_book is not None:
            raw_book.close()
        if op is not None:
            op.db.close()

def render(data: dict) -> str:
    view, recs = data["view"], data["recs"]
    s = view.summary()
    week = time.strftime("%Y-W%W", time.gmtime())
    lines = [f"# {s['venture_id']} weekly report — {week}",
             "",
             f"Chain: {'OK' if s['chain_ok'] else 'BROKEN'} "
             f"({s['chain_checked']} events verified)",
             "",
             "## Observed counts", ""]
    for mid, comp in recs["computed"].items():
        n = "n/a" if comp["n"] is None else comp["n"]
        val = ("—" if comp["value"] is None
               else f"{comp['value']:.2f}")
        lines.append(
            f"- **{mid}**: {comp['k']}/{n} → {val}"
            + (f" (wilson [{comp['wilson_lo']:.2f},"
               f"{comp['wilson_hi']:.2f}])"
               if comp["wilson_lo"] is not None else "")
            + (" — denominator caveat: count only"
               if comp["denominator_missing"] else "")
            + (" — underpowered" if comp["underpowered"] else ""))
    sprint = data.get("validation_sprint")
    if sprint:
        sc = sprint["counts"]
        hz = sprint["horizon"]
        rule = sprint["decision_rule"]
        iq = sprint["input_quality"]
        bounce_txt = (
            f" ({sc.get('hard_bounce_aliases')} hard bounce(s) excluded)"
            if sc.get("hard_bounce_aliases") else "")
        lines += ["", "## Validation sprint", "",
                  f"- contacted {sc['contacted_aliases']}/"
                  f"{hz['contacted_target']}{bounce_txt}; replies "
                  f"{sc['replied_aliases']}; interviews "
                  f"{sc['interviews_completed']}; problem-positive "
                  f"interviews {sc['problem_confirming_interviews']}; "
                  "strong commitments after problem confirmation "
                  f"{sc['strong_commitments_after_problem_confirm']}",
                  f"- horizon due: {hz['due']}"
                  + (f" ({', '.join(hz['reasons'])})"
                     if hz["reasons"] else "")
                  + f"; recommendation: {rule['recommendation']}",
                  "- payment recorded: false — commitments are demand "
                  "signals, not receipts"]
        mm = sprint.get("momentum") or {}
        if mm.get("days_since_last_evidence") is not None:
            lines.append(
                f"- momentum: last evidence "
                f"{mm['days_since_last_evidence']}d ago "
                f"({mm.get('last_evidence_day')}); sends 7d "
                f"{mm.get('sends_last_7d')}, human replies 7d "
                f"{mm.get('replies_last_7d')}, bounces 7d "
                f"{mm.get('bounces_last_7d')} — quiet ledger is not "
                "proof nothing happened")
        quality = []
        if sc["uncoded_replies"]:
            quality.append(f"uncoded replies {sc['uncoded_replies']}")
        if iq["reply_without_send_aliases"]:
            quality.append("reply without send: "
                           + ",".join(iq["reply_without_send_aliases"]))
        if iq["ambiguous_reply_aliases"]:
            quality.append("ambiguous active replies: "
                           + ",".join(iq["ambiguous_reply_aliases"]))
        unclear = iq["unclear_counts"]
        if any(unclear.values()):
            quality.append("unclear fields: " + ", ".join(
                f"{k}={v}" for k, v in sorted(unclear.items()) if v))
        if quality:
            lines.append("- input quality: " + "; ".join(quality))
    ee = data.get("economic_evidence") or {}
    ot = data.get("operator_time") or {}
    if ee.get("available") or ot.get("available"):
        lines += ["", "## Economics", ""]
    if ee.get("available"):
        ec = ee.get("status_counts") or {}
        lines.append(
            f"- economic inputs measurable-now: "
            f"{ec.get('measurable_now', 0)}/{ee.get('input_count')} "
            f"({ec.get('blocked', 0)} blocked, "
            f"{ec.get('partial_measurement_active', 0)} partial, "
            f"{ec.get('infrastructure_gap', 0)} infrastructure gap) — "
            "upgrades operator-gated, scan is read-only")
        if ee.get("infrastructure_gaps"):
            lines.append("- measurement gaps: " + "; ".join(
                g[:90] for g in ee["infrastructure_gaps"]))
    if data.get("op_minutes"):
        lines.append(
            f"- approval decision minutes (measured): "
            f"{data['op_minutes']}")
    if ot.get("available"):
        if ot.get("by_activity"):
            bits = ", ".join(
                f"{k} {int(round(v['minutes']))}"
                for k, v in sorted(ot["by_activity"].items()))
            lines.append(
                f"- self-reported minutes ({ot.get('basis')}): {bits}")
        else:
            lines.append(
                "- self-reported minutes: none recorded yet — "
                "scripts/record_operator_time.py is the feed")
    lines += ["", "## Predicted vs realized", ""]
    any_result = False
    cal = (data.get("calibration") or {})
    cal_by_proposal = {}
    if cal.get("available"):
        for row in cal.get("pairs", ()):
            if row.get("proposal_id"):
                cal_by_proposal[row["proposal_id"]] = row.get("classification")
    for p in view.proposals():
        if p.result:
            any_result = True
            realized = p.result.get("metric_value")
            err = (f"{p.prediction_error:+.3f}"
                   if p.prediction_error is not None else "n/a")
            cls = cal_by_proposal.get(p.event.get("id"))
            if cls == "same_day_verification":
                note = (" [same_day_verification — closed within 24h of "
                        "prediction; not forecasting evidence]")
            elif cls == "forward_window":
                note = (" [forward_window — >=24h separation verifiable; "
                        "a genuine prospective pair]")
            elif cls == "unverifiable_order":
                note = (" [unverifiable_order — temporal ordering cannot "
                        "be established]")
            else:
                note = ""
            lines.append(
                f"- `{p.event.get('id')}` {p.event.get('metric')}: "
                f"predicted {p.event.get('predicted_value')}, "
                f"realized {realized if realized is not None else '—'} "
                f"(err {err}){note}")
    if not any_result:
        lines.append("- none yet — no metric has closed")
    lines += ["", "## Approvals", ""]
    if data["pending"]:
        for p in data["pending"]:
            lines.append(f"- pending #{p['id']} `{p['kind']}` "
                         f"hash {p['payload_hash'][:12]}…")
    else:
        lines.append("- no pending items")
    mkt = data.get("marketplace") or {}
    lines += ["", "## Marketplace", ""]
    if mkt.get("present"):
        bs = mkt.get("packages_by_state", {})
        bits = ", ".join(f"{k} {v}" for k, v in sorted(bs.items()))
        lines.append(f"- packages: {bits or 'none'}; "
                     f"{mkt.get('claims_invalidating', 0)} "
                     "invalidating claims")
        wo = mkt.get("work_orders_by_state", {})
        if wo:
            lines.append("- work orders: " + ", ".join(
                f"{k} {v}" for k, v in sorted(wo.items())))
        q = mkt.get("quotes_by_status", {})
        if q:
            lines.append("- quotes: " + ", ".join(
                f"{k} {v}" for k, v in sorted(q.items())))
        d = mkt.get("disputes", {})
        if d.get("open"):
            lines.append(f"- open disputes: {d['open']}")
        stale = mkt.get("listed_with_stale_deps", [])
        if stale:
            lines.append("- listed w/ stale deps: " + ", ".join(
                p["package"] for p in stale))
    else:
        lines.append("- no catalog")
    lc = data.get("lifecycle")
    lines += ["", "## Venture lifecycle", ""]
    if lc:
        lines.append(f"- position: **{lc['position']}** — "
                     f"next: {lc['next_step']}")
        for sid, st in lc["stages"].items():
            lines.append(f"  - {sid}: {st['coverage']}")
        if lc.get("contract_errors"):
            lines.append("  - contract warnings: " +
                         "; ".join(lc["contract_errors"]))
    else:
        lines.append("- projection unavailable")
    sd = data.get("self_development") or {}
    agenda = sd.get("agenda") or []
    lines += ["", "## Self-development", ""]
    if agenda:
        for item in agenda[:8]:
            lines.append(
                f"- [{item.get('priority')}] "
                f"{item.get('summary', '')} — "
                f"{item.get('what_would_change_it', '')}")
        if len(agenda) > 8:
            lines.append(f"- … {len(agenda) - 8} more item(s)")
    else:
        lines.append("- no agenda items (scan unavailable or empty)")
    lines += ["", "## Recommendations (founder-tick-v1)", ""]
    for c in recs["cards"]:
        lines.append(f"- **[{c['kind']}]** {c['title']} — {c['detail']}")
    if not recs["cards"]:
        lines.append("- no cards — nothing new to recommend")
    corpus = data.get("corpus") or {}
    if corpus:
        g = corpus.get("gate", {})
        comp = ""
        if "forward_window_outcomes" in corpus:
            comp = (f" — composition: "
                    f"{corpus.get('forward_window_outcomes', 0)} "
                    "forward-valid, "
                    f"{corpus.get('same_day_verification_outcomes', 0)}"
                    " same-day verification; only forward rows are "
                    "temporally valid training signal")
        lines += ["", "## Decision corpus (S6 gate)", "",
                  f"- {corpus.get('decisions_with_outcomes', 0)} "
                  f"decisions with outcomes across "
                  f"{corpus.get('ventures', 0)} ventures "
                  f"(gate: {g.get('required_decisions_with_outcomes')} "
                  f"/ {g.get('required_ventures')}; "
                  f"met: {g.get('met')})" + comp, ""]
    lines += ["", "## Operator load & spend", "",
              f"- operator decision time: {data['op_minutes']} min "
              "(decide() calls)",
              f"- recorded tool spend: ${data['spend']:.2f}",
              ""]
    if data["contacts"]:
        c = data["contacts"]
        lines += ["## Contacts", "",
                  f"- {c['total']} total, {c['eligible']} eligible, "
                  f"{c['suppressed']} suppressed", ""]
    if view.warnings or s["unknown_bases"]:
        lines += ["## Risks / warnings", ""]
        for w in view.warnings:
            lines.append(f"- {w}")
        for u in s["unknown_bases"]:
            lines.append(f"- unknown basis {u.get('basis')} on "
                         f"{u.get('kind')} {u.get('id')}")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--marketplace", default="data/marketplace")
    ap.add_argument("--out", default=None)
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args(argv)
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    text = render(build(args))
    week = time.strftime("%Y-W%W", time.gmtime())
    out = args.out or os.path.join(
        args.ventures_dir, f"{args.venture}-weekly-{week}.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
