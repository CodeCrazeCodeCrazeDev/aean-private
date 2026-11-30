"""validation_sprint -- read-only measurement snapshot for the aean-beta
validation pack.

Computes the pack's stop/continue inputs from executed send receipts and
operator-coded reply evidence. It sends nothing, records nothing, closes no
metric, records no payment, and does not make the operator's decision.

    PYTHONPATH=. python scripts/validation_sprint.py --venture aean-beta
    PYTHONPATH=. python scripts/validation_sprint.py --json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.validation_sprint import format_text, load_report  # noqa: E402
from ops.ledger_read import VID_RE  # noqa: E402
from datetime import date as _date  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--venture", default="aean-beta")
    ap.add_argument("--dir", default="data/ventures")
    ap.add_argument("--today", default=None,
                    help="ISO date override for reproducible horizon checks")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not VID_RE.match(args.venture or ""):
        ap.error(f"invalid venture id: {args.venture!r}")
    if args.today:
        try:
            _date.fromisoformat(args.today)
        except ValueError:
            ap.error(f"invalid --today: {args.today!r} (expected YYYY-MM-DD)")

    doc = load_report(args.dir, args.venture, today=args.today)
    if args.json:
        print(json.dumps(doc, indent=2, sort_keys=True))
    else:
        print(format_text(doc))
    return 0 if doc["ledger"]["chain_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
