"""CLI for calibration-v1. Read-only."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.calibration import scan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ventures-dir", default="data/ventures")
    args = ap.parse_args(argv)
    print(json.dumps(scan(args.ventures_dir), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
