"""Manage and verify Kernel-owned contact venture bindings."""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.contacts import ContactBook  # noqa: E402
from ops.kernel import Operator  # noqa: E402
from ops.tenant_contacts import TenantContactBridge  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/kernel-beta.sqlite")
    parser.add_argument("--contacts", default="data/private/contacts.sqlite")
    sub = parser.add_subparsers(dest="command", required=True)

    bind = sub.add_parser("bind")
    bind.add_argument("--venture-id", type=int, required=True)
    bind.add_argument("--label", required=True)
    bind.add_argument("--actor", default="operator")

    release = sub.add_parser("release")
    release.add_argument("--venture-id", type=int, required=True)
    release.add_argument("--actor", default="operator")

    verify_cmd = sub.add_parser("verify")
    verify_cmd.add_argument("--principal", default=None,
                            help="executing principal id — required "
                                 "once the tenant layer is initialized")
    args = parser.parse_args(argv)

    operator = Operator(args.db)
    book = ContactBook(args.contacts)
    bridge = TenantContactBridge(operator, book)
    try:
        if args.command == "bind":
            result = bridge.bind(
                args.label, args.venture_id, by=args.actor)
        elif args.command == "release":
            result = bridge.release(args.venture_id, by=args.actor)
        else:
            result = bridge.verify(principal_id=args.principal)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("valid", True) else 2
    finally:
        book.close()
        operator.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
