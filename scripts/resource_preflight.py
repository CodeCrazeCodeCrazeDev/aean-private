"""CLI for research resource measurement and preflight.

Examples:
    PYTHONPATH=. python scripts/resource_preflight.py measure
    PYTHONPATH=. python scripts/resource_preflight.py check --min-ram-mb 256 --min-disk-mb 128
    PYTHONPATH=. python scripts/resource_preflight.py scan-disposable
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.research_resources import preflight, resource_snapshot, \
    scan_disposable_artifacts


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("measure")
    check = sub.add_parser("check")
    check.add_argument("--path", default=".")
    check.add_argument("--min-ram-mb", type=float, default=256.0)
    check.add_argument("--min-disk-mb", type=float, default=128.0)
    check.add_argument("--max-ram-used-percent", type=float, default=97.0)
    scan = sub.add_parser("scan-disposable")
    scan.add_argument("--root", default="data")
    args = ap.parse_args(argv)

    if args.command == "measure":
        print(json.dumps(resource_snapshot(), indent=2, sort_keys=True))
        return 0
    if args.command == "scan-disposable":
        print(json.dumps(scan_disposable_artifacts(args.root), indent=2,
                         sort_keys=True))
        return 0
    report = preflight(
        args.path,
        min_ram_available_bytes=int(args.min_ram_mb * 1024**2),
        min_disk_free_bytes=int(args.min_disk_mb * 1024**2),
        max_ram_used_percent=args.max_ram_used_percent,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
