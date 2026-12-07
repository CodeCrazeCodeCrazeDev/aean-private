"""Record operator minutes against a venture activity (operator-time-v1).

Usage:
  PYTHONPATH=. python scripts/record_operator_time.py --venture aean-beta \
      --activity acquisition --minutes 25 --note "coding weekend replies"

Self-reported time; basis reported_by_source. Records nothing else and
authorizes nothing.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.kernel import Operator
from ops.operator_time import ACTIVITY_CLASSES, record, totals


def _venture_id(op, name):
    row = op.db.execute(
        "SELECT id FROM ventures WHERE name=?", (name,)).fetchone()
    if row is None:
        raise SystemExit(f"venture not found in kernel: {name!r}")
    return row[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--venture", default=None,
                    help="venture name; omit for venture-independent time")
    ap.add_argument("--activity", required=True,
                    choices=ACTIVITY_CLASSES)
    ap.add_argument("--minutes", required=True, type=float)
    ap.add_argument("--note", default="")
    ap.add_argument("--actor", default="operator",
                    help="tenant principal used for guarded reads/writes")
    ap.add_argument("--totals", action="store_true",
                    help="just print totals, record nothing")
    args = ap.parse_args(argv)

    op = Operator(args.kernel_db)
    try:
        vid = _venture_id(op, args.venture) if args.venture else None
        if args.totals:
            print(json.dumps(
                totals(op, vid, principal_id=args.actor),
                indent=1, sort_keys=True))
            return 0
        row_id = record(op, vid, args.activity, args.minutes,
                        note=args.note, recorded_by=args.actor)
        print(json.dumps({"recorded": row_id,
                          "basis": "reported_by_source",
                          "venture_id": vid,
                          "activity_class": args.activity,
                          "minutes": args.minutes}))
        return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
