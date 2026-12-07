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
from ops.tenant_contacts import TenantContactBridge  # noqa: E402
from ops.providers.email_smtp import smtp_config_from_env, send_email  # noqa: E402
from ops.providers.send_guard import cap_status  # noqa: E402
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
    return {"smtp": smtp_config_from_env(),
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
    ap.add_argument("--contacts-db", default=None,
                    help="override contact sqlite path (default: "
                         "<private>/contacts.sqlite); must match the "
                         "address book used when the item was queued")
    ap.add_argument("--marketplace", default="data/marketplace",
                    help="dir holding the marketplace catalogs")
    ap.add_argument("--env", default=".env")
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args(argv)

    envfile.load(args.env)   # AEAN_SMTP_*, NETLIFY_AUTH_TOKEN
    op = Operator(args.db)
    raw_book = None
    contact_bridge = None
    try:
        appr = Approvals(op)
        reg = registry()
        base_ctx = build_ctx(args)
        scope_vid = None
        if args.venture:
            row = op.db.execute(
                "SELECT id FROM ventures WHERE name=?",
                (args.venture,)).fetchone()
            if row is None:
                sys.exit(f"venture {args.venture} not found in kernel")
            scope_vid = row["id"]

        # ctx for providers is handed through execute's lambda — the
        # Approvals executor passes {op, item_id}; we wrap to add ours.
        # The private contact store is opened lazily: non-email kinds
        # must not depend on, or create, contacts.sqlite.
        def wrap(kind, fn):
            def inner(payload, _ctx):
                nonlocal raw_book, contact_bridge
                ctx = dict(base_ctx)
                if kind == "email_send":
                    if contact_bridge is None:
                        raw_book = ContactBook(
                            args.contacts_db or os.path.join(
                                args.private, "contacts.sqlite"))
                        contact_bridge = TenantContactBridge(
                            op, raw_book)
                    item = appr._get(_ctx["item_id"])
                    ctx["contact_book"] = contact_bridge.scoped_or_legacy(
                        item["venture_id"], "operator",
                        expected_label=args.venture)
                return fn(payload, ctx)
            return inner
        reg = {kind: wrap(kind, provider)
               for kind, provider in reg.items()}

        targets = []
        if args.item is not None:
            targets.append(args.item)
        elif args.all_approved:
            targets = [r["id"] for r in appr.history(
                principal_id="operator")
                       if r["status"] == "approved"
                       and (scope_vid is None
                            or r["venture_id"] == scope_vid)]
        else:
            sys.exit("pass --item ID or --all-approved")
        results = []
        for item_id in targets:
            item = appr._get(item_id)
            if scope_vid is not None and item["venture_id"] != scope_vid:
                sys.exit(f"item {item_id} does not belong to venture "
                         f"{args.venture}")
            # send spacing (send-guard-v1, MIN_SECONDS_BETWEEN): a live
            # email_send inside the wait window stays approved and is
            # reported skipped rather than executed early. Dry-run
            # exec (smtp unset) does not consume the clock and is not
            # gated; non-send kinds are never gated.
            if (item["kind"] == "email_send"
                    and base_ctx["smtp"] is not None):
                cap = cap_status(args.private)
                if not cap["under_cap"]:
                    results.append({"item": item_id,
                                    "skipped": "daily_send_cap",
                                    "sent_today": cap["sent_today"],
                                    "cap": cap["cap"]})
                    continue
                if cap["wait_seconds"] > 0:
                    results.append({"item": item_id,
                                    "skipped": "send_spacing",
                                    "wait_seconds": cap["wait_seconds"]})
                    continue
            results.append(appr.execute(
                item_id, reg, agent_id="operator"))

        synced = 0
        if args.venture:
            try:
                from ops.ledger_read import workspace_for
                path = workspace_for(args.ventures_dir, args.venture)
            except ValueError as exc:
                sys.exit(str(exc))
            if os.path.exists(path):
                ws = VentureWorkspace(path, venture_id=args.venture)
                from ops.metrics import sync_send_evidence
                synced = sync_send_evidence(ws, op,
                                            principal_id=args.principal)

        orphans = appr.orphan_receipts(principal_id="operator")
        print(json.dumps({"executed": results,
                          "send_evidence_synced": synced,
                          "orphan_receipts": orphans},
                         indent=1, default=str))
        return 2 if orphans else 0  # orphan receipt is a release-gate failure
    finally:
        if raw_book is not None:
            raw_book.close()
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
