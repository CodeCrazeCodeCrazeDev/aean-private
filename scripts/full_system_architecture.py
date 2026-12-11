"""CLI for the canonical full-system architecture contract."""
from __future__ import annotations

import argparse
import json

from ops.architecture_registry import DEFAULT, load_architecture, validate_architecture


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "summary", "gaps", "show"))
    parser.add_argument("--architecture", default=str(DEFAULT))
    parser.add_argument("--status", default=None,
                        help="optional integration-gap status filter")
    args = parser.parse_args(argv)

    data = load_architecture(args.architecture)
    result = validate_architecture(data)
    if args.command == "show":
        print(json.dumps(data, indent=2, sort_keys=True))
        return 0
    if args.command == "gaps":
        rows = data.get("integration_gap_register", [])
        if args.status:
            rows = [row for row in rows if row.get("status") == args.status]
        print(json.dumps({"valid": result["valid"], "gaps": rows},
                         indent=2, sort_keys=True))
        return 0 if result["valid"] else 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
