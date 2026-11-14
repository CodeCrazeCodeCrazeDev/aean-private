"""Run AEAN's read-only structural consistency audit."""
from __future__ import annotations

import argparse
import json

from ops.store_consistency import audit_stores


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-db")
    parser.add_argument("--venture-ledger", action="append", default=[])
    parser.add_argument("--catalog", action="append", default=[])
    args = parser.parse_args(argv)
    result = audit_stores(
        kernel_db=args.kernel_db,
        venture_ledgers=args.venture_ledger,
        catalogs=args.catalog)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

