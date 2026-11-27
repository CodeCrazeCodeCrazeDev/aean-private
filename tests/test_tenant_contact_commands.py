"""Command-path checks for tenant-owned contacts and approved email."""
from __future__ import annotations

import csv
from types import SimpleNamespace

import pytest

from ops import Operator
from ops.approvals import Approvals
from ops.contacts import ContactBook
from ops.kernel import PermissionDenied
from ops.tenant_access import TenantAccess
from ops.tenant_contacts import TenantContactBridge
from aean.memory import VentureWorkspace
from scripts.approval_exec import main as approval_exec_main
from scripts.founder_tick import main as founder_tick_main
from scripts.import_contacts import main as import_contacts_main
from scripts.queue_approval import main as queue_approval_main
from scripts.weekly_report import build as weekly_report_build


POLICIES = (
    ("data:contact:read", 0),
    ("contact:add", 1),
    ("contact:suppress", 1),
    ("contact:resolve", 2),
    ("contact:bind", 3),
    ("data:approval:read", 0),
    ("approval:request", 0),
    ("approval:decide", 2),
    ("approval:execute", 2),
    ("tool:email_send", 1),
)


def _files(tmp_path, *, bind=True):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    private.mkdir()
    contacts = str(private / "contacts.sqlite")
    op = Operator(kernel)
    venture = op.create_venture("contact-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    for action, level in POLICIES:
        access.set_policy(
            "org-a", action, level, data_class="contact",
            idempotency_key=action)
    access.bind_venture("org-a", venture, idempotency_key="bind-a")
    book = ContactBook(contacts)
    book.add("contact-a", "owner@example.com", "inbound_optin")
    if bind:
        TenantContactBridge(op, book).bind(
            "contact-a", venture, by="operator")
    book.close()
    op.db.close()
    return kernel, private, contacts, venture


def test_queue_approve_and_execute_uses_bound_contact(
        tmp_path, monkeypatch):
    kernel, private, _, _ = _files(tmp_path)
    for key in ("AEAN_SMTP_HOST", "AEAN_SMTP_USER", "AEAN_SMTP_PASS",
                "AEAN_FROM"):
        monkeypatch.delenv(key, raising=False)
    no_env = str(tmp_path / "no-such.env")
    assert queue_approval_main([
        "--venture", "contact-a", "--kind", "email_send",
        "--db", kernel, "--private", str(private),
        "--sender", "Peterson", "--all",
        "--env", no_env]) == 0

    op = Operator(kernel)
    approvals = Approvals(op)
    pending = approvals.pending(principal_id="operator")
    assert len(pending) == 1
    item_id = pending[0]["id"]
    approvals.decide(item_id, True, decided_by="operator")
    op.db.close()

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--venture", "contact-a", "--private", str(private),
        "--env", no_env]) == 0
    messages = list((private / "outbox").glob("*.eml"))
    assert len(messages) == 1
    text = messages[0].read_text(encoding="utf-8")
    assert "To: owner@example.com" in text
    assert "20-minute conversation" in text

    op = Operator(kernel)
    row = Approvals(op)._get(item_id)
    assert row["status"] == "executed"
    assert op.verify_event_chain()["ok"] is True


def test_import_command_uses_bound_venture_and_actor(tmp_path):
    kernel, _, contacts, venture = _files(tmp_path)
    source = tmp_path / "contacts.csv"
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["email", "basis"])
        writer.writeheader()
        writer.writerow({"email": "new@example.com",
                         "basis": "inbound_optin"})
    assert import_contacts_main([
        "--csv", str(source), "--venture", "contact-a",
        "--venture-id", str(venture), "--db", contacts,
        "--kernel-db", kernel, "--actor", "operator"]) == 0
    book = ContactBook(contacts)
    assert len(book.list("contact-a")) == 2


def test_tenant_commands_fail_closed_without_contact_binding(tmp_path):
    kernel, private, _, _ = _files(tmp_path, bind=False)
    with pytest.raises(PermissionDenied, match="active contact"):
        queue_approval_main([
            "--venture", "contact-a", "--kind", "email_send",
            "--db", kernel, "--private", str(private),
            "--sender", "Peterson", "--all"])


def test_founder_and_weekly_views_use_scoped_contact_counts(
        tmp_path, capsys):
    kernel, private, _, _ = _files(tmp_path)
    ventures = tmp_path / "ventures"
    ventures.mkdir()
    VentureWorkspace(
        str(ventures / "contact-a.jsonl"), "contact-a",
        business_type="service")
    marketplace = tmp_path / "marketplace"
    assert founder_tick_main([
        "--venture", "contact-a", "--ventures-dir", str(ventures),
        "--db", kernel, "--private", str(private),
        "--marketplace", str(marketplace)]) == 0
    output = capsys.readouterr().out
    assert "owner@example.com" not in output

    report = weekly_report_build(SimpleNamespace(
        venture="contact-a", ventures_dir=str(ventures), db=kernel,
        private=str(private), marketplace=str(marketplace)))
    assert report["contacts"] == {
        "total": 1, "eligible": 1, "suppressed": 0}
