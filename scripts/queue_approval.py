"""queue_approval -- create pending approval items for the operator to
decide (queue-approval-v1). Nothing here executes or sends; each item
lands in /approvals with a payload hash binding the exact payload.

    # one email_send item per contact (each needs its own approval)
    PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta \
        --kind email_send --template warm-research-v2 \
        --sender "peterson" --all

    # after build_landing has rendered site/<venture>/
    PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta \
        --kind page_deploy --site-id <netlify-site-id>

    # read-only grant requests (approving them issues a TTL'd grant)
    PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta \
        --kind mail_poll
    PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta \
        --kind forms_pull

email_send items: send_guard.compose runs first -- suppressed
contacts, unknown templates, or lint hits abort the request before it
reaches the queue. The daily cap is enforced at execution time, so
future-day approvals can be prepared even after today's sends are spent.
Identical pending payloads dedupe inside Approvals.request, so re-running
is safe. When supplied, --trace-id must name a proposal event in
--ventures-dir/<venture>.jsonl; a mistyped id fails closed instead of
creating an orphan approval.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import envfile, ledger_read  # noqa: E402
from ops.approvals import Approvals, KINDS  # noqa: E402
from ops.decision_trace import attach_trace_id  # noqa: E402
from ops.contacts import ContactBook  # noqa: E402
from ops.kernel import Operator  # noqa: E402
from ops.providers.send_guard import compose, TEMPLATES  # noqa: E402
from ops.tenant_contacts import TenantContactBridge  # noqa: E402


def _vid(op: Operator, name: str) -> int:
    row = op.db.execute("SELECT id FROM ventures WHERE name=?",
                        (name,)).fetchone()
    if row is None:
        sys.exit(f"unknown venture {name} in kernel")
    return row["id"]


def _trace_id_status(ventures_dir: str, venture: str,
                     trace_id: str) -> tuple[bool, str]:
    """Fail closed unless a trusted ledger proves the proposal id."""
    try:
        path = ledger_read.workspace_for(ventures_dir, venture)
    except ValueError as exc:
        return False, str(exc)
    try:
        view = ledger_read.load(path)
    except (OSError, UnicodeError) as exc:
        return False, f"ledger unreadable: {exc}"
    if not view.ok:
        return False, ("ledger untrusted: "
                       f"chain_ok={view.chain['ok']} "
                       f"semantic_ok={view.semantic_verified} "
                       f"error={view.verification_error}")
    if view.venture_id != venture:
        return False, (f"ledger venture_id {view.venture_id!r} does not "
                       f"match {venture!r}")
    if any(event.get("kind") == "proposal"
           and event.get("id") == trace_id for event in view.events):
        return True, ""
    return False, "proposal event id not found"


def _queue_sends(args, appr, vid, book) -> dict:
    if not args.sender or not args.sender.strip():
        sys.exit("--sender is required: no anonymous outreach")
    if args.all:
        targets = [r["alias"] for r in book.list(args.venture)
                   if not r["suppressed"]]
    elif args.to:
        targets = args.to
    else:
        sys.exit("email_send needs --all or one or more --to ALIAS")
    if args.limit:
        targets = targets[: args.limit]
    batch = args.batch_id or time.strftime("b-%Y%m%d", time.gmtime())
    queued, skipped = [], []
    for alias in targets:
        try:
            payload = compose(book, alias, args.template,
                              args.sender, private_dir=args.private,
                              batch_id=batch)
            if args.trace_id:
                payload = attach_trace_id(payload, args.trace_id)
            item_id = appr.request(vid, "email_send", payload,
                                   args.requested_by,
                                   note=f"batch {batch}")
            queued.append({"id": item_id, "to_alias": payload["to_alias"]})
        except (ValueError, PermissionError) as e:
            skipped.append({"to": alias, "reason": str(e)})
    return {"kind": "email_send", "batch_id": batch, "queued": queued,
            "skipped": skipped}


def _queue_deploy(args, appr, vid) -> dict:
    site_dir = args.site_dir or "site"   # build_landing's --out default
    site_id = args.site_id or os.environ.get("NETLIFY_SITE_ID", "")
    if not site_id:
        sys.exit("--site-id or NETLIFY_SITE_ID required — the payload "
                 "binds it")
    from ops.providers.netlify_api import prepare_deploy_payload
    payload = prepare_deploy_payload(site_dir, site_id,
                                     prev_deploy_id=args.prev_deploy)
    if args.trace_id:
        payload = attach_trace_id(payload, args.trace_id)
    item_id = appr.request(vid, "page_deploy", payload,
                           args.requested_by,
                           note=f"site {site_id}")
    return {"kind": "page_deploy", "queued":
            [{"id": item_id, "manifest_sha": payload["manifest_sha"],
              "zip_sha": payload["zip_sha"]}]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--kind", required=True, choices=sorted(KINDS))
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--private", default="data/private")
    ap.add_argument("--contacts-db", default=None,
                    help="override contact sqlite path (default: "
                         "<private>/contacts.sqlite); useful for isolated "
                         "operator self-test address books")
    ap.add_argument("--env", default=".env")
    ap.add_argument("--requested-by", default="operator")
    ap.add_argument("--trace-id", default=None,
                    help="venture-ledger proposal event id this approval "
                         "belongs to (decision-trace-v1); embedded in the "
                         "payload so the hash binding covers the link")
    ap.add_argument("--ventures-dir", default="data/ventures",
                    help="ledger directory used to verify --trace-id")
    # email_send
    ap.add_argument("--template", default="warm-research-v2",
                    choices=sorted(TEMPLATES))
    ap.add_argument("--sender")
    ap.add_argument("--to", action="append", default=[])
    ap.add_argument("--all", action="store_true",
                    help="queue one item per non-suppressed contact")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--batch-id")
    # page_deploy
    ap.add_argument("--site-dir")
    ap.add_argument("--site-id")
    ap.add_argument("--prev-deploy")
    # grant kinds
    ap.add_argument("--grant-ttl", type=int, default=3600)
    # marketplace kinds (quote_issue / quote_accept)
    ap.add_argument("--payload", default=None,
                    help="JSON payload for quote_issue/quote_accept")
    args = ap.parse_args(argv)
    if args.trace_id:
        ok, why = _trace_id_status(
            args.ventures_dir, args.venture, args.trace_id)
        if not ok:
            sys.exit("--trace-id must name a proposal event in "
                     f"{args.ventures_dir}/{args.venture}.jsonl ({why})")

    envfile.load(args.env)
    op = Operator(args.db)
    raw_book = None
    try:
        appr = Approvals(op)
        vid = _vid(op, args.venture)

        if args.kind == "email_send":
            raw_book = ContactBook(
                args.contacts_db or os.path.join(
                    args.private, "contacts.sqlite"))
            book = TenantContactBridge(op, raw_book).scoped_or_legacy(
                vid, args.requested_by, expected_label=args.venture)
            out = _queue_sends(args, appr, vid, book)
        elif args.kind == "page_deploy":
            out = _queue_deploy(args, appr, vid)
        elif args.kind in ("quote_issue", "quote_accept"):
            if not args.payload:
                ap.error("--payload JSON required for marketplace kinds")
            payload = json.loads(args.payload)
            if args.trace_id:
                payload = attach_trace_id(payload, args.trace_id)
            item_id = appr.request(vid, args.kind, payload,
                                   args.requested_by)
            out = {"kind": args.kind, "queued": [{"id": item_id}]}
        else:  # mail_poll, forms_pull — approving issues the grant
            grant_payload = {"ttl_seconds": args.grant_ttl}
            if args.trace_id:
                grant_payload = attach_trace_id(grant_payload, args.trace_id)
            item_id = appr.request(vid, args.kind,
                                   grant_payload,
                                   args.requested_by)
            out = {"kind": args.kind, "queued": [{"id": item_id}]}
        print(json.dumps(out, indent=1, default=str))
        if args.kind == "email_send" and not out["queued"]:
            return 2
        return 0
    finally:
        if raw_book is not None:
            raw_book.close()
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
