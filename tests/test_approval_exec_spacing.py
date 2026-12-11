"""approval_exec send-spacing gate (send-guard-v1): a live email_send
inside MIN_SECONDS_BETWEEN is deferred -- the item stays approved and
no receipt is recorded -- while dry-run exec is not gated at all."""
from __future__ import annotations

import json
import time

from ops import Operator
from ops.approvals import Approvals
from ops.contacts import ContactBook
from ops.providers import send_guard
from scripts import approval_exec
from scripts.approval_exec import main as approval_exec_main

SMTP_ENV = ("AEAN_SMTP_HOST", "AEAN_SMTP_PORT", "AEAN_SMTP_USER",
            "AEAN_SMTP_PASS", "AEAN_FROM")


def _approved_send(kernel, payload=None):
    op = Operator(kernel)
    vid = op.create_venture("v")
    appr = Approvals(op)
    item_id = appr.request(
        vid, "email_send",
        payload or {"to_alias": "contact-001", "subject": "s",
                    "body": "b"},
        requested_by="operator")
    appr.decide(item_id, True, decided_by="operator")
    op.db.close()
    return item_id


def test_exec_spacing_defers_live_send(tmp_path, monkeypatch, capsys):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    private.mkdir()
    item_id = _approved_send(kernel)

    # a live send finished 10s ago -> most of the 60s window remains
    send_guard.note_send(str(private), now=time.time() - 10)
    monkeypatch.setattr(approval_exec, "smtp_config_from_env",
                        lambda: {"host": "h", "port": 587})

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--private", str(private),
        "--env", str(tmp_path / "no.env")]) == 0
    r = json.loads(capsys.readouterr().out)["executed"][0]
    assert r["skipped"] == "send_spacing"
    assert 0 < r["wait_seconds"] <= send_guard.MIN_SECONDS_BETWEEN

    op = Operator(kernel)
    # deferred, not consumed: item stays approved, no send receipt
    assert Approvals(op)._get(item_id)["status"] == "approved"
    assert op.db.execute(
        "SELECT count(*) FROM tool_receipts").fetchone()[0] == 0


def test_exec_spacing_does_not_gate_dry_run(tmp_path, monkeypatch,
                                          capsys):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    private.mkdir()
    book = ContactBook(str(private / "contacts.sqlite"))
    book.add("v", "friend@x.com", "inbound_optin")
    payload = send_guard.compose(
        book, "contact-001", "warm-research-v1", "peterson",
        private_dir=str(private))
    book.close()
    item_id = _approved_send(kernel, payload)

    # spacing state present but smtp absent -> rehearsal proceeds
    send_guard.note_send(str(private), now=time.time())
    for key in SMTP_ENV:
        monkeypatch.delenv(key, raising=False)

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--private", str(private),
        "--env", str(tmp_path / "no.env")]) == 0
    r = json.loads(capsys.readouterr().out)["executed"][0]
    assert "skipped" not in r

    op = Operator(kernel)
    assert Approvals(op)._get(item_id)["status"] == "executed"
    # the rehearsal never reached the live path -> no second cap tick
    assert send_guard.sends_today(str(private)) == 1


def test_exec_daily_cap_defers_live_send(tmp_path, monkeypatch, capsys):
    """The queue-time cap is not enough: once the day's live-send count
    is spent, execution must leave the approved item untouched instead
    of relying on the operator to count batch size manually."""
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    private.mkdir()
    item_id = _approved_send(kernel)

    for _ in range(send_guard.MAX_DAILY_SENDS):
        send_guard.note_send(str(private), now=time.time() - 120)
    calls = []
    monkeypatch.setattr(approval_exec, "smtp_config_from_env",
                        lambda: {"host": "h", "port": 587})
    monkeypatch.setattr(
        approval_exec, "send_email",
        lambda payload, ctx: calls.append(payload) or {
            "status": "completed", "sent": True})

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--private", str(private),
        "--env", str(tmp_path / "no.env")]) == 0
    r = json.loads(capsys.readouterr().out)["executed"][0]
    assert r["skipped"] == "daily_send_cap"
    assert r["sent_today"] == send_guard.MAX_DAILY_SENDS
    assert calls == []

    op = Operator(kernel)
    assert Approvals(op)._get(item_id)["status"] == "approved"
    assert op.db.execute(
        "SELECT count(*) FROM tool_receipts").fetchone()[0] == 0
