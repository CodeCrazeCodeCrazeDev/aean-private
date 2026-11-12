"""approval_exec -- execute ONE approved pending item through the
kernel (approval-exec-v1).

    PYTHONPATH=. python scripts/approval_exec.py \
        --db data/kernel-beta.sqlite --item 3 \
        --venture aean-beta --private data/private

The operator decides in the cockpit/CLI; this script is the single
door through which an approved item reaches a provider. It builds the
provider ctx (contact book, private dirs, SMTP env), runs
Approvals.execute -- which re-verifies the payload hash, spawns the
task, issues the transient grant and records the receipt -- then
syncs executed email_send receipts into the venture ledger as
send_completed evidence so metrics can count the denominator.

Deciding is a cockpit/CLI act; executing is this script's act; both
are operator-initiated.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import envfile  # noqa: E402
from ops.approvals import Approvals  # noqa: E402
from ops.contacts import ContactBook  # noqa: E402
from ops.kernel import Operator  # noqa: E402
from ops.providers.email_smtp import smtp_config_from_env, send_email  # noqa: E402
from ops.providers.netlify_api import deploy, rollback  # noqa: E402
from ops.marketplace_bridge import (quote_issue_exec,  # noqa: E402
                                    quote_accept_exec)
from aean.memory import VentureWorkspace  # noqa: E402


def registry() -> dict:
    return {"email_send": send_email, "page_deploy": deploy,
            "page_rollback": rollback,
            "quote_issue": quote_issue_exec,
            "quote_accept": quote_accept_exec}


def build_ctx(args) -> dict:
    return {"contact_book": ContactBook(
                os.path.join(args.private, "contacts.sqlite")),
            "smtp": smtp_config_from_env(),
            "private_dir": args.private,
            "outbox": os.path.join(args.private, "outbox"),
            "marketplace_dir": args.marketplace,
            "kernel_db": args.db}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--item", type=int, default=None,
                    help="execute just this approved item")
    ap.add_argument("--all-approved", action="store_true",
                    help="execute every currently-approved item")
    ap.add_argument("--venture", default=None,
                    help="ledger venture id for send-evidence sync")
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--marketplace", default="data/marketplace",
                    help="dir holding the marketplace catalogs")
    ap.add_argument("--env", default=".env")
    args = ap.parse_args(argv)

    envfile.load(args.env)   # AEAN_SMTP_*, NETLIFY_AUTH_TOKEN
    op = Operator(args.db)
    appr = Approvals(op)
    reg = registry()
    ctx = build_ctx(args)

    # ctx for providers is handed through execute's lambda — the
    # Approvals executor passes {op, item_id}; we wrap to add ours.
    def wrap(fn):
        def inner(payload, _ctx):
            return fn(payload, ctx)
        return inner
    reg = {k: wrap(v) for k, v in reg.items()}

    targets = []
    if args.item is not None:
        targets.append(args.item)
    elif args.all_approved:
        targets = [r["id"] for r in appr.history()
                   if r["status"] == "approved"]
    else:
        sys.exit("pass --item ID or --all-approved")
    results = []
    for item_id in targets:
        results.append(appr.execute(item_id, reg))

    synced = 0
    if args.venture:
        path = os.path.join(args.ventures_dir, f"{args.venture}.jsonl")
        if os.path.exists(path):
            ws = VentureWorkspace(path, venture_id=args.venture)
            from ops.metrics import sync_send_evidence
            synced = sync_send_evidence(ws, op)

    orphans = appr.orphan_receipts()
    print(json.dumps({"executed": results,
                      "send_evidence_synced": synced,
                      "orphan_receipts": orphans},
                     indent=1, default=str))
    if orphans:
        return 2     # a receipt with no executed approval — release gate
    return 0


if __name__ == "__main__":
    sys.exit(main())
