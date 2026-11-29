"""CLI for decision-trace-v1 — read-only end-to-end trace projection.

  PYTHONPATH=. python scripts/decision_trace.py
  PYTHONPATH=. python scripts/decision_trace.py --render
  PYTHONPATH=. python scripts/decision_trace.py --venture reply-time
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ops.decision_trace import collect, render, resume_checkpoint  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--venture", default=None,
                    help="restrict output to one venture")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--resume-proposal", help="read one proposal checkpoint")
    args = ap.parse_args(argv)

    if args.resume_proposal:
        if not args.venture or args.render:
            ap.error("--resume-proposal requires --venture and JSON output")
        report = resume_checkpoint(args.ventures_dir, args.db,
                                   args.venture, args.resume_proposal)
        print(json.dumps(report, indent=1))
        return 0

    report = collect(args.ventures_dir,
                     args.db if os.path.exists(args.db) else None)
    if args.venture:
        report["ventures"] = {k: v for k, v in report["ventures"].items()
                              if k == args.venture}
    if args.render:
        print(render(report))
    else:
        print(json.dumps(report, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
