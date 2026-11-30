"""Outcome-side control loop for one venture (outcome-loop-v1).

Closes the measured-decision loop the sleep cycle only counted:
    preregistered prediction -> operator-approved action ->
    realized result/outcomes -> typed error attribution ->
    reopen recommendation -> (optionally) recorded reopen.

Read-only by default: prints the review and the reopen
recommendations. `--apply` appends a hash-chained `reopen` event per
recommendation via VentureWorkspace.reopen_on_outcome -- the ledger
stays append-only, the trigger is named, and no external action is
taken. `--db` additionally reconciles the ledger into the kernel and
lists the imported kernel reports linked to falsified proposals, so
the operator knows which draft claims to re-verify. Reports are NOT
re-statused: imported rows are draft-only by contract.

    PYTHONPATH=. python scripts/outcome_loop.py \
        --jsonl data/ventures/reply-time.jsonl
    PYTHONPATH=. python scripts/outcome_loop.py \
        --jsonl data/ventures/reply-time.jsonl --db data/kernel.sqlite
    PYTHONPATH=. python scripts/outcome_loop.py \
        --jsonl data/ventures/reply-time.jsonl --apply
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from aean.memory import VentureWorkspace
from ops import ledger_read

PROTOCOL = "outcome-loop-v1"


def _ledger_diag(view) -> dict:
    return {"path": view.path, "venture": view.venture_id,
            "ok": view.ok, "chain_ok": view.chain["ok"],
            "semantic_ok": view.semantic_verified,
            "verification_error": view.verification_error,
            "events": len(view.events), "warnings": view.warnings}


def _untrusted_report(args, view=None, error: str | None = None) -> dict:
    diag = (_ledger_diag(view) if view is not None else
            {"path": args.jsonl, "venture": None, "ok": False,
             "chain_ok": False, "semantic_ok": False,
             "verification_error": error,
             "events": 0, "warnings": []})
    if error and view is not None:
        diag["verification_error"] = error
        diag["ok"] = False
    return {"protocol": PROTOCOL, "jsonl": args.jsonl,
            "ledger": diag,
            "review": None, "reopens_applied": [],
            "recommendation": "operator_review",
            "reasons": ["venture ledger untrusted: "
                        + str(diag["verification_error"])]}


def load_workspace(jsonl_path: str) -> VentureWorkspace:
    view = ledger_read.load(jsonl_path)
    if not view.ok or view.venture_id is None:
        raise ValueError(
            "venture ledger untrusted: "
            + str(view.verification_error or "no signed genesis"))
    return VentureWorkspace(jsonl_path, venture_id=view.venture_id)


def linked_kernel_reports(db_path: str, jsonl_path: str,
                          proposal_ids: list[str]) -> list[dict]:
    """Kernel reports whose imported event excerpt names a falsified
    proposal id -> the draft claims an operator should re-verify.
    Read-only: locators are `path#hash` prefixes on artifacts."""
    from ops import Operator
    op = Operator(db_path)
    try:
        loc = os.path.abspath(jsonl_path) + "#%"
        out = []
        for pid in proposal_ids:
            rows = op.db.execute(
                "SELECT DISTINCT r.id, r.claim, r.provenance, r.status "
                "FROM reports r JOIN artifacts a ON a.id IN "
                "(SELECT value FROM json_each(r.evidence)) "
                "WHERE a.locator LIKE ? AND a.excerpt LIKE ?",
                (loc, f"%{pid}%")).fetchall()
            out += [{"report_id": r["id"], "proposal_id": pid,
                     "claim": r["claim"], "provenance": r["provenance"],
                     "status": r["status"]} for r in rows]
        return out
    finally:
        op.db.close()


def run(args) -> dict:
    try:
        view = ledger_read.load(args.jsonl)
    except (OSError, UnicodeError) as exc:
        return _untrusted_report(args, error=f"ledger unreadable: {exc}")
    if not view.ok or view.venture_id is None:
        return _untrusted_report(
            args, view,
            error=view.verification_error or "ledger has no signed genesis")
    try:
        ws = VentureWorkspace(args.jsonl, venture_id=view.venture_id)
    except (OSError, ValueError) as exc:
        return _untrusted_report(
            args, view, error=f"trusted ledger could not reopen: {exc}")
    review = ws.outcome_review(confirm_tol=args.confirm_tol,
                               miss_tol=args.miss_tol)
    applied = []
    if args.apply:
        for rec in review["reopen_recommendations"]:
            ev = ws.reopen_on_outcome(rec["proposal_id"],
                                      rec["outcome_id"],
                                      trigger=rec["trigger"],
                                      detail=rec["reason"])
            applied.append({"reopen_id": ev["id"],
                            "proposal_id": rec["proposal_id"],
                            "trigger": rec["trigger"]})
        if applied:
            review = ws.outcome_review(confirm_tol=args.confirm_tol,
                                       miss_tol=args.miss_tol)
    falsified = [p["id"] for p in review["proposals"]
                 if p.get("band") == "miss"
                 or (p.get("falsifier_check") or {}).get("crossed")]
    out = {"protocol": PROTOCOL, "jsonl": args.jsonl,
           "ledger": _ledger_diag(view),
           "review": review, "reopens_applied": applied}
    if args.db:
        from ops.jsonl_bridge import import_venture_workspace, reconcile
        from ops import Operator
        op = Operator(args.db)
        try:
            out["reconcile"] = {
                "import": import_venture_workspace(op, args.jsonl),
                "check": reconcile(op, args.jsonl)}
        finally:
            op.db.close()
        out["revalidate_reports"] = linked_kernel_reports(
            args.db, args.jsonl, falsified)
    n_recs = len(review["reopen_recommendations"])
    if applied or n_recs or falsified or review["awaiting_outcome"]:
        out["recommendation"] = "operator_review"
        reasons = []
        if n_recs:
            reasons.append(f"{n_recs} reopen recommendation(s) pending")
        if applied:
            reasons.append(f"{len(applied)} reopen event(s) recorded")
        if falsified:
            reasons.append(f"{len(falsified)} proposal(s) falsified "
                           f"(|err| >= {args.miss_tol})")
        if review["awaiting_outcome"]:
            reasons.append(f"{len(review['awaiting_outcome'])} approved "
                           "proposal(s) awaiting outcome")
            overdue = [p for p in review["awaiting_outcome"]
                       if p["overdue"]]
            if overdue:
                reasons.append(f"{len(overdue)} past declared "
                               "pending window: " + ", ".join(
                                   p["proposal_id"] for p in overdue))
        out["reasons"] = reasons
    else:
        out["recommendation"] = "no_action"
        out["reasons"] = []
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jsonl", required=True,
                    help="venture workspace JSONL (hash-verified on open)")
    ap.add_argument("--db", default=None,
                    help="kernel SQLite for reconcile + linked-report scan")
    ap.add_argument("--confirm-tol", type=float, default=0.10)
    ap.add_argument("--miss-tol", type=float, default=0.25)
    ap.add_argument("--apply", action="store_true",
                    help="record recommended reopen events in the ledger")
    ap.add_argument("--out", default=None,
                    help="report path (default: print only)")
    args = ap.parse_args(argv)
    text = json.dumps(run(args), indent=2, default=str)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)),
                    exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
