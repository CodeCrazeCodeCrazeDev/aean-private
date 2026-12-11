"""self-development-v1 — read-only scan of what the system should
build next to develop itself toward self-sustaining economic
intelligence.

Every other self-* module measures or decides one thing
(selfmodel predicts behavior, self_improve runs improvement
experiments, venture_viability places one venture on the
self-funding ladder, decision_corpus counts real outcomes toward
the S6 gate). This module is the composition: it reads those
surfaces and emits ONE ranked agenda — the machine's honest,
evidence-bound answer to "what should I work on next?"

Agenda derivation is mechanical, not learned:

  p0  improvement_debt   — pending self-improvement candidates at
                           the SelfImproveLoop cap block ALL new
                           proposals; must be decided first
  p1  venture:<name>     — each non-demo venture's next rung on the
                           viability ladder, nearest-to-self-funding
                           first (recorded receipts only)
  p2  improvement_uninitialized — self_improve schema absent on the
                           kernel: the improvement pipeline has never
                           been initialized (capability sensing has
                           not run)
  p2  corpus_gate        — progress toward the S6 decision corpus
                           gate (500 outcomes / 20 ventures)
  p2  capability_coverage— the 20-domain entrepreneurial catalog:
                           how much is implemented vs human-dependent

Everything is read-only: venture JSONL reads, kernel sqlite opened
mode=ro, catalog constants. Missing stores report ``available:
False`` — never invented numbers. ``mutates``, ``authorizes`` and
``self_promotion`` are structurally False: this scan recommends
work, it cannot do work, grant authority, or promote itself.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from . import decision_corpus, venture_viability

PROTOCOL = "self-development-v1"

_IMPROVE_TABLES = ("capability_gaps", "improvement_candidates",
                   "capabilities", "delta_reports")
_PENDING = ("proposed", "contracted", "canary")


def _ro_connection(kernel_db) -> tuple[sqlite3.Connection | None, bool]:
    """Open kernel_db read-only. Accepts a path or an existing
    connection (left open, caller does not own it). Returns
    (connection, owned)."""
    if kernel_db is None:
        return None, False
    if isinstance(kernel_db, sqlite3.Connection):
        return kernel_db, False
    path = Path(kernel_db)
    if not path.is_file():
        return None, False
    uri = "file:" + path.as_posix() + "?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True), True
    except sqlite3.Error:
        return None, False


def _excluded(name: str) -> bool:
    return any(name == ex or name.startswith(ex + "-")
               for ex in decision_corpus.EXCLUDE_VENTURES)


def _improvement_state(con: sqlite3.Connection | None,
                       milestones=None) -> dict:
    """SelfImproveLoop tables if present in this kernel. Absent
    schema is reported, never assumed empty."""
    if con is None:
        return {"available": False,
                "reason": "no kernel db"}
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    except sqlite3.Error as exc:
        return {"available": False,
                "reason": type(exc).__name__}
    if not {"capability_gaps", "improvement_candidates"} <= tables:
        return {"available": False,
                "reason": "self_improve schema absent"}
    open_gaps = con.execute(
        "SELECT COUNT(*) AS c FROM capability_gaps "
        "WHERE status='open'").fetchone()[0]
    by_status = {}
    for r in con.execute(
            "SELECT status, COUNT(*) c FROM improvement_candidates "
            "GROUP BY status"):
        by_status[r[0]] = r[1]
    pending = sum(by_status.get(s, 0) for s in _PENDING)
    pending_rows = []
    if pending:
        contracted = ({"eval_contracts"} <= tables
                      and {r[0] for r in con.execute(
                          "SELECT DISTINCT candidate_id FROM eval_contracts")}
                      or set())
        delta = ({"delta_reports"} <= tables
                 and {r[0] for r in con.execute(
                     "SELECT DISTINCT candidate_id FROM delta_reports")}
                 or set())
        canary = ({"canary_results"} <= tables
                  and {r[0] for r in con.execute(
                      "SELECT DISTINCT candidate_id FROM canary_results")}
                  or set())
        marks = ",".join("?" for _ in _PENDING)
        for r in con.execute(
                "SELECT c.id, c.status, c.hypothesis, c.falsifiers, "
                "g.capability FROM improvement_candidates c LEFT JOIN "
                "capability_gaps g ON g.id=c.gap_id WHERE c.status IN "
                f"({marks}) ORDER BY c.id", _PENDING):
            text = ((r[2] or "") + "\n" + (r[3] or "")).lower()
            bootstrap = ("produce the first real-basis record" in text
                         or "real-basis ledger row" in text)
            dep = _UPSTREAM_DEPENDENCIES.get(r[4] or "")
            row = {
                "id": r[0], "status": r[1], "capability": r[4],
                "evidence_bootstrap": bootstrap,
                "missing_eval_contract": r[0] not in contracted,
                "with_delta_report": r[0] in delta,
                "with_canary_result": r[0] in canary}
            if dep is not None:
                row["upstream_dependency"] = dep[0]
                if milestones is not None:
                    key = dep[1]
                    val = milestones.get(key)
                    row["upstream_met"] = (bool(val) if val is not None
                                           else None)
                    row["upstream_measurement"] = {
                        "milestone": key, "measured": val}
                else:
                    row["upstream_met"] = None
            pending_rows.append(row)
    review = {
        "total": len(pending_rows),
        "evidence_bootstrap": sum(
            1 for r in pending_rows if r["evidence_bootstrap"]),
        "missing_eval_contract": sum(
            1 for r in pending_rows if r["missing_eval_contract"]),
        "with_delta_report": sum(
            1 for r in pending_rows if r["with_delta_report"]),
        "with_canary_result": sum(
            1 for r in pending_rows if r["with_canary_result"]),
        "capabilities": sorted({r["capability"] for r in pending_rows
                                if r["capability"]}),
        "candidate_ids": [r["id"] for r in pending_rows],
        "upstream_unmet": sum(
            1 for r in pending_rows if r.get("upstream_met") is False),
        "upstream_met_count": sum(
            1 for r in pending_rows if r.get("upstream_met") is True),
        "milestones": milestones,
        "rows": pending_rows,
    }
    return {"available": True,
            "open_capability_gaps": open_gaps,
            "pending_candidates": pending,
            "pending_cap": _pending_cap(),
            "candidates_by_status": by_status,
            "pending_review": review}


def _pending_cap() -> int:
    from .self_improve import SelfImproveLoop
    return SelfImproveLoop.MAX_PENDING


def _marketplace_queue(mdir) -> dict:
    """review-queue-v1 items across whatever catalogs exist in the
    marketplace dir — the economic-ecosystem hygiene signal for the
    agenda. Loads only the stores present; absent dir/catalogs are
    reported, never invented. Read-only."""
    import os
    out = {"dir": str(mdir), "present": os.path.isdir(str(mdir))}
    if not out["present"]:
        out["skipped"] = "no marketplace catalog"
        return out
    j = lambda n: os.path.join(str(mdir), n)  # noqa: E731
    errors = []
    claims = None
    cpath = j("claims.json")
    if os.path.exists(cpath):
        try:
            from .claim_graph import ClaimStore
            claims = ClaimStore.load(cpath)
        except Exception as e:  # noqa: BLE001 — report, don't crash
            errors.append({"file": "claims.json",
                           "error": str(e)[:160]})
    pkgs = wos = quotes = disp = None
    ppath = j("packages.json")
    if os.path.exists(ppath):
        try:
            from .package_registry import PackageRegistry
            pkgs = PackageRegistry.load(ppath, claims=claims)
        except Exception as e:  # noqa: BLE001
            errors.append({"file": "packages.json",
                           "error": str(e)[:160]})
    wpath = j("work_orders.json")
    if os.path.exists(wpath):
        try:
            from .work_orders import WorkOrderRegistry
            wos = WorkOrderRegistry.load(wpath, packages=pkgs)
        except Exception as e:  # noqa: BLE001
            errors.append({"file": "work_orders.json",
                           "error": str(e)[:160]})
    dpath = j("disputes.json")
    if os.path.exists(dpath):
        try:
            from .disputes import DisputeRegistry
            disp = DisputeRegistry.load(dpath, work_orders=wos)
        except Exception as e:  # noqa: BLE001
            errors.append({"file": "disputes.json",
                           "error": str(e)[:160]})
    qpath = j("quotes.json")
    if os.path.exists(qpath):
        try:
            from .quotes import QuoteRegistry
            quotes = QuoteRegistry.load(qpath, packages=pkgs,
                                        work_orders=wos)
        except Exception as e:  # noqa: BLE001
            errors.append({"file": "quotes.json",
                           "error": str(e)[:160]})
    from .review_queue import review_queue
    rq = review_queue(packages=pkgs, quotes=quotes,
                      work_orders=wos, disputes=disp)
    out.update({"total": rq["total"], "counts": rq["counts"],
                "sources": rq["sources"],
                "top": [{"queue": i["queue"], "id": i["id"]}
                        for i in rq["items"][:5]]})
    if errors:
        out["errors"] = errors
    return out


def _capability_coverage(ventures_dir=None, kernel_db=None) -> dict:
    from .entrepreneur_capabilities import capability_catalog
    catalog = capability_catalog()
    hist: dict[str, int] = {}
    unimplemented, partial = [], []
    for cap in catalog:
        cov = cap["coverage"]
        hist[cov] = hist.get(cov, 0) + 1
        if cov == "human_dependent_unimplemented":
            unimplemented.append(cap["capability"])
        elif cov == "partial_workflow":
            partial.append(cap["capability"])
    out = {"available": True, "total": len(catalog),
           "by_coverage": hist,
           "human_dependent_unimplemented": unimplemented,
           "partial_workflow": partial}
    # measured layer (capability-map-v1): declared coverage says what
    # is built; the measured layer says what real records show. Both
    # belong in the agenda — a declared workflow with zero evidence is
    # a different gap than a measured one.
    try:
        from .capability_map import scan as _cap_scan
        m = _cap_scan(ventures_dir or "data/ventures", kernel_db)
        out["measured"] = {
            "available": True,
            "by_level": m["summary"]["by_level"],
            "measured_n": m["summary"]["measured"],
            "outcome_measured": m["summary"]["outcome_measured"],
            "mean_level": m["summary"]["mean_level"],
            "levels": {c["capability"]: c["level_name"]
                       for c in m["capabilities"]}}
    except Exception:  # noqa: BLE001 — declared layer still stands
        out["measured"] = {"available": False}
    return out


def _venture_rows(ventures_dir: Path, con,
                  kernel_venture_ids: dict) -> list[dict]:
    rows = []
    if not ventures_dir.is_dir():
        return rows
    for path in sorted(ventures_dir.glob("*.jsonl")):
        name = path.stem
        if _excluded(name):
            continue
        ev = venture_viability.evaluate(ventures_dir, name,
                                        kernel_db=con)
        row = {"venture": name, "stage": ev["stage"],
               "stage_index": ev["stage_index"],
               "next_stage": ev["next_stage"],
               "blocking_gap": ev["blocking_gap"],
               "trusted": ev["trusted"],
               "ledger": ev["ledger"],
               "counts": ev["evidence"],
               "stage_history": venture_viability.trend(
                   ventures_dir, name, kernel_db=con)["transitions"]}
        vid = kernel_venture_ids.get(name)
        if vid is not None and con is not None:
            try:
                from .autonomy import self_funding_snapshot
                row["self_funding"] = self_funding_snapshot(con, vid)
            except Exception:  # noqa: BLE001 — report, don't crash
                row["self_funding"] = {"available": False}
        else:
            row["self_funding"] = {"available": False,
                                   "reason": "venture not in kernel"
                                   if con is not None else
                                   "no kernel db"}
        rows.append(row)
    return rows


def _kernel_venture_ids(con) -> dict:
    if con is None:
        return {}
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "ventures" not in tables:
            return {}
        return {r[1]: r[0] for r in con.execute(
            "SELECT id, name FROM ventures")}
    except sqlite3.Error:
        return {}


def _debt_breakdown(review: dict) -> str:
    if not review.get("total"):
        return ""
    parts = []
    if review.get("evidence_bootstrap"):
        parts.append(f"{review['evidence_bootstrap']} evidence-bootstrap")
    if review.get("missing_eval_contract"):
        parts.append(f"{review['missing_eval_contract']} missing eval contract")
    if review.get("with_delta_report"):
        parts.append(f"{review['with_delta_report']} with delta report")
    if review.get("with_canary_result"):
        parts.append(f"{review['with_canary_result']} with canary result")
    return " (" + ", ".join(parts) + ")" if parts else ""


def _debt_next_step(review: dict) -> str:
    base = ("operator verdicts on pending candidates "
            "(decide/reject/rollback) — never self-resolved")
    if review.get("evidence_bootstrap"):
        base += ("; evidence-bootstrap rows need a real customer/operator "
                 "workflow or operator rejection/reclassification — simulation "
                 "cannot close them")
    unmet = review.get("upstream_unmet")
    met = review.get("upstream_met_count")
    if unmet or met:
        met_rows = [r for r in review.get("rows", ())
                    if r.get("upstream_met") is True]
        if met_rows:
            names = ", ".join(r.get("capability") or "?"
                              for r in met_rows)
            base += (f"; upstream milestones measured: {met} candidate(s) "
                     f"have their evidence path OPEN now ({names}) — these "
                     "can be decided on merit;")
        if unmet:
            base += (f" {unmet} depend on business milestones that have not "
                     "occurred (first customer/payment/delivery/real spend) "
                     "— rejecting or deferring those as premature is the "
                     "evidence-consistent verdict, since even perfect "
                     "execution cannot produce their records yet")
    return base


def _agenda(ventures: list[dict], corpus: dict,
            improvement: dict, capabilities: dict,
            marketplace: dict | None = None) -> list[dict]:
    """Mechanical priority: unjamming the improvement pipeline first,
    then the venture closest to self-funding, then the long-horizon
    corpus/capability gaps. Ordering is declared, not tuned."""
    items: list[dict] = []

    if improvement.get("available"):
        pending = improvement["pending_candidates"]
        cap = improvement["pending_cap"]
        review = improvement.get("pending_review") or {}
        breakdown = _debt_breakdown(review)
        next_step = _debt_next_step(review)
        if pending >= cap:
            items.append({
                "id": "improvement-debt",
                "kind": "improvement_debt",
                "priority": "p0",
                "summary": (f"{pending} self-improvement candidates "
                            f"awaiting verdict (cap {cap}){breakdown} — new "
                            "proposals are blocked until the operator "
                            "decides, rejects or rolls back"),
                "evidence": {"pending_candidates": pending,
                             "pending_cap": cap,
                             "open_capability_gaps":
                                 improvement["open_capability_gaps"],
                             "candidates_by_status":
                                 improvement["candidates_by_status"],
                             "pending_review": {
                                 k: review.get(k) for k in
                                 ("evidence_bootstrap",
                                  "missing_eval_contract",
                                  "with_delta_report",
                                  "with_canary_result",
                                  "capabilities", "candidate_ids")}},
                "what_would_change_it": next_step,
                "authority": False})
        elif pending > 0:
            items.append({
                "id": "improvement-debt",
                "kind": "improvement_debt",
                "priority": "p1",
                "summary": (f"{pending} self-improvement candidates "
                            f"open{breakdown} — decide before the cap "
                            "stalls the pipeline"),
                "evidence": {"pending_candidates": pending,
                             "pending_cap": cap,
                             "open_capability_gaps":
                                 improvement["open_capability_gaps"],
                             "pending_review": {
                                 k: review.get(k) for k in
                                 ("evidence_bootstrap",
                                  "missing_eval_contract",
                                  "with_delta_report",
                                  "with_canary_result",
                                  "capabilities", "candidate_ids")}},
                "what_would_change_it": next_step,
                "authority": False})
    elif improvement.get("reason") == "self_improve schema absent":
        items.append({
            "id": "improvement-uninitialized",
            "kind": "improvement_uninitialized",
            "priority": "p2",
            "summary": ("self-improvement pipeline never initialized "
                        "on this kernel — capability sensing has "
                        "not run"),
            "evidence": {"reason": improvement["reason"]},
            "what_would_change_it":
                "run any self-improvement entrypoint once "
                "(e.g. scripts/improvement_experiment.py) — "
                "SelfImproveLoop(op) creates the schema "
                "idempotently — so capability sensing can feed "
                "the loop",
            "authority": False})

    for v in sorted(ventures, key=lambda r: (-r["stage_index"],
                                             r["venture"])):
        if not v.get("trusted", True):
            items.append({
                "id": f"venture:{v['venture']}:ledger_untrusted",
                "kind": "ledger_repair",
                "priority": "p0",
                "venture": v["venture"],
                "summary": (f"{v['venture']} ledger failed verification — "
                            "repair before interpreting stage"),
                "evidence": {"ledger": v["ledger"]},
                "what_would_change_it":
                    "canonical chain and lifecycle validation pass",
                "authority": False})
            continue
        if v["next_stage"] is None:
            continue
        items.append({
            "id": f"venture:{v['venture']}:{v['next_stage']}",
            "kind": "venture_next_stage",
            "priority": "p1",
            "venture": v["venture"],
            "summary": (f"{v['venture']} at '{v['stage']}' — next "
                        f"rung '{v['next_stage']}'"),
            "evidence": {"stage": v["stage"],
                         "blocking_gap": v["blocking_gap"],
                         "counts": v["counts"]},
            "what_would_change_it":
                (v["blocking_gap"] or "see viability ladder")
                + " — recorded receipts only; simulated basis "
                  "never counts",
            "authority": False})

    mq = marketplace or {}
    if mq.get("present") and mq.get("total"):
        counts = mq.get("counts") or {}
        urgent = any(counts.get(q) for q in
                     ("dispute_open", "wo_disputed",
                      "reopen_requested"))
        items.append({
            "id": "marketplace-review-queue",
            "kind": "marketplace_health",
            "priority": "p1" if urgent else "p2",
            "summary": (f"marketplace review queue: {mq['total']} "
                        "item(s) awaiting operator review"),
            "evidence": {"total": mq["total"], "counts": counts,
                         "top": mq.get("top", []),
                         "sources": mq.get("sources")},
            "what_would_change_it":
                "operator reviews the queued catalog items "
                "(review-queue-v1) — the queue authorizes nothing "
                "by itself",
            "authority": False})

    g = corpus.get("gate", {})
    items.append({
        "id": "corpus-gate",
        "kind": "corpus_gate",
        "priority": "p2",
        "summary": (f"decision corpus {corpus['decisions_with_outcomes']}"
                    f"/{g.get('required_decisions_with_outcomes')} "
                    f"outcomes across {corpus['ventures']}/"
                    f"{g.get('required_ventures')} ventures "
                    "(S6 qualification gate)"),
        "evidence": {"decisions": corpus["decisions"],
                     "decisions_with_outcomes":
                         corpus["decisions_with_outcomes"],
                     "ventures": corpus["ventures"],
                     "ordering_violations":
                         corpus["ordering_violations"],
                     "simulated_records_skipped":
                         corpus["simulated_records_skipped"],
                     "gate_met": g.get("met")},
        "what_would_change_it":
            "real dated venture decisions with recorded outcomes "
            "— the only currency the S6 gate accepts",
        "authority": False})

    unimpl = capabilities.get("human_dependent_unimplemented", [])
    meas = capabilities.get("measured") or {}
    meas_txt = (f"; measured layer: {meas['measured_n']}/"
                f"{capabilities['total']} have real-basis evidence, "
                f"{meas['outcome_measured']} outcome-measured"
                if meas.get("available") else "")
    items.append({
        "id": "capability-coverage",
        "kind": "capability_coverage",
        "priority": "p2",
        "summary": (f"{len(unimpl)} of "
                    f"{capabilities['total']} entrepreneurial "
                    "capabilities are human-dependent "
                    "unimplemented; "
                    f"{len(capabilities.get('partial_workflow', []))} "
                    "partial" + meas_txt),
        "evidence": {"by_coverage": capabilities["by_coverage"],
                     "unimplemented": unimpl,
                     "partial": capabilities.get(
                         "partial_workflow", []),
                     "measured_levels": meas.get("levels")},
        "what_would_change_it":
            "real counterparties and qualified human assessment — "
            "not a code change this system can make alone",
        "authority": False})

    # stable sort by priority only: within a band, insertion order is
    # the declared sub-order (ventures nearest self-funding first,
    # corpus before capability coverage)
    order = {"p0": 0, "p1": 1, "p2": 2}
    return sorted(items, key=lambda i: order[i["priority"]])


# What business milestone must exist before each capability's first
# real-basis record can occur? Declared per capability — the verdict
# on an evidence-bootstrap placeholder is a different decision when
# the upstream milestone has not occurred either way. Values:
# (human description, measurable milestone key).
_UPSTREAM_DEPENDENCIES = {
    "negotiation": ("a counterparty negotiation — the first customer "
                    "or vendor conversation", "customer_conversation"),
    "payment_reconciliation": ("a payment — the first paying customer",
                               "payment"),
    "retention": ("a customer with elapsed time who can churn or renew",
                  "payment"),
    "judgment_under_novel_uncertainty": (
        "decision records under uncertainty — the venture experiment "
        "pipeline itself produces these", "decision_records"),
    "pricing_and_economics": ("a real pricing decision with a "
                              "counterparty response",
                              "customer_conversation"),
    "sales": ("a customer conversation — the first human reply",
              "customer_conversation"),
    "delivery_and_quality": ("a delivered order or pilot", "delivery"),
    "cash_and_cost_control": ("real cost-bearing spend to control",
                              "real_spend"),
}


def _milestone_facts(root, con) -> dict:
    """Measure the business milestones upstream of capability evidence.
    Read-only; absent evidence means unmet, never assumed. Only
    canonically trusted venture ledgers count — malformed or
    lifecycle-invalid history is reported, never silently scanned."""
    facts = {"customer_conversation": 0, "payment": 0, "delivery": 0,
             "decision_records": 0, "real_spend": 0.0,
             "ledgers_seen": 0, "ledgers_scanned": 0,
             "untrusted_ledgers": []}
    import os
    from . import ledger_read
    if os.path.isdir(str(root)):
        for fn in sorted(os.listdir(str(root))):
            if not fn.endswith(".jsonl"):
                continue
            path = os.path.join(str(root), fn)
            facts["ledgers_seen"] += 1
            try:
                view = ledger_read.load(path)
            except (OSError, UnicodeError) as exc:
                facts["untrusted_ledgers"].append(
                    {"file": fn,
                     "error": f"ledger unreadable: {exc}"})
                continue
            if not view.ok or view.venture_id is None:
                facts["untrusted_ledgers"].append(
                    {"file": fn, "venture": view.venture_id,
                     "chain_ok": view.chain["ok"],
                     "semantic_ok": view.semantic_verified,
                     "verification_error":
                         view.verification_error
                         or "ledger has no signed genesis"})
                continue
            if _excluded(view.venture_id):
                continue
            facts["ledgers_scanned"] += 1
            rows = view.events
            proposals = {r.get("id") for r in rows
                         if r.get("kind") == "proposal"}
            results = [r for r in rows if r.get("kind") == "result"
                       and r.get("proposal_id") in proposals]
            facts["decision_records"] += len(results)
            for r in rows:
                if r.get("kind") != "evidence" or r.get("corrected"):
                    continue
                fields = r.get("fields")
                if not isinstance(fields, dict):
                    continue
                rc_cell = fields.get("reply_class")
                rc = (rc_cell.get("value") if isinstance(rc_cell, dict)
                      else None)
                if rc == "human":
                    facts["customer_conversation"] += 1
                for key, cell in fields.items():
                    kl = str(key).lower()
                    val = (cell or {}).get("value") if isinstance(
                        cell, dict) else None
                    if not val:
                        continue
                    if "payment" in kl or kl.startswith("paid"):
                        facts["payment"] += 1
                    if "deliver" in kl and "undeliver" not in kl:
                        facts["delivery"] += 1
    if con is not None:
        # Absent cost tables = honest zero spend; a table that exists
        # but errors must surface loudly rather than under-count
        # real_spend (silent under-count == fabricated headroom).
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for table, col in (("llm_calls", "cost_usd"),
                           ("tool_receipts", "actual_cost")):
            if table not in tables:
                continue
            row = con.execute(
                f"SELECT COALESCE(SUM({col}), 0) FROM {table} "
                f"WHERE {col} IS NOT NULL").fetchone()
            facts["real_spend"] += float(row[0] or 0.0)
    return facts


def scan(ventures_dir, kernel_db=None,
         marketplace_dir=None) -> dict:
    """Compose the self-development report. Read-only."""
    root = Path(ventures_dir)
    con, owned = _ro_connection(kernel_db)
    try:
        corpus = decision_corpus.collect(root)
        vids = _kernel_venture_ids(con)
        ventures = _venture_rows(root, con, vids)
        improvement = _improvement_state(
            con, milestones=_milestone_facts(root, con))
        capabilities = _capability_coverage(root, kernel_db)
        marketplace = (_marketplace_queue(marketplace_dir)
                       if marketplace_dir is not None
                       else {"present": False,
                             "skipped": "not requested"})
        agenda = _agenda(ventures, corpus, improvement,
                         capabilities, marketplace)
    finally:
        if owned and con is not None:
            con.close()
    return {
        "protocol_id": PROTOCOL,
        "ventures_dir": str(root),
        "kernel_db": "available" if con is not None else "unavailable",
        "ventures": ventures,
        "corpus": corpus,
        "improvement": improvement,
        "capabilities": capabilities,
        "marketplace": marketplace,
        "agenda": agenda,
        "mutates": False,
        "authorizes": False,
        "self_promotion": False,
        "basis": "recorded receipts and declared catalogs only — "
                 "simulated/demo records excluded",
    }


def _agenda_of(doc: dict) -> list[dict]:
    """Accept a bare scan or a sleep-cycle report embedding one."""
    if isinstance(doc, dict) and doc.get("agenda"):
        return doc["agenda"]
    stages = (doc or {}).get("stages") or {}
    sd = stages.get("self_development") or {}
    return sd.get("agenda") or []


def agenda_trend(docs: list) -> dict:
    """Track agenda items across scan/report snapshots — did the
    machine's recommended work persist, appear, or stop being
    emitted? An item absent from the latest snapshot is
    ``no_longer_emitted``, NOT 'resolved': absence can mean the gap
    closed OR the inputs changed; only recorded receipts decide.
    Read-only; empty input is reported, never invented."""
    seen: dict[str, dict] = {}
    order: list[str] = []
    for idx, doc in enumerate(docs):
        for item in _agenda_of(doc):
            iid = item.get("id")
            if not iid:
                continue
            rec = seen.setdefault(iid, {
                "id": iid, "kind": item.get("kind"),
                "first_seen": idx, "last_seen": idx,
                "sightings": 0,
                "priority": item.get("priority"),
                "summary": item.get("summary")})
            rec["last_seen"] = idx
            rec["sightings"] += 1
            rec["priority"] = item.get("priority",
                                       rec["priority"])
            if iid not in order:
                order.append(iid)
    last = len(docs) - 1
    items = []
    for iid in order:
        rec = seen[iid]
        rec["status"] = ("still_emitted" if rec["last_seen"] == last
                         else "no_longer_emitted")
        rec["new_in_latest"] = rec["first_seen"] == last
        items.append(rec)
    return {"protocol_id": PROTOCOL + ":trend",
            "snapshots": len(docs),
            "items": items,
            "new_in_latest": [i["id"] for i in items
                              if i["new_in_latest"]],
            "no_longer_emitted": [i["id"] for i in items
                                  if i["status"] ==
                                  "no_longer_emitted"],
            "mutates": False,
            "basis": "emission tracking only — 'no_longer_emitted' "
                     "is not proof the underlying gap closed"}
