"""import_contacts -- CSV -> data/private/contacts.sqlite.

    PYTHONPATH=. python scripts/import_contacts.py \
        --csv data/private/contacts.csv --venture aean-beta --assert-warm

`--assert-warm` is the operator's attestation: rows whose basis is
warm (default) only import when you pass it — the flag IS the
assertion. `inbound_optin`/`public_invite` rows never need it.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.contacts import ContactBook  # noqa: E402
from ops.kernel import Operator, PermissionDenied  # noqa: E402
from ops.tenant_contacts import TenantContactBridge  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--venture", required=True)
    ap.add_argument("--db", default="data/private/contacts.sqlite")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--venture-id", type=int)
    ap.add_argument("--actor", default="operator")
    ap.add_argument("--assert-warm", action="store_true",
                    help="I attest I have a prior relationship with "
                         "the warm rows in this file")
    args = ap.parse_args(argv)
    raw_book = ContactBook(args.db)
    op = Operator(args.kernel_db)
    try:
        bridge = TenantContactBridge(op, raw_book)
        venture_id = args.venture_id
        if venture_id is None:
            row = op.db.execute(
                "SELECT id FROM ventures WHERE name=?", (args.venture,)
            ).fetchone()
            venture_id = row["id"] if row else -1
        if bridge.tenant_layer_initialized() and venture_id < 0:
            raise PermissionDenied(
                "--venture-id or an existing exact Kernel venture is required")
        book = bridge.scoped_or_legacy(
            venture_id, args.actor, expected_label=args.venture)
        out = book.import_csv(
            args.csv, args.venture,
            operator_assertion=args.assert_warm)
        print(json.dumps(out, indent=1))
        return 0
    finally:
        raw_book.close()
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
