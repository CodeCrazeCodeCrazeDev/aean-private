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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--venture", required=True)
    ap.add_argument("--db", default="data/private/contacts.sqlite")
    ap.add_argument("--assert-warm", action="store_true",
                    help="I attest I have a prior relationship with "
                         "the warm rows in this file")
    args = ap.parse_args(argv)
    book = ContactBook(args.db)
    out = book.import_csv(args.csv, args.venture,
                          operator_assertion=args.assert_warm)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
