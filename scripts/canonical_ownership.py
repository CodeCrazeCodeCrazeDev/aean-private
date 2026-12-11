"""Run the canonical-ownership-v1 read-only boundary audit."""
from __future__ import annotations

import argparse
import json

from ops.canonical_ownership import audit_canonical_ownership


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-db")
    parser.add_argument("--venture-ledger", action="append", default=[])
    parser.add_argument("--work-order-catalog", action="append", default=[])
    args = parser.parse_args(argv)
    result = audit_canonical_ownership(
        kernel_db=args.kernel_db,
        venture_ledgers=args.venture_ledger,
        work_order_catalogs=args.work_order_catalog)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
