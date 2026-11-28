"""CLI for economic-evidence-v1. Read-only."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.economic_evidence import scan, render


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model",
                    default="data/economics/software_selection_economic_model_v1.json")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)
    report = scan(args.model, kernel_db=args.kernel_db,
                  ventures_dir=args.ventures_dir)
    if args.render:
        print(render(report))
    else:
        print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
