"""CLI for learning-readiness-v1. Read-only."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.learning_readiness import scan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--venture", default="aean-beta")
    args = ap.parse_args(argv)
    print(json.dumps(scan(args.ventures_dir, args.venture),
                     indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
