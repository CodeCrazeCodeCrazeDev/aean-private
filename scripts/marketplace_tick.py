"""marketplace-tick-v1 — one proactive entrepreneur pass.

    PYTHONPATH=. python scripts/marketplace_tick.py \
        --db data/kernel-beta.sqlite --venture aean-beta \
        --customers cust-a,cust-b --marketplace data/marketplace

Scans listed packages x the supplied customer aliases for quote gaps
and files quote_issue approval requests into the kernel queue. The
ONLY effect is pending_items rows — the operator approves in the
cockpit, approval_exec executes. Idempotent across repeated ticks.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from ops.approvals import Approvals          # noqa: E402
from ops.kernel import Operator              # noqa: E402
from ops.marketplace_bridge import tick_marketplace  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--venture", required=True,
                    help="venture NAME (resolved to kernel id)")
    ap.add_argument("--customers", default="",
                    help="comma-separated customer aliases")
    ap.add_argument("--customers-file", default=None,
                    help="file with one customer alias per line")
    ap.add_argument("--marketplace", default="data/marketplace")
    ap.add_argument("--requested-by", default="founder_tick")
    ap.add_argument("--max-new", type=int, default=10)
    args = ap.parse_args(argv)

    customers = [c.strip() for c in args.customers.split(",")
                 if c.strip()]
    if args.customers_file:
        with open(args.customers_file, encoding="utf-8") as f:
            customers += [ln.strip() for ln in f
                          if ln.strip() and not ln.startswith("#")]
    customers = sorted(set(customers))
    if not customers:
        ap.error("no customers — pass --customers or "
                 "--customers-file")

    op = Operator(args.db)
    try:
        row = op.db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (args.venture,)).fetchone()
        if row is None:
            ap.error(f"unknown venture {args.venture!r}")
        appr = Approvals(op)
        out = tick_marketplace(appr, row["id"], customers,
                               requested_by=args.requested_by,
                               marketplace_dir=args.marketplace,
                               db_path=args.db, max_new=args.max_new)
        print(json.dumps(out, indent=1, default=str))
        return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
