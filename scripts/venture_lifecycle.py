"""venture-lifecycle-v1 CLI — read-only lifecycle position report.

  python scripts/venture_lifecycle.py show --venture reply-time
  python scripts/venture_lifecycle.py list
  python scripts/venture_lifecycle.py show --venture aean-beta \
      --kernel-db data/kernel-beta.sqlite

Read-only: never constructs VentureWorkspace (which appends on missing
files), opens kernel dbs mode=ro, writes nothing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ops import venture_lifecycle as vl  # noqa: E402

DEFAULT_VENTURES = "data/ventures"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("show", "list"))
    parser.add_argument("--venture", default=None)
    parser.add_argument("--ventures-dir", default=DEFAULT_VENTURES)
    parser.add_argument("--kernel-db", default=None)
    parser.add_argument("--marketplace-dir", default=None)
    parser.add_argument("--contract", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "show":
        if not args.venture:
            parser.error("show requires --venture")
        doc = vl.project_venture(args.ventures_dir, args.venture,
                                 kernel_db=args.kernel_db,
                                 marketplace_dir=args.marketplace_dir,
                                 contract_path=args.contract)
    else:
        doc = vl.summarize(args.ventures_dir, kernel_db=args.kernel_db,
                           marketplace_dir=args.marketplace_dir,
                           contract_path=args.contract)

    if args.json:
        print(json.dumps(doc, indent=2, sort_keys=True))
        return 0

    if args.command == "list":
        print(f"{'venture':<24} {'position':<16} {'chain':<6} coverage")
        for row in doc["ventures"]:
            cov = " ".join(f"{s}:{row['coverage'][s][:4]}"
                           for s in vl.STAGES)
            print(f"{row['venture_id']:<24} {row['position']:<16} "
                  f"{'ok' if row['chain_ok'] else 'BROKEN':<6} {cov}")
            print(f"    next: {row['next_step']}")
        if doc["contract_errors"]:
            print("contract warnings:", *doc["contract_errors"],
                  file=sys.stderr)
        return 0

    print(f"venture: {doc['venture_id']}  type: {doc['business_type']}")
    print(f"chain: {'ok' if doc['chain_ok'] else 'BROKEN at checked=' + str(doc['chain_checked'])}")
    print(f"position: {doc['position']}  skipped: {doc['skipped_stages'] or '-'}")
    print(f"next: {doc['next_step']}")
    for sid in vl.STAGES:
        st = doc["stages"][sid]
        gate = st["exit_gate"] or "(contract unbound)"
        print(f"  {sid:<9} {st['coverage']:<24} signals={st['signals']}")
        print(f"            exit gate: {gate}")
    if doc["contract_errors"]:
        print("contract warnings:", *doc["contract_errors"],
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
