"""sync_inbound -- one CLI that polls every inbound channel for a
venture (sync-inbound-v1).

    PYTHONPATH=. python scripts/sync_inbound.py \
        --venture aean-beta --db data/kernel-beta.sqlite

Channels, each independently optional:

  drop dir   data/private/inbox/<venture>/*.eml  -- no grant needed;
             the operator dropping a file IS the authorization.
  IMAP       needs an approved 'mail_poll' grant in the queue AND
             AEAN_IMAP_* set (via .env or the real environment).
  waitlist   needs an approved 'forms_pull' grant AND
             NETLIFY_AUTH_TOKEN + NETLIFY_SITE_ID.
  --csv P    Netlify submissions CSV export fallback -- no grant;
             the operator exporting and naming the file is the act.

Grant checks live inside ops.inbound.poll_imap /
ops.waitlist.poll_netlify -- this script catches PermissionDenied and
reports "skipped" so a weekly run does whatever is authorized without
crashing. Raw mail stays in data/private/; the ledger only gets
alias + excerpt evidence.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import envfile  # noqa: E402
from ops.contacts import ContactBook  # noqa: E402
from ops.controls import Controls  # noqa: E402
from ops.inbound import poll_dropdir, poll_imap  # noqa: E402
from ops.kernel import Operator, PermissionDenied  # noqa: E402
from ops.tenant_contacts import TenantContactBridge  # noqa: E402
from ops.waitlist import import_csv, poll_netlify  # noqa: E402
from aean.memory import VentureWorkspace  # noqa: E402


def _vid(op: Operator, name: str) -> int:
    row = op.db.execute("SELECT id FROM ventures WHERE name=?",
                        (name,)).fetchone()
    return row["id"] if row else op.create_venture(name)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--csv", help="Netlify submissions CSV fallback")
    ap.add_argument("--env", default=".env")
    ap.add_argument("--actor", default="operator")
    ap.add_argument("--reply-drafts-sender", help="queue acknowledgements for matched live threads")
    args = ap.parse_args(argv)

    envfile.load(args.env)
    op = Operator(args.db)
    raw_book = None
    try:
        ledger = os.path.join(args.ventures_dir, f"{args.venture}.jsonl")
        ws = VentureWorkspace(ledger, venture_id=args.venture) \
            if os.path.exists(ledger) else None
        vid = _vid(op, args.venture)
        raw_book = ContactBook(
            os.path.join(args.private, "contacts.sqlite"))
        book = TenantContactBridge(op, raw_book).scoped_or_legacy(
            vid, args.actor, expected_label=args.venture)
        ctx = {"op": op, "vid": vid,
               "venture": args.venture,
               "contact_book": book,
               "ws": ws, "private_dir": args.private,
               "controls": Controls(op),
               "state_path": os.path.join(
                   args.private, f"imap-state-{args.venture}.json")}

        out = {"venture": args.venture, "drop": None, "imap": None,
               "netlify": None, "csv": None}
        try:
            out["drop"] = poll_dropdir(ctx)
        except Exception as e:
            out["drop"] = {"error": f"{type(e).__name__}: {e}"}

        from ops.providers.mailbox_imap import imap_config_from_env
        try:
            cfg = imap_config_from_env()
        except Exception as e:
            # a malformed AEAN_IMAP_* (e.g. non-numeric port) must not
            # kill the whole run before the other channels report
            cfg = None
            out["imap"] = {"error": f"config: {type(e).__name__}: {e}"}
        if cfg is None:
            if out["imap"] is None:
                out["imap"] = {"skipped": "AEAN_IMAP_* not configured"}
        else:
            try:
                out["imap"] = poll_imap({**ctx, "imap": cfg})
            except PermissionDenied as e:
                out["imap"] = {"skipped": str(e)}
            except Exception as e:
                out["imap"] = {"error": f"{type(e).__name__}: {e}"}

        site_id = os.environ.get("NETLIFY_SITE_ID", "")
        if not site_id or not os.environ.get("NETLIFY_AUTH_TOKEN"):
            out["netlify"] = {"skipped":
                              "NETLIFY_SITE_ID/NETLIFY_AUTH_TOKEN "
                              "not configured"}
        else:
            try:
                out["netlify"] = poll_netlify(
                    {**ctx, "netlify": {
                        "site_id": site_id,
                        "form_name": os.environ.get("NETLIFY_FORM_NAME",
                                                    "waitlist")}})
            except PermissionDenied as e:
                out["netlify"] = {"skipped": str(e)}
            except Exception as e:
                out["netlify"] = {"error": f"{type(e).__name__}: {e}"}

        if args.csv:
            try:
                out["csv"] = import_csv(args.csv, ctx)
            except Exception as e:
                out["csv"] = {"error": f"{type(e).__name__}: {e}"}
        if args.reply_drafts_sender:
            from ops.approvals import Approvals
            from ops.outreach import queue_replies
            outcomes = [row for channel in (out["drop"], out["imap"])
                        if isinstance(channel, list) for row in channel]
            out["reply_drafts"] = queue_replies(
                Approvals(op), vid, book, outcomes, args.reply_drafts_sender,
                args.private, args.actor)
        print(json.dumps(out, indent=1, default=str))
        return 0
    finally:
        if raw_book is not None:
            raw_book.close()
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
