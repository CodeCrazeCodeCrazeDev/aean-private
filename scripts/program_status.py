"""program-status-v1: one read-only page answering "where is AEAN and
what does the operator do next?"

Composes existing read-only surfaces — never mutates anything:

- Gate-B checklist from the real venture ledger
  (`ops/ledger_read.py`), the contacts store, the kernel db
  (`pending_items`/`tool_receipts`, opened `mode=ro`) and `.env`
  key *presence* (names only, never values).
- Gate-A summary from `scripts/gate_a_status.derive_status`.
- Mandate counters from the frozen audit JSONs.

`current_stage` / `next_operator_action` are derived mechanically as
the earliest unmet checklist item — this script reports state, it
does not authorize anything (`mutates:false`, `authorizes:false`).
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

PROTOCOL_ID = "program-status-v1"
DEFAULT_VENTURE = "aean-beta"

# names only — values are never read into the report
REQUIRED_ENV = [
    "AEAN_SMTP_HOST", "AEAN_SMTP_PORT", "AEAN_SMTP_USER",
    "AEAN_SMTP_PASS", "AEAN_FROM",
    "AEAN_IMAP_HOST", "AEAN_IMAP_PORT", "AEAN_IMAP_USER",
    "AEAN_IMAP_PASS", "AEAN_IMAP_MAILBOX",
    "NETLIFY_AUTH_TOKEN", "NETLIFY_SITE_ID",
]

EXECUTE_KINDS = ("email_send", "page_deploy", "page_rollback",
                 "quote_issue", "quote_accept")
SENDS_TARGET = 10  # Gate B: >=10 approved sends, or fewer if the
                   # warm list is smaller (recorded either way)

_CONSOLE_CHARS = {
    "—": "-", "–": "-", "→": "->", "←": "<-", "≥": ">=",
    "≤": "<=", "×": "x", "•": "-", "…": "...", "“": '"',
    "”": '"', "‘": "'", "’": "'", "\u00a0": " ",
}


def _console_text(text: str) -> str:
    """Render status on legacy Windows consoles without mojibake."""
    for src, dst in _CONSOLE_CHARS.items():
        text = text.replace(src, dst)
    return text.encode("ascii", "replace").decode("ascii")


def _env_names(path: str) -> set[str]:
    names = set()
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if v.strip():
                        names.add(k.strip())
    except OSError:
        pass
    return names


def _ro(path: str) -> sqlite3.Connection | None:
    if not os.path.isfile(path):
        return None
    uri = "file:" + path.replace("\\", "/") + "?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return None


def _contacts(private_dir: str, venture: str) -> dict:
    db = _ro(os.path.join(private_dir, "contacts.sqlite"))
    if db is None:
        return {"available": False, "total": 0, "eligible": 0,
                "suppressed": 0}
    try:
        rows = db.execute(
            "SELECT c.alias, c.basis,"
            " (SELECT 1 FROM suppressions s WHERE s.email_sha=c.email_sha)"
            " AS sup FROM contacts c WHERE c.venture=?",
            (venture,)).fetchall()
    except sqlite3.Error:
        db.close()
        return {"available": False, "total": 0, "eligible": 0,
                "suppressed": 0}
    db.close()
    total = len(rows)
    suppressed = sum(1 for r in rows if r[2])
    return {"available": True, "total": total,
            "eligible": total - suppressed, "suppressed": suppressed}


def _kernel(kernel_db: str, venture: str) -> dict:
    db = _ro(kernel_db)
    if db is None:
        return {"available": False}
    out = {"available": True}
    try:
        vrow = db.execute(
            "SELECT id FROM ventures WHERE name=?", (venture,)
        ).fetchone()
        if vrow is None:
            out.update({"venture_known": False})
            return out
        vid = vrow[0]
        out["venture_known"] = True
        out["pending"] = {
            r[0]: r[1] for r in db.execute(
                "SELECT status, COUNT(*) FROM pending_items"
                " WHERE venture_id=? GROUP BY status", (vid,))}
        out["executed_by_kind"] = {
            r[0]: r[1] for r in db.execute(
                "SELECT kind, COUNT(*) FROM pending_items"
                " WHERE venture_id=? AND status='executed'"
                " GROUP BY kind", (vid,))}
        out["receipts_by_tool"] = {
            r[0]: r[1] for r in db.execute(
                "SELECT tool, COUNT(*) FROM tool_receipts"
                " WHERE venture_id=? GROUP BY tool", (vid,))}
        marks = ",".join("?" * len(EXECUTE_KINDS))
        out["orphan_receipts"] = [
            r[0] for r in db.execute(
                "SELECT tr.id FROM tool_receipts tr WHERE tr.venture_id=?"
                f" AND tr.tool IN ({marks}) AND NOT EXISTS ("
                "SELECT 1 FROM pending_items p WHERE p.receipt_id=tr.id"
                " AND p.status='executed')", (vid, *EXECUTE_KINDS))]
        # Same sent/dry_run/unknown classification as
        # ops.metrics.sync_send_evidence: a completed dry-run receipt
        # is a rehearsal, not a send, and must not satisfy Gate B.
        send_rows = db.execute(
            "SELECT result_json FROM tool_receipts WHERE venture_id=?"
            " AND tool='email_send' AND status='completed'",
            (vid,)).fetchall()
        send_counts = {"sent": 0, "dry_run": 0, "unknown": 0}
        for (result_json,) in send_rows:
            cls = "sent"
            if result_json:
                try:
                    res = json.loads(result_json)
                    if res.get("dry_run"):
                        cls = "dry_run"
                    elif res.get("status") == "unknown":
                        cls = "unknown"
                except json.JSONDecodeError:
                    pass
            send_counts[cls] += 1
        out["send_receipts"] = send_counts
        out["sent_receipts"] = send_counts["sent"]
        # Same rehearsal-vs-real distinction for page_deploy: an
        # executed item whose receipt says dry_run wrote a zip locally,
        # it did not deploy. Gate B needs the real kind.
        deploy_rows = db.execute(
            "SELECT tr.result_json FROM pending_items p "
            "JOIN tool_receipts tr ON tr.id=p.receipt_id "
            "WHERE p.venture_id=? AND p.kind='page_deploy' "
            "AND p.status='executed'", (vid,)).fetchall()
        deploy_counts = {"deployed": 0, "dry_run": 0}
        for (result_json,) in deploy_rows:
            cls = "deployed"
            if result_json:
                try:
                    if json.loads(result_json).get("dry_run"):
                        cls = "dry_run"
                except json.JSONDecodeError:
                    pass
            deploy_counts[cls] += 1
        out["deploy_receipts"] = deploy_counts
        try:
            from ops.autonomy import self_funding_snapshot
            out["self_funding"] = self_funding_snapshot(db, vid)
        except Exception:
            out["self_funding"] = {"available": False}
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "autonomy_grants" in tables:
            out["autonomy_grants"] = [
                {"action_class": r[0], "level": r[1],
                 "budget_minor": r[2]}
                for r in db.execute(
                    "SELECT action_class,level,budget_minor "
                    "FROM autonomy_grants WHERE venture_id=? "
                    "AND revoked_at IS NULL", (vid,))]
    except sqlite3.Error as exc:
        out["available"] = False
        out["error"] = type(exc).__name__
    finally:
        db.close()
    return out


def _gate_b(ventures_dir: str, private_dir: str, kernel_db: str,
            repo_root: str, venture: str) -> dict:
    from ops.ledger_read import load_venture

    env = _env_names(os.path.join(repo_root, ".env"))
    env_missing = [k for k in REQUIRED_ENV if k not in env]
    contacts = _contacts(private_dir, venture)
    kernel = _kernel(kernel_db, venture)

    view = load_venture(ventures_dir, venture)
    trusted = view.ok and view.venture is not None
    proposals = view.proposals() if view.venture is not None else []
    states = {}
    for p in proposals:
        states[p.state] = states.get(p.state, 0) + 1
    reviewed = bool(trusted and proposals and any(
        any(r.get("approved") for r in view.by_kind("review")
            if r.get("proposal_id") == p.event.get("id"))
        for p in proposals))
    result_events = view.by_kind("result")
    results = len(result_events) if trusted else 0
    results_by_proposal = {e.get("proposal_id"): e
                           for e in result_events} if trusted else {}

    sends = kernel.get("sent_receipts", 0)
    send_extras = ", ".join(
        f"{n} {k}" for k, n in
        sorted((kernel.get("send_receipts") or {}).items())
        if k != "sent" and n)
    deploy_counts = kernel.get("deploy_receipts") or {}
    deploys = deploy_counts.get("deployed", 0)
    deploy_dry = deploy_counts.get("dry_run", 0)

    from ops.metrics import _event_fields, superseded_ids
    superseded = superseded_ids(view.events)
    live_evidence = ([
        e for e in view.events if e.get("kind") == "evidence"
        and e.get("id") not in superseded] if trusted else [])
    reply_records = sum(
        1 for e in live_evidence
        if _event_fields(e).get("reply_class") is not None)
    waitlist_records = sum(
        1 for e in live_evidence
        if _event_fields(e).get("waitlist_signup") is not None)
    zero_result_metrics = {
        p.event.get("metric") for p in proposals
        if (results_by_proposal.get(p.event.get("id")) or {})
        .get("metric_value") == 0}
    eligible = contacts.get("eligible", 0)
    send_target = min(SENDS_TARGET, eligible)

    checklist = [
        {"id": "env_credentials", "done": not env_missing,
         "action": "fill .env (mailbox + Netlify)",
         "detail": f"missing: {', '.join(env_missing)}" if env_missing
         else "all required keys present"},
        {"id": "contacts", "done": eligible >= 1,
         "action": "add warm contacts to data/private/contacts.csv",
         "detail": f"{eligible} eligible / "
                   f"{contacts.get('total', 0)} total"},
        {"id": "experiments_reviewed", "done": reviewed and bool(proposals),
         "action": "approve at least one experiment (E-1 is sufficient)",
         "detail": f"proposal states: {states or 'none'}"},
        {"id": "sends_executed",
         "done": send_target > 0 and sends >= send_target,
         "action": "approve + execute email_send items",
         "detail": f"{sends}/{send_target} sent receipts"
                   + (f" ({send_extras} excluded)" if send_extras else "")
                   + f" (target min({SENDS_TARGET}, eligible contacts))"},
        {"id": "inbound_recorded",
         "done": reply_records >= 1 or "reply_rate" in zero_result_metrics,
         "action": "ingest/classify replies or close reply_rate at zero",
         "detail": f"{reply_records} reply-class evidence event(s)"
                   + ("; reply_rate zero result"
                      if "reply_rate" in zero_result_metrics else "")},
        {"id": "metric_result", "done": results >= 1,
         "action": "close a preregistered metric "
                   "(venture_metric_close.py)",
         "detail": f"{results} result event(s) in ledger"},
        {"id": "landing_deployed", "done": deploys >= 1,
         "action": "approve + execute page_deploy or document fallback",
         "detail": f"{deploys} real page_deploy(s)"
                   + (f" ({deploy_dry} dry_run excluded)"
                      if deploy_dry else "")},
        {"id": "waitlist_recorded",
         "done": (waitlist_records >= 1
                  or "signup_rate" in zero_result_metrics),
         "action": "ingest waitlist opt-ins or close signup_rate at zero",
         "detail": f"{waitlist_records} waitlist evidence event(s)"
                   + ("; signup_rate zero result"
                      if "signup_rate" in zero_result_metrics else "")},
    ]
    next_action = next((c["action"] for c in checklist if not c["done"]),
                       None)
    return {
        "venture": venture,
        "ok": view.ok if view.venture is not None else None,
        "chain_ok": view.chain.get("ok") if view.venture is not None
        else None,
        "semantic_ok": view.semantic_verified
        if view.venture is not None else None,
        "verification_error": view.verification_error
        if view.venture is not None else None,
        "events": len(view.events),
        "proposals": len(proposals),
        "proposal_states": states,
        "env_missing": env_missing,
        "contacts": contacts,
        "kernel": kernel,
        "checklist": checklist,
        "next_operator_action": next_action,
    }


def _real_world_outcome_gate(gate_b: dict) -> dict:
    """Map the current state onto the operator-dependent outcome gate.

    This is an honest sequencing surface, not proof that a completed
    workflow produced customer value. Execution/outcome rows stay blocked
    until their operator-reviewed predecessors exist.
    """
    checks = {c["id"]: c for c in gate_b.get("checklist", [])}
    venture_ready = bool(
        gate_b.get("proposals") and gate_b.get("ok") is True)
    scope_ready = bool(
        checks.get("env_credentials", {}).get("done")
        and checks.get("contacts", {}).get("done"))
    approved = checks.get("experiments_reviewed", {}).get("done", False)
    execution = checks.get("sends_executed", {}).get("done", False)
    outcome = checks.get("metric_result", {}).get("done", False)

    def state(done: bool, blocked: bool = False) -> str:
        if done:
            return "done"
        return "blocked_by_prior_step" if blocked else "operator_needed"

    steps = [
        {
            "id": "venture_problem_selected",
            "status": state(venture_ready),
            "action": "select the real venture/problem and consent path",
            "detail": (
                f"{gate_b.get('proposals', 0)} proposal(s); "
                f"ledger chain {gate_b.get('chain_ok')}; "
                f"semantics {gate_b.get('semantic_ok')}"),
        },
        {
            "id": "operator_scope_boundaries",
            "status": state(scope_ready, not venture_ready),
            "action": "supply approved contacts/access/budget boundaries",
            "detail": (
                f"credentials {'ready' if checks.get('env_credentials', {}).get('done') else 'missing'}; "
                f"{gate_b.get('contacts', {}).get('eligible', 0)} eligible contacts"),
        },
        {
            "id": "bounded_experiment_review",
            "status": state(approved, not scope_ready),
            "action": "review and approve one bounded experiment",
            "detail": checks.get("experiments_reviewed", {}).get(
                "detail", "no proposal state available"),
        },
        {
            "id": "approved_adapter_execution",
            "status": state(execution, not approved),
            "action": "execute only through operator-approved adapters",
            "detail": checks.get("sends_executed", {}).get(
                "detail", "no execution receipts available"),
        },
        {
            "id": "dated_outcome_recorded",
            "status": state(outcome, not execution or not approved),
            "action": "record a real dated outcome against a preregistered prediction",
            "detail": checks.get("metric_result", {}).get(
                "detail", "no result events available"),
        },
        {
            "id": "outcome_reconciled_strategy_updated",
            "status": ("operator_needed" if outcome else
                       "blocked_by_prior_step"),
            "action": "reconcile the outcome and update strategy",
            "detail": (
                "result event is present; reconciliation and strategy "
                "update still require an auditable follow-up"
                if outcome else
                "waiting for a real dated outcome"),
        },
    ]
    return {
        "complete": all(step["status"] == "done" for step in steps),
        "steps": steps,
        "operator_actions": [
            step["action"] for step in steps
            if step["status"] == "operator_needed"],
        "external_actions_authorized": False,
    }


def _canonical_ownership(ventures_dir: str, kernel_db: str,
                         venture: str) -> dict:
    """Read-only ownership-boundary summary for the status page."""
    try:
        from ops.canonical_ownership import audit_canonical_ownership
        ledger = os.path.join(ventures_dir, f"{venture}.jsonl")
        audit = audit_canonical_ownership(
            kernel_db=kernel_db, venture_ledgers=[ledger])
        summary = audit.get("summary", {})
        return {
            "available": True,
            "protocol_id": audit.get("protocol_id"),
            "valid": audit.get("valid"),
            "error_count": len(audit.get("errors", [])),
            "canonical_ownership_complete": audit.get(
                "canonical_ownership_complete"),
            "completion_blockers": summary.get("completion_blockers", []),
            "atomic_cross_store_writes": audit.get(
                "atomic_cross_store_writes"),
            "merges_stores": audit.get("merges_stores"),
            "migration_authorized": audit.get("migration_authorized"),
        }
    except Exception as exc:  # status surface must never crash
        return {"available": False, "error": type(exc).__name__}


def _gate_a(repo_root: str) -> dict:
    try:
        sys.path.insert(0, repo_root)
        from scripts import gate_a_status as gas
        contract = json.loads(gas.DEFAULT.read_text(encoding="utf-8"))
        doc = gas.derive_status(contract)
        return {
            "overall_status": doc.get("overall_status"),
            "satisfied": doc.get("satisfied_control_count"),
            "blocked": doc.get("blocked_control_count"),
            "awaiting_review": doc.get("awaiting_review_control_count"),
            "control_count": doc.get("control_count"),
            "gate_a_passed": doc.get("gate_a_passed"),
            "next_actions": doc.get("next_actions", [])[:3],
        }
    except Exception as exc:  # status surface must never 500
        return {"available": False, "error": type(exc).__name__}


def _mandate(repo_root: str) -> dict:
    audit_dir = os.path.join(repo_root, "audit")
    out = {}
    try:
        with open(os.path.join(
                audit_dir, "master_mandate_completion_v1.json"),
                encoding="utf-8") as f:
            m = json.load(f)
        out["mandate"] = {
            "valid": m.get("valid"),
            "end_state_complete": m.get("mandate_end_state_complete"),
            "next_gate": m.get("next_gate"),
            "scale_authorized": m.get("scale_authorized"),
        }
    except (OSError, json.JSONDecodeError):
        out["mandate"] = {"available": False}
    try:
        with open(os.path.join(
                audit_dir, "mandate_adversarial_findings_v1.json"),
                encoding="utf-8") as f:
            a = json.load(f)
        findings = a.get("findings", [])
        open_ch = [f for f in findings
                   if f.get("status") == "open"]
        out["adversarial"] = {
            "valid": a.get("valid"),
            "findings": len(findings),
            "open": len(open_ch),
            "open_critical_or_high": sum(
                1 for f in open_ch
                if f.get("severity") in ("critical", "high")),
        }
    except (OSError, json.JSONDecodeError, AttributeError):
        out["adversarial"] = {"available": False}
    return out


def build_status(ventures_dir: str = "data/ventures",
                 private_dir: str = "data/private",
                 kernel_db: str = "data/kernel-beta.sqlite",
                 repo_root: str = ".",
                 venture: str = DEFAULT_VENTURE) -> dict:
    """Read-only program status. Never writes, never authorizes."""
    gate_b = _gate_b(ventures_dir, private_dir, kernel_db, repo_root,
                     venture)
    real_world_gate = _real_world_outcome_gate(gate_b)
    ownership = _canonical_ownership(ventures_dir, kernel_db, venture)
    gate_a = _gate_a(repo_root)
    mandate = _mandate(repo_root)
    done = all(c["done"] for c in gate_b["checklist"])
    try:
        from ops.decision_corpus import collect as _corpus
        corpus = _corpus(ventures_dir)
    except Exception:  # read-only status must never crash on corpus
        corpus = {"available": False}
    try:
        from ops.self_development import scan as _self_dev
        self_dev = _self_dev(
            ventures_dir, kernel_db=kernel_db,
            marketplace_dir=os.path.join(repo_root, "data", "marketplace"))
    except Exception:  # read-only status must never crash on scan
        self_dev = {"available": False}
    try:
        from ops.venture_viability import evaluate as _viability
        viability = _viability(ventures_dir, venture, kernel_db=kernel_db)
    except Exception:  # read-only status must never crash on viability
        viability = {"available": False}
    try:
        from ops.metrics import load_registry
        from ops.validation_sprint import applies, load_report
        registry_path = os.path.join(
            ventures_dir, f"{venture}-metrics.json")
        registry = (load_registry(registry_path)
                    if os.path.exists(registry_path) else [])
        validation = (load_report(ventures_dir, venture)
                      if applies(registry) else {"available": False})
    except Exception:  # read-only status must never crash on measurement
        validation = {"available": False}
    try:
        from ops.calibration import scan as _cal_scan
        calibration = _cal_scan(ventures_dir)
    except Exception:  # read-only status must never crash on calibration
        calibration = {"available": False}
    try:
        from ops.learning_readiness import scan as _lr_scan
        learning = _lr_scan(ventures_dir, venture)
    except Exception:  # read-only status must never crash on learning
        learning = {"available": False}
    uninstrumented = []
    try:
        import glob as _glob
        from ops.learning_readiness import scan as _lr_scan2
        for lp in sorted(_glob.glob(
                os.path.join(ventures_dir, "*.jsonl"))):
            vname = os.path.basename(lp)[:-6]
            if vname == venture:
                continue
            try:
                sub = _lr_scan2(ventures_dir, vname)
            except Exception:
                continue
            for m in sub.get("metrics", ()):
                if m.get("state") == "uninstrumented":
                    uninstrumented.append(f"{vname}:{m.get('metric')}")
    except Exception:  # read-only status must never crash on measurement
        uninstrumented = []
    try:
        from ops.economic_evidence import scan as _econ_scan
        econ = _econ_scan(
            os.path.join(repo_root, "data", "economics",
                         "software_selection_economic_model_v1.json"),
            kernel_db=kernel_db, ventures_dir=ventures_dir)
    except Exception:  # read-only status must never crash on economics
        econ = {"available": False}
    return {
        "protocol_id": PROTOCOL_ID,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                      time.gmtime()),
        "mutates": False,
        "authorizes": False,
        "current_stage": "S1",
        "stage_status": ("ready_for_beta_a_release" if done
                         else "blocked_on_operator"),
        "gate_b": gate_b,
        "real_world_outcome_gate": real_world_gate,
        "canonical_ownership": ownership,
        "gate_a": gate_a,
        "mandate": mandate,
        "decision_corpus": corpus,
        "self_development": self_dev,
        "venture_viability": viability,
        "validation_sprint": validation,
        "economic_evidence": econ,
        "learning_readiness": learning,
        "uninstrumented_predictions": uninstrumented,
        "calibration": calibration,
    }


def render(doc: dict) -> str:
    gb = doc["gate_b"]
    lines = [
        f"AEAN program status - {doc['generated_at']}",
        f"stage: {doc['current_stage']} ({doc['stage_status']})",
        "",
        "Gate B checklist (aean-beta):",
    ]
    for c in gb["checklist"]:
        mark = "x" if c["done"] else " "
        lines.append(f"  [{mark}] {c['id']}: {c['detail']}"
                     + ("" if c["done"] else f"  -> {c['action']}"))
    if gb.get("next_operator_action"):
        lines.append(f"next operator action: {gb['next_operator_action']}")
    rw = doc.get("real_world_outcome_gate") or {}
    if rw.get("steps"):
        lines.append("")
        lines.append(
            "Real-world outcome gate: "
            + ("complete" if rw.get("complete")
               else "operator-dependent"))
        for step in rw["steps"]:
            lines.append(
                f"  {step['id']}: {step['status']} - {step['detail']}")
    ownership = doc.get("canonical_ownership") or {}
    if ownership.get("available"):
        blockers = ownership.get("completion_blockers") or []
        lines.append("")
        lines.append(
            "canonical ownership: incomplete - "
            + "; ".join(blockers)
            + f"; atomic cross-store writes: "
              f"{ownership.get('atomic_cross_store_writes')}")
    elif ownership.get("error"):
        lines.append("")
        lines.append(
            f"canonical ownership: audit unavailable "
            f"({ownership['error']})")
    ga = doc.get("gate_a") or {}
    if ga.get("control_count"):
        lines.append("")
        lines.append(
            f"Gate A: {ga.get('satisfied')}/{ga.get('control_count')} "
            f"satisfied, {ga.get('blocked')} blocked, "
            f"{ga.get('awaiting_review')} awaiting review - "
            f"{ga.get('overall_status')}")
    m = doc.get("mandate") or {}
    if m.get("mandate", {}).get("valid"):
        mm = m["mandate"]
        lines.append(
            f"mandate: end_state_complete={mm['end_state_complete']}, "
            f"next={mm.get('next_gate')}")
    adv = m.get("adversarial") or {}
    if adv.get("valid"):
        lines.append(
            f"adversarial: {adv['open_critical_or_high']} open "
            f"critical/high of {adv['open']} open findings")
    dc = doc.get("decision_corpus") or {}
    if dc.get("protocol_id"):
        g = dc.get("gate", {})
        lines.append(
            f"decision corpus: {dc.get('decisions_with_outcomes')}/"
            f"{g.get('required_decisions_with_outcomes')} decisions "
            f"with outcomes across {dc.get('ventures')}/"
            f"{g.get('required_ventures')} ventures "
            f"(S6 gate {'MET' if g.get('met') else 'not met'})")
        cal = doc.get("calibration") or {}
        if cal.get("available"):
            cs = cal.get("summary") or {}
            lines.append(
                f"calibration: {cs.get('forward_window', 0)}/"
                f"{cs.get('total', 0)} pairs have a verifiable forward "
                f"window - the rest are same-day measurement "
                "verifications, not forecasting evidence")
    k = doc.get("gate_b", {}).get("kernel") or {}
    sf = k.get("self_funding") or {}
    if sf.get("protocol_id"):
        lines.append(
            f"self-funding: net {sf.get('net_minor', 0)} minor "
            f"(revenue {sf.get('revenue_minor', 0)} vs cost "
            f"${sf.get('cost_usd', 0):.2f}) - "
            f"{'CANDIDATE' if sf.get('self_funding_candidate') else 'not self-funding'}")
    vb = doc.get("venture_viability") or {}
    if vb.get("protocol_id"):
        lines.append(
            f"venture viability: **{vb['stage']}** "
            f"(next: {vb.get('next_stage') or 'complete'} - "
            f"{vb.get('blocking_gap') or 'none'})")
    vs = doc.get("validation_sprint") or {}
    if vs.get("protocol_id"):
        vc = vs.get("counts") or {}
        vh = vs.get("horizon") or {}
        vr = vs.get("decision_rule") or {}
        bounce_txt = (
            f" ({vc.get('hard_bounce_aliases')} hard bounce(s) excluded)"
            if vc.get("hard_bounce_aliases") else "")
        lines.append(
            f"validation sprint: {vc.get('contacted_aliases')}/"
            f"{vh.get('contacted_target')} contacted{bounce_txt}, "
            f"{vc.get('replied_aliases')} replies, "
            f"{vc.get('interviews_completed')} interviews - "
            f"{vr.get('recommendation')} "
            f"(horizon due: {vh.get('due')}; payment recorded: false)")
        vm = vs.get("momentum") or {}
        if vm.get("days_since_last_evidence") is not None:
            lines.append(
                f"validation momentum: last evidence "
                f"{vm['days_since_last_evidence']}d ago "
                f"({vm.get('last_evidence_day')}), sends 7d "
                f"{vm.get('sends_last_7d')}, human replies 7d "
                f"{vm.get('replies_last_7d')}, bounces 7d "
                f"{vm.get('bounces_last_7d')} - quiet ledger is not "
                "proof nothing happened")
        cov = vs.get("inbox_coverage") or {}
        if cov.get("last_inbound_evidence_day"):
            d = cov.get("days_since_inbound_evidence")
            lines.append(
                f"inbox coverage: mailbox inspection proven through "
                f"{cov['last_inbound_evidence_day']} "
                f"({d}d ago) - silence up to that day is measured "
                "signal, not ingestion gap"
                if d == 0 else
                f"inbox coverage: last proven mailbox inspection "
                f"{cov['last_inbound_evidence_day']} ({d}d ago) - "
                "replies arriving since would be invisible")
    lr = doc.get("learning_readiness") or {}
    if lr.get("available") and lr.get("metrics"):
        ls = lr.get("summary") or {}
        near = lr.get("nearest_learning_event")
        txt = (f"learning readiness: {ls.get('closed', 0)}/"
               f"{ls.get('total', 0)} metrics closed")
        if near:
            detail = f" - nearest: {near.get('metric')} ({near.get('state')}"
            if near.get("n") is not None:
                detail += f", n {near.get('n')}/{near.get('min_n')}"
            if near.get("denominator_unreachable"):
                detail += (f" ({near.get('denominator_reachable')} "
                           "reachable)")
            if near.get("days_to_stop") is not None:
                detail += f", {near.get('days_to_stop')}d to stop"
            if near.get("provisional_error") is not None:
                detail += f", provisional err "
                detail += f"{near['provisional_error']:+.2f}"
            dep = near.get("dependency") or {}
            closed_shared = [s.get("metric") for s in dep.get("shared_with") or []
                             if s.get("state") == "closed"]
            if (dep.get("feeding_evidence_count") == 0 and closed_shared):
                detail += (", denominator feed 0 "
                           f"({', '.join(map(str, closed_shared))} closed)")
            screen = near.get("precision_screen") or {}
            if (screen.get("status") == "width_exceeds_threshold_span"
                    and screen.get("width_to_threshold_span_ratio") is not None):
                detail += (", planning width/span "
                           f"{screen['width_to_threshold_span_ratio']:.1f}x")
                if screen.get("halfwidth_to_nearest_threshold_ratio") is not None:
                    detail += (" (nearest-threshold halfwidth "
                               f"{screen['halfwidth_to_nearest_threshold_ratio']:.1f}x)")
            txt += detail + ")"
        else:
            states = sorted({m.get('state') for m in lr['metrics']})
            txt += f" - states: {', '.join(s for s in states if s)}"
        lines.append(txt)
    uninst = doc.get("uninstrumented_predictions") or []
    if uninst:
        lines.append(
            f"uninstrumented predictions: {len(uninst)} open "
            "preregistered prediction(s) have no metrics registry and "
            "can never close through the audited path - "
            + ", ".join(uninst))
    ee = doc.get("economic_evidence") or {}
    if ee.get("available"):
        ec = ee.get("status_counts") or {}
        lines.append(
            f"economic evidence: {ec.get('measurable_now', 0)}/"
            f"{ee.get('input_count')} inputs measurable-now "
            f"({ec.get('blocked', 0)} blocked, "
            f"{ec.get('partial_measurement_active', 0)} partial, "
            f"{ec.get('infrastructure_gap', 0)} infrastructure gap) - "
            "upgrades operator-gated")
    sd = doc.get("self_development") or {}
    agenda = sd.get("agenda") or []
    if agenda:
        top = agenda[0]
        lines.append(
            f"self-development: {len(agenda)} item(s), top "
            f"[{top.get('priority')}] "
            f"{str(top.get('summary', ''))[:90]}")
    grants = k.get("autonomy_grants") or []
    if grants:
        lines.append("autonomy grants: " + ", ".join(
            f"{g['action_class']}@{g['level']}"
            for g in grants))
    text = "\n".join(lines)
    return _console_text(text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--private-dir", default="data/private")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--venture", default=DEFAULT_VENTURE)
    ap.add_argument("--render", action="store_true",
                    help="human-readable text instead of JSON")
    args = ap.parse_args(argv)
    from ops.ledger_read import VID_RE
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    doc = build_status(args.ventures_dir, args.private_dir,
                       args.kernel_db, args.repo_root, args.venture)
    if args.render:
        print(render(doc))
    else:
        print(json.dumps(doc, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
