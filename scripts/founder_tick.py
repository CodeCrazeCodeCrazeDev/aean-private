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
from ops.ledger_read import load_venture, workspace_for  # noqa: E402
from ops.metrics import load_registry  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", default=None, help="kernel sqlite path")
    ap.add_argument("--private", default="data/private")
    args = ap.parse_args(argv)

    view = load_venture(args.ventures_dir, args.venture)
    registry_path = os.path.join(
        args.ventures_dir, f"{args.venture}-metrics.json")
    registry = (load_registry(registry_path)
                if os.path.exists(registry_path) else [])

    ctx = {"ledger": view, "registry": registry}
    if args.db and os.path.exists(args.db):
        from ops.kernel import Operator
        from ops.approvals import Approvals
        op = Operator(args.db)
        row = op.db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (args.venture,)).fetchone()
        if row:
            appr = Approvals(op)
            ctx["pending"] = appr.pending(row["id"])
        op.db.close()
    contacts_db = os.path.join(args.private, "contacts.sqlite")
    if os.path.exists(contacts_db):
        from ops.contacts import ContactBook
        book = ContactBook(contacts_db)
        ctx["contacts"] = {"eligible": sum(
            1 for c in book.list(args.venture)
            if not c.get("suppressed"))}
        book.close()
    from ops.providers.send_guard import cap_status
    ctx["send_state"] = cap_status(args.private)

    print(json.dumps(tick(ctx), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
