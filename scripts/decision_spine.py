"""decision_spine -- unified read-only decision report for one
venture (decision-spine-v1). Runs every registered policy arm over
one shared context and prints merged, provenance-labeled cards.
--rows dumps proposal->result pairs across all venture ledgers.

    PYTHONPATH=. python scripts/decision_spine.py --venture reply-time \
        --db data/kernel-beta.sqlite --private data/private
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.decision_spine import build_context, run, decision_rows  # noqa: E402
from ops.ledger_read import VID_RE  # noqa: E402
from datetime import date as _date  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", default=None, help="kernel sqlite path")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--marketplace", default="data/marketplace")
    ap.add_argument("--today", default=None,
                    help="ISO date override (deterministic reports)")
    ap.add_argument("--rows", action="store_true",
                    help="dump proposal->result decision rows across "
                         "all ledgers instead of the card report")
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args(argv)
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    if args.today:
        try:
            _date.fromisoformat(args.today)
        except ValueError:
            ap.error(f"invalid --today: {args.today!r} (expected YYYY-MM-DD)")

    if args.rows:
        out = decision_rows(args.ventures_dir)
    else:
        ctx = build_context(
            args.ventures_dir, args.venture, today=args.today,
            kernel_db=args.db, private_dir=args.private,
            marketplace_dir=args.marketplace,
            principal_id=args.principal)
        out = run(ctx)
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
