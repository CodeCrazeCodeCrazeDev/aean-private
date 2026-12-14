"""venture-decision-report-v1 -- Gate-1 operator decision report.

Reads a venture's hash-chained JSONL ledger and emits one artifact an
operator can sign off on: venture summary, evidence table (basis +
known_at + source), one decision card per proposal (hypothesis,
preregistered prediction vs realized result, alternatives, cost cap,
failure modes, what-would-change, stop rule, permissions, review
status), the recommended next action, and a sign-off block.

No actions are taken; this is a read-only report over observed data.
Every field carries its ledger basis -- predicted/inferred/simulated
values are never presented as observed.

Usage:
    PYTHONPATH=. python scripts/venture_decision_report.py \
        --venture reply-time [--out data/decision_report.md]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ops.ledger_read import VID_RE  # noqa: E402
from ops.ledger_read import load as ledger_view_load  # noqa: E402

LEDGER = "data/ventures/{vid}.jsonl"


def load_ledger(path):
    view = ledger_view_load(path)
    return view.events, view.ok


def _pending_marketplace(db_path: str, venture: str, *,
                         principal_id: str | None = None) -> list:
    """Pending approval items for the venture — read-only. A missing
    db or unknown venture is an honest empty list; a store that
    exists but errors must propagate — pending approvals may never
    render as absent just because the queue is unreadable."""
    import os
    if not db_path or not os.path.exists(db_path):
        return []
    from ops.kernel import Operator
    op = Operator(db_path)
    try:
        row = op.db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (venture,)).fetchone()
        if row is None:
            return []
        op.require_tenant_read(row["id"], principal_id, "process")
        return [dict(r) for r in op.db.execute(
            "SELECT id,kind,requested_by FROM pending_items "
            "WHERE venture_id=? AND status='pending' "
            "ORDER BY id", (row["id"],))]
    finally:
        op.db.close()


def marketplace_lines(mdir: str, db_path: str,
                      venture: str, *,
                      principal_id: str | None = None) -> list:
    """Optional 'Marketplace & approvals' section — read-only over the
    catalog dir and kernel queue. Returns [] when there's nothing to
    show, so ventures without a marketplace see no change."""
    import os
    health = None
    health_error = None
    try:
        if os.path.isdir(mdir):
            from scripts.sleep_cycle import stage_marketplace
            health = stage_marketplace(mdir)
    except Exception as e:
        health = None
        health_error = str(e)[:160]
    pending_error = None
    try:
        pending = _pending_marketplace(db_path, venture,
                                       principal_id=principal_id)
    except Exception as e:
        pending = None
        pending_error = str(e)[:160]
    if (health is None or not health.get("present")) and not pending \
            and pending_error is None and health_error is None:
        return []
    L = ["", "## Marketplace & approvals", ""]
    if health and health.get("present"):
        bs = health.get("packages_by_state", {})
        bits = ", ".join(f"{k} {v}" for k, v in sorted(bs.items()))
        L.append(f"- catalog `{mdir}`: packages — {bits or 'none'}; "
                 f"{health.get('claims_invalidating', 0)} "
                 "invalidating claims; "
                 f"{len(health.get('listed_with_stale_deps', []))} "
                 "listed with stale deps")
        wo = health.get("work_orders_by_state", {})
        if wo:
            L.append("- work orders: " + ", ".join(
                f"{k} {v}" for k, v in sorted(wo.items())))
        q = health.get("quotes_by_status", {})
        if q:
            L.append("- quotes: " + ", ".join(
                f"{k} {v}" for k, v in sorted(q.items())))
        d = health.get("disputes", {})
        if d.get("open"):
            L.append(f"- open disputes: {d['open']}")
        if health.get("errors"):
            L.append(f"- catalog errors: {len(health['errors'])}")
    if pending:
        L.append("- pending approvals: " + ", ".join(
            f"#{i['id']} {i['kind']}" for i in pending))
    if pending_error is not None:
        L.append(f"- pending approvals unreadable: {pending_error}")
    if health_error is not None:
        L.append(f"- catalog scan unreadable: {health_error}")
    return L


def metric_power_lines(venture: str,
                       ventures_dir: str = "data/ventures") -> list:
    """Optional statistical-precision screen for ventures with a metrics
    registry. Read-only; absent registries render no section. The screen is
    a lifecycle-aware planning audit over preregistered design fields, not
    observed power and not authorization to close or act. Untrusted ledger
    proposals are not consumed as preregistrations."""
    import os
    registry = os.path.join(ventures_dir, f"{venture}-metrics.json")
    if not os.path.exists(registry):
        return []
    try:
        from scripts.venture_metric_power_audit import scan
        audit = scan(ventures_dir, venture)
        rows = audit.get("rows", [])
    except Exception as e:
        return ["", "## Statistical adequacy screen", "",
                f"- metric registry unreadable: {type(e).__name__}: {str(e)[:160]}"]
    if not rows:
        return []
    L = ["", "## Statistical adequacy screen", "",
         "- contract `metric-power-audit-v1`: planning Wilson width at the "
         "preregistered predicted rate versus the support/weaken threshold span",
         "- `min_n` below means registered minimum count, not derived statistical power",
         "- width/span is a coarse screening heuristic — neither necessary nor "
         "sufficient for exact decision resolution; the nearest-threshold "
         "half-width column is the stricter location-aware diagnostic",
         "- this is not power, statistical adequacy approval, evidence of an "
         "effect, or permission to close or act",
         "",
         "| metric | state | screen | min n | width at min n | threshold span | n width<=span | n halfwidth<=nearest |",
         "|---|---|---|---:|---:|---:|---:|---:|"]
    for row in rows:
        def fmt(key):
            value = row.get(key)
            return f"{value:.3f}" if isinstance(value, (int, float)) else "—"
        n_target = row.get("n_for_wilson_width_lte_threshold_span")
        n_nearest = row.get("n_for_halfwidth_lte_nearest_threshold_distance")
        L.append(f"| `{row.get('metric')}` | {row.get('proposal_state')} | "
                 f"{row.get('status')} | {row.get('min_n') or '—'} | "
                 f"{fmt('wilson_width_at_min_n')} | {fmt('threshold_span')} | "
                 f"{n_target or '—'} | {n_nearest or '—'} |")
    return L


def metric_dependency_context(venture: str,
                              ventures_dir: str = "data/ventures") -> dict:
    """Read-only denominator evidence-supply context by metric id.

    Returns a metric-to-dependency mapping when the scan is trusted. Scan
    failure returns a reserved ``_scan_error`` entry so the caller can disclose
    that dependency wording is missing; absence must never be rendered as proof
    that a dependency does not exist. This is present-tense measurement context
    only."""
    try:
        from ops.learning_readiness import scan
        readiness = scan(ventures_dir, venture)
    except Exception as exc:
        return {"_scan_error":
                f"{type(exc).__name__}: {str(exc)[:160]}"}
    if not readiness.get("available") or readiness.get("ledger_untrusted"):
        reason = readiness.get("reason") or             "learning readiness unavailable or ledger untrusted"
        return {"_scan_error": reason}
    return {row.get("metric"): row.get("dependency")
            for row in readiness.get("metrics") or []
            if row.get("metric") and row.get("dependency")}


def _closed_shared_metrics(dep: dict | None) -> list[str]:
    if not dep or dep.get("feeding_evidence_count") != 0:
        return []
    return [str(s.get("metric")) for s in dep.get("shared_with") or []
            if s.get("state") == "closed" and s.get("metric")]


def report(recs, chain_ok, vid, extra_lines=None, dependency_context=None):
    v = next(r for r in recs if r["kind"] == "venture")
    ev = {r["id"]: r for r in recs if r["kind"] == "evidence"}
    props = [r for r in recs if r["kind"] == "proposal"]
    reviews = {r["proposal_id"]: r for r in recs if r["kind"] == "review"}
    results = {r["proposal_id"]: r for r in recs if r["kind"] == "result"}
    arts = [r for r in recs if r["kind"] == "artifact"]

    L = [f"# Decision report — venture `{vid}`", ""]
    L.append(f"- ledger: `{LEDGER.format(vid=vid)}` ({len(recs)} records), "
             f"hash chain **{'VERIFIED' if chain_ok else 'BROKEN'}**")
    L.append(f"- created: {v['created_at'][:10]} · business type: "
             f"{v.get('business_type', '?')} · generated from observed "
             "records only (no simulated fields presented as fact)")
    L.append("")

    L.append("## Evidence base")
    L.append("")
    L.append("| id | basis | known_at | source | claim |")
    L.append("|---|---|---|---|---|")
    for e in ev.values():
        L.append(f"| `{e['id']}` | {e['basis']} | {e.get('known_at','?')} "
                 f"| {e.get('source_id','?')} | {e['claim'][:110]} |")
    L.append("")

    L.append("## Decision cards")
    for p in props:
        rv, rs = reviews.get(p["id"]), results.get(p["id"])
        L.append("")
        L.append(f"### `{p['id']}` — metric `{p['metric']}`")
        L.append(f"**Hypothesis:** {p['hypothesis']}")
        L.append("")
        pred = p.get("predicted_value")
        line = f"- preregistered prediction: **{pred}** "
        if rs:
            line += (f"→ realized **{rs['metric_value']}** "
                     f"({rs.get('source_id','?')}, observed "
                     f"{rs.get('observed_at','?')}) — "
                     f"error {abs(rs['metric_value']-pred):.2f}")
        else:
            line += "→ **awaiting real result**"
        L.append(line)
        L.append(f"- alternatives: {'; '.join(p.get('alternatives', []))}")
        L.append(f"- cost cap: ${p.get('cost_cap', 0)} (approved: "
                 f"${rv['approved_budget'] if rv else '—'})")
        if p.get("failure_modes"):
            L.append(f"- failure modes: {'; '.join(p['failure_modes'])}")
        if p.get("what_would_change"):
            L.append(f"- would change decision if: {p['what_would_change']}")
        L.append(f"- stop rule: {p.get('stop_rule', '—')}")
        design = p.get("experimental_design")
        if design:
            L.append(f"- assignment: {design.get('assignment_type')} · "
                     f"estimand: {design.get('estimand')}")
            L.append(f"- analysis population: {design.get('analysis_population')}")
            if design.get("assignment_type") == "randomized":
                control = design.get("negative_control", {})
                L.append(f"- assignment rule: {design.get('assignment_rule')} · "
                         f"log: {design.get('assignment_log_ref')}")
                L.append(f"- delivery/attrition: {design.get('delivery_measurement')} / "
                         f"{design.get('attrition_policy')}")
                L.append(f"- negative control: {control.get('type', '—')}")
            else:
                L.append(f"- confounding control: {design.get('confounding_control')}")
                control = design.get("negative_control")
                if control:
                    L.append(f"- negative control: {control.get('type', '—')}")
            L.append("- design status: preregistered declaration only; not proof that assignment or delivery occurred")
        L.append(f"- evidence: "
                 + ", ".join(f"`{i}`" for i in p.get("evidence_ids", [])))
        st = ("APPROVED by " + rv["reviewer"]
              if rv and rv.get("approved") else "not yet approved")
        L.append(f"- review: **{st}** · permissions: "
                 f"{p.get('permissions_needed') or ['none recorded']}")
        L.append(f"- linked artifacts: "
                 + ", ".join(a.get("request_id", a["id"])[:40]
                             for a in arts
                             if a.get("proposal_id") == p["id"]) or "none")

    open_p = [p for p in props if p["id"] not in results
              and reviews.get(p["id"], {}).get("approved")]
    L += ["", "## Recommended next action", ""]
    if open_p:
        dependency_context = dependency_context or {}
        for p in open_p:
            dep = dependency_context.get(p["metric"])
            closed_shared = _closed_shared_metrics(dep)
            if closed_shared:
                names = ", ".join(f"`{name}`" for name in closed_shared)
                L.append(
                    f"- `{p['id']}`: approved `{p['metric']}` measurement "
                    "remains open, but its denominator currently has 0 "
                    "feeding events and shares an evidence selector with "
                    f"closed upstream metric(s) {names}. This does not "
                    "make future evidence impossible, does not close or "
                    "rewrite the conditional metric, and does not "
                    "authorize outreach; passive waiting does not create "
                    "new evidence. Operator choices include waiting for "
                    "late replies within the preregistered stop rule, "
                    "separately approving a new upstream evidence-collection "
                    "experiment, or explicitly dispositioning this "
                    "conditional metric.")
            else:
                L.append(f"- `{p['id']}`: operator executes approved "
                         f"{p['metric']} experiment — {p['stop_rule']}; "
                         "log each send/reply per the operator checklist, "
                         "then re-run this report to compare realized vs "
                         "preregistered prediction.")
    else:
        L.append("- no approved-open proposals; draft the next "
                 "experiment or close the venture.")
    if extra_lines:
        L += extra_lines
    L += ["", "## Operator sign-off", "",
          "- [ ] I reviewed the evidence table and every claim's basis",
          "- [ ] predictions shown are preregistered, not post-hoc",
          "- [ ] I approve the recommended next action / will send "
          "outreach myself", "", "Signature: ______  Date: ______"]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--marketplace", default="data/marketplace")
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args()
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    path = LEDGER.format(vid=args.venture)
    recs, ok = load_ledger(path)
    extra = marketplace_lines(args.marketplace, args.db,
                              args.venture, principal_id=args.principal)
    extra += metric_power_lines(args.venture)
    dependency_context = metric_dependency_context(args.venture)
    if dependency_context.get("_scan_error"):
        extra += ["", "## Conditional denominator dependencies", "",
                  "- dependency scan unavailable: "
                  f"{dependency_context['_scan_error']}; absence of "
                  "dependency wording is not evidence of independence"]
    md = report(recs, ok, args.venture, extra_lines=extra,
                dependency_context=dependency_context)
    out = args.out or f"data/ventures/{args.venture}-decision-report.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"[report] {out} | chain {'VERIFIED' if ok else 'BROKEN'} "
          f"| {len(recs)} records")


if __name__ == "__main__":
    main()
