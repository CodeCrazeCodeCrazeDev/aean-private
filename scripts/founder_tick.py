"""founder_tick -- emit deterministic recommendation cards for one
venture (founder-tick-v1). Read-only: prints cards, never writes.

    PYTHONPATH=. python scripts/founder_tick.py --venture aean-beta \
        --db data/kernel-beta.sqlite --private data/private
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.founder_tick import tick  # noqa: E402
from ops.ledger_read import VID_RE, load_venture, workspace_for  # noqa: E402
from ops.metrics import load_registry  # noqa: E402


def marketplace_cards(mdir: str, customers: list[str]) -> list:
    """Proposal cards from the marketplace catalog — listed packages
    x customer aliases with no live quote. Read-only; absent catalogs
    or corrupt files yield [] (or an error card), never a crash."""
    import os
    ppath = os.path.join(mdir, "packages.json")
    qpath = os.path.join(mdir, "quotes.json")
    if not (os.path.exists(ppath) and os.path.exists(qpath)):
        return []
    try:
        from ops.marketplace_bridge import scan_for_proposals
        from ops.package_registry import PackageRegistry
        from ops.quotes import QuoteRegistry
        pkgs = PackageRegistry.load(ppath)
        quotes = QuoteRegistry.load(qpath)
        return scan_for_proposals(pkgs, quotes, customers)
    except Exception as e:  # noqa: BLE001
        return [{"kind": "marketplace_error",
                 "detail": str(e)[:200]}]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", default=None, help="kernel sqlite path")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--marketplace", default="data/marketplace")
    ap.add_argument("--principal", default="operator",
                    help="executing principal id — must be a tenant "
                         "member on owned ventures")
    args = ap.parse_args(argv)
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")

    view = load_venture(args.ventures_dir, args.venture)
    registry_path = os.path.join(
        args.ventures_dir, f"{args.venture}-metrics.json")
    registry = (load_registry(registry_path)
                if os.path.exists(registry_path) else [])

    ctx = {"ledger": view, "registry": registry}
    if registry:
        from ops.validation_sprint import applies, report
        if applies(registry):
            ctx["validation_sprint"] = report(view.events,
                                              venture=args.venture)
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
                appr = Approvals(op)
                ctx["pending"] = appr.pending(
                    vid, principal_id=args.principal)
        contacts_db = os.path.join(args.private, "contacts.sqlite")
        customers = []
        if os.path.exists(contacts_db):
            from ops.contacts import ContactBook
            raw_book = ContactBook(contacts_db)
            book = raw_book
            if op is not None:
                from ops.tenant_contacts import TenantContactBridge
                book = TenantContactBridge(op, raw_book).scoped_or_legacy(
                    vid if vid is not None else -1, args.principal,
                    expected_label=args.venture)
            clist = book.list(args.venture)
            ctx["contacts"] = {"eligible": sum(
                1 for c in clist if not c.get("suppressed"))}
            customers = [c.get("alias") for c in clist
                         if not c.get("suppressed") and c.get("alias")]
            raw_book.close()
            raw_book = None
        if op is not None:
            if vid is not None:
                from ops.selection_closeout import followups_due
                ctx["selection_followups"] = followups_due(
                    op, vid, principal_id=args.principal)
            op.db.close()
            op = None
        from ops.providers.send_guard import cap_status
        try:
            from ops.learning_readiness import scan as _lr_scan
            ctx["learning_readiness"] = _lr_scan(
                args.ventures_dir, args.venture)
        except Exception:  # measurement must never crash the tick
            pass
        ctx["send_state"] = cap_status(args.private)
        from ops import venture_lifecycle as vl
        ctx["lifecycle"] = vl.project_venture(
            args.ventures_dir, args.venture,
            kernel_db=(args.db if args.db and os.path.exists(args.db)
                       else None),
            marketplace_dir=(args.marketplace
                             if os.path.isdir(args.marketplace) else None))
        from ops.self_development import scan as _self_dev
        ctx["self_development"] = _self_dev(
            args.ventures_dir,
            kernel_db=(args.db if args.db and os.path.exists(args.db)
                       else None),
            marketplace_dir=(args.marketplace
                             if os.path.isdir(args.marketplace) else None))

        out = tick(ctx)
        out["marketplace_proposals"] = marketplace_cards(
            args.marketplace, customers)
        print(json.dumps(out, indent=1, default=str))
        return 0
    finally:
        if raw_book is not None:
            raw_book.close()
        if op is not None:
            op.db.close()


if __name__ == "__main__":
    sys.exit(main())
