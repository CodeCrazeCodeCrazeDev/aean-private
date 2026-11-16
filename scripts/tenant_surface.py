"""Inspect or verify the AEAN tenant-bearing data-access inventory."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.tenant_surface import report


ROOT = Path(__file__).resolve().parents[1]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "verify"))
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    result = report(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if args.command == "inspect" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
