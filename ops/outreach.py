"""Public outreach candidates and receipt-linked reply drafts."""

import json
from email.utils import parseaddr
import re
from pathlib import Path

from . import inbound
from .contacts import EMAIL_RE
from .decision_trace import attach_trace_id
from .providers.send_guard import compose
from .public_web import WebError
from .web_research import extract_page, search_public

INVITE = re.compile(r"\b(?:available|open|happy)\s+(?:for|to (?:do|give))\b.{0,45}\binterviews?\b"
                    r"|\b(?:for|request|schedule)\s+(?:an?\s+)?interviews?\b", re.I)
ADDRESS = re.compile(r"[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.I)
MESSAGE_ID = re.compile(r"<[!#$%&'*+/=?^_`{|}~.a-zA-Z0-9-]+@[a-zA-Z0-9.-]+>")


def discover(client, book, urls, query=None, limit=10):
    """Propose candidates from an invitation near a visible email address."""
    urls = list(urls)
    candidates, deferred, seen = [], [], set()
    if query:
        try:
            urls.extend(row["url"] for row in search_public(client, "bing-rss", query, limit))
        except WebError as exc:
            deferred.append({"source": "bing-rss", "reason": str(exc)})
    for url in list(dict.fromkeys(urls))[:client.policy.max_sources]:
        try:
            response = client.get(url)
            if response.status != 200:
                raise WebError(f"HTTP {response.status}")
            page = extract_page(response)
        except WebError as exc:
            deferred.append({"source": url, "reason": str(exc)})
            continue
        content = page["text"]
        for match in ADDRESS.finditer(content):
            email = match[0].lower()
            if email in seen or not email[0].isalnum() or not EMAIL_RE.fullmatch(email):
                continue
            nearby = content[max(0, match.start() - 160):match.end() + 160]
            invitation = INVITE.search(nearby)
            if not invitation:
                continue
            seen.add(email)
            eligibility = book.eligibility(email)
            if eligibility["ok"] or book.is_suppressed(email):
                continue
            candidates.append({"email": email, "name": "", "proposed_basis": "public_invite",
                               "note": "Page excerpt: " + nearby, "proof_ref": response.url})
            if len(candidates) == limit:
                return candidates, deferred
    return candidates, deferred


def queue_replies(appr, vid, book, outcomes, sender, private_dir, actor):
    """Queue an acknowledgement only for a human reply to a live send."""
    sent = {}
    replied = set()
    for row in appr.op.db.execute(
        "SELECT p.payload_json, r.result_json FROM pending_items p "
        "LEFT JOIN tool_receipts r ON r.id = p.receipt_id "
        "WHERE p.venture_id=? AND p.kind='email_send'", (vid,),
    ):
        payload = json.loads(row["payload_json"])
        if payload.get("template_id") == "inbound-ack-v1":
            replied.add((payload.get("to_alias"), payload.get("in_reply_to")))
        if row["result_json"]:
            result = json.loads(row["result_json"])
            if result.get("sent") is True and result.get("dry_run") is False:
                sent[(payload.get("to_alias"), result.get("message_id"))] = payload

    queued, skipped = [], []
    for item in outcomes:
        if item.get("kind") != "human" or item.get("action") != "evidence":
            continue
        alias = item["alias"]
        try:
            msg = inbound.parse(Path(item["raw"]).read_bytes())
            address = parseaddr(str(msg.get("From", "")))[1]
            eligible = book.eligibility(address)
            if not eligible.get("ok") or eligible.get("alias") != alias:
                raise ValueError("sender no longer matches an eligible contact")
            message_id = str(msg.get("Message-ID", "")).strip()
            parent = str(msg.get("In-Reply-To", "")).strip()
            if not MESSAGE_ID.fullmatch(message_id) or not MESSAGE_ID.fullmatch(parent):
                raise ValueError("missing or invalid thread identifiers")
            if (alias, message_id) in replied:
                continue
            original = sent.get((alias, parent))
            if original is None:
                raise ValueError("thread is not linked to a live send for this contact")
            payload = compose(book, alias, "inbound-ack-v1", sender,
                              private_dir=private_dir, in_reply_to=message_id)
            if original.get("trace_id"):
                payload = attach_trace_id(payload, original["trace_id"])
            item_id = appr.request(vid, "email_send", payload, actor, note="inbound reply draft")
            replied.add((alias, message_id))
            queued.append({"id": item_id, "to_alias": alias})
        except (OSError, ValueError, PermissionError) as exc:
            skipped.append({"to_alias": alias, "reason": str(exc) if not isinstance(exc, OSError)
                            else "private message could not be read"})
    return {"queued": queued, "skipped": skipped}
