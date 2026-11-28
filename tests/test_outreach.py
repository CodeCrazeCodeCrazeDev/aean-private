import json
from types import SimpleNamespace

from ops.approvals import Approvals
from ops.contacts import ContactBook
from ops.kernel import Operator
from ops.outreach import discover, queue_replies
from ops.public_web import Response


def test_discovery_filters_known_suppressed_and_non_invited_addresses(tmp_path):
    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    book.add("demo", "known@example.test", "inbound_optin")
    book.suppress("stop@example.test", "opt_out")

    class Client:
        policy = SimpleNamespace(max_sources=5)

        def get(self, url):
            if url.endswith("generic"):
                body = b"<p>Product support: help@example.test.</p>"
            else:
                body = b"<p>Available for interviews. Email new@example.test, known@example.test or stop@example.test.</p>"
            return Response(url, 200, {"content-type": "text/html"}, body)

    rows, deferred = discover(Client(), book, ["https://example.test/generic",
                                              "https://example.test/press"])
    book.close()
    assert not deferred
    assert [row["email"] for row in rows] == ["new@example.test"]
    assert rows[0]["proof_ref"] == "https://example.test/press"
    assert "basis" not in rows[0]


def test_reply_queue_matches_live_receipt_and_is_repeat_safe(tmp_path):
    op = Operator(str(tmp_path / "kernel.sqlite"))
    vid = op.create_venture("demo")
    approvals = Approvals(op)
    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    book.add("demo", "person@example.test", "inbound_optin", name="Alex")
    alias = book.eligibility("person@example.test")["alias"]
    original = approvals.request(vid, "email_send", {"to_alias": alias}, "operator")
    approvals.decide(original, True, "operator")

    # Use the real approval executor with a local fake provider result.
    def provider(payload, ctx):
        return {"status": "completed", "sent": True, "dry_run": False,
                "message_id": "<original@example.test>", "cost": 0.0}

    approvals.execute(original, {"email_send": provider})

    def outcome(parent, msg_id):
        raw = tmp_path / f"{msg_id}.eml"
        raw.write_text(f"From: person@example.test\nMessage-ID: <{msg_id}@example.test>\n"
                       f"In-Reply-To: <{parent}@example.test>\n\nThanks for the invitation.")
        return {"kind": "human", "action": "evidence", "alias": alias, "raw": str(raw)}

    good = outcome("original", "reply")
    unrelated = outcome("other", "unrelated")
    result = queue_replies(approvals, vid, book, [good, unrelated],
                           "Operator", str(tmp_path), "operator")
    assert len(result["queued"]) == len(result["skipped"]) == 1
    reply_id = result["queued"][0]["id"]
    row = approvals._get(reply_id)
    payload = json.loads(row["payload_json"])
    assert row["status"] == "pending"
    assert payload["in_reply_to"] == "<reply@example.test>"
    assert "Thanks for the invitation." not in payload["body"]
    assert not queue_replies(approvals, vid, book, [good], "Operator",
                             str(tmp_path), "operator")["queued"]
    book.close()
    op.db.close()
