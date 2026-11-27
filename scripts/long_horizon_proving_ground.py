"""Run the AEAN adversarial long-horizon proving ground."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.long_horizon_proving_ground import run_proving_ground, write_report  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None,
                    help="isolated scratch directory; default data/private/long_horizon_pg/<ts>")
    ap.add_argument("--kernel-db", default=None,
                    help="optional source kernel sqlite copied into isolation")
    ap.add_argument("--venture", default="proving-ground",
                    help="venture name; must exist when --kernel-db is supplied")
    ap.add_argument("--output", default=None)
    args = ap.parse_args(argv)
    workdir = args.workdir or os.path.join(
        "data", "private", "long_horizon_pg", time.strftime("%Y%m%d-%H%M%S"))
    report = run_proving_ground(workdir, source_kernel_db=args.kernel_db,
                                venture_name=args.venture)
    if args.output:
        report["report_path"] = write_report(report, args.output)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["summary"]["scenarios_passed"] == report["summary"]["scenarios_total"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
