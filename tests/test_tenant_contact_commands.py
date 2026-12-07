"""Command-path checks for tenant-owned contacts and approved email."""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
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
from scripts.queue_approval import (_trace_id_status,
                                    main as queue_approval_main)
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
    access.set_policy(
        "org-a", "tenant:venture:bind", 3,
        data_class="tenant_ownership",
        idempotency_key="tenant:venture:bind")
    access.set_policy(
        "org-a", "permission:grant", 3, data_class="control",
        idempotency_key="permission:grant")
    access.set_policy(
        "org-a", "permission:revoke", 3, data_class="control",
        idempotency_key="permission:revoke")
    access.set_policy(
        "org-a", "data:selection:read", 0, data_class="selection",
        idempotency_key="data:selection:read")
    access.set_policy(
        "org-a", "data:economic:read", 0, data_class="economic",
        idempotency_key="data:economic:read")
    access.set_policy(
        "org-a", "task:spawn", 1, data_class="operational",
        idempotency_key="task:spawn")
    access.set_policy(
        "org-a", "data:process:read", 0, data_class="operational",
        idempotency_key="data:process:read")
    access.set_policy(
        "org-a", "data:venture:read", 0, data_class="operational",
        idempotency_key="data:venture:read")
    access.bind_venture(
        "org-a", venture, idempotency_key="bind-a", by="operator")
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


def test_contacts_db_override_supports_isolated_selftest_book(
        tmp_path, monkeypatch):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    private.mkdir()
    op = Operator(kernel)
    op.create_venture("aean-beta")
    op.db.close()
    isolated = str(tmp_path / "selftest-contacts.sqlite")
    book = ContactBook(isolated)
    book.add("aean-beta", "self@example.com", "warm_operator",
             alias="selftest-001", operator_assertion=True)
    book.close()
    for key in ("AEAN_SMTP_HOST", "AEAN_SMTP_USER", "AEAN_SMTP_PASS",
                "AEAN_FROM"):
        monkeypatch.delenv(key, raising=False)
    no_env = str(tmp_path / "no-such.env")

    assert queue_approval_main([
        "--venture", "aean-beta", "--kind", "email_send",
        "--db", kernel, "--private", str(private),
        "--contacts-db", isolated,
        "--template", "mailbox-self-test-v1",
        "--sender", "Peterson", "--to", "selftest-001",
        "--env", no_env]) == 0
    op = Operator(kernel)
    pending = Approvals(op).pending(principal_id="operator")
    assert len(pending) == 1
    item_id = pending[0]["id"]
    Approvals(op).decide(item_id, True, decided_by="operator")
    op.db.close()

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--private", str(private), "--contacts-db", isolated,
        "--env", no_env]) == 0
    messages = list((private / "outbox").glob("*.eml"))
    assert len(messages) == 1
    text = messages[0].read_text(encoding="utf-8")
    assert "To: self@example.com" in text
    assert "Auto-Submitted: auto-generated" in text
    assert not (private / "contacts.sqlite").exists()


def test_trace_linked_v2_command_path_syncs_dry_run(
        tmp_path, monkeypatch):
    kernel, private, _, _ = _files(tmp_path)
    for key in ("AEAN_SMTP_HOST", "AEAN_SMTP_USER", "AEAN_SMTP_PASS",
                "AEAN_FROM"):
        monkeypatch.delenv(key, raising=False)
    no_env = str(tmp_path / "no-such.env")
    ventures = tmp_path / "ventures"
    ventures.mkdir()
    ledger = ventures / "contact-a.jsonl"
    ws = VentureWorkspace(str(ledger), "contact-a",
                          business_type="service")
    today = date.today().isoformat()
    ev = ws.add_evidence(
        "operator selected segment", "operator-decision",
        today, today, basis="reported_by_source")
    proposal = ws.draft_experiment(
        hypothesis="warm SMBs will discuss the workflow",
        metric="positive_reply", predicted_value=0.2, cost_cap=0.0,
        stop_rule="stop after one rehearsal send",
        alternatives=["do_not_send"], evidence_ids=[ev["id"]],
        what_would_change="reply evidence",
        failure_modes=["irrelevant personalization"],
        permissions_needed=["operator_approval"])

    assert queue_approval_main([
        "--venture", "contact-a", "--kind", "email_send",
        "--db", kernel, "--private", str(private),
        "--sender", "Peterson", "--all",
        "--template", "warm-research-v2",
        "--trace-id", proposal["id"],
        "--ventures-dir", str(ventures), "--env", no_env]) == 0

    op = Operator(kernel)
    approvals = Approvals(op)
    pending = approvals.pending(principal_id="operator")
    assert len(pending) == 1
    payload = json.loads(pending[0]["payload_json"])
    assert payload["trace_id"] == proposal["id"]
    item_id = pending[0]["id"]
    approvals.decide(item_id, True, decided_by="operator")
    op.db.close()

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--venture", "contact-a", "--ventures-dir", str(ventures),
        "--private", str(private), "--env", no_env,
        "--principal", "operator"]) == 0
    assert len(list((private / "outbox").glob("*.eml"))) == 1

    synced = VentureWorkspace(str(ledger), "contact-a",
                              business_type="service").events
    send_evidence = [
        e for e in synced if e.get("kind") == "evidence"
        and (e.get("fields") or {}).get("send_completed")]
    assert len(send_evidence) == 1
    assert send_evidence[0]["fields"]["send_completed"]["value"] == \
        "dry_run"
    assert send_evidence[0]["source_id"].startswith("kernel-receipt:")


def test_trace_id_must_name_a_venture_proposal(tmp_path):
    kernel, private, _, _ = _files(tmp_path)
    missing_ledger = tmp_path / "ventures"
    with pytest.raises(SystemExit, match="proposal event"):
        queue_approval_main([
            "--venture", "contact-a", "--kind", "email_send",
            "--db", kernel, "--private", str(private),
            "--sender", "Peterson", "--all",
            "--trace-id", "deadbeefdeadbeef",
            "--ventures-dir", str(missing_ledger)])

    op = Operator(kernel)
    assert Approvals(op).pending(principal_id="operator") == []
    op.db.close()


def _trace_ledger(root, venture="contact-a"):
    root.mkdir(parents=True, exist_ok=True)
    ws = VentureWorkspace(str(root / f"{venture}.jsonl"), venture,
                          business_type="service")
    today = date.today().isoformat()
    ev = ws.add_evidence("premise", "src", today, today,
                         basis="observed")
    prop = ws.draft_experiment(
        "h", "reply_rate", 0.2, 0.0, "stop", ["alt"], [ev["id"]],
        what_would_change="x", failure_modes=["y"],
        permissions_needed=["operator_approval"])
    return ws, prop


def test_trace_id_requires_chain_valid_ledger(tmp_path):
    root = tmp_path / "ventures"
    ws, prop = _trace_ledger(root)
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    ok, why = _trace_id_status(str(root), "contact-a", prop["id"])
    assert not ok
    assert "chain_ok=False" in why


def test_trace_id_requires_lifecycle_valid_ledger(tmp_path):
    root = tmp_path / "ventures"
    ws, prop = _trace_ledger(root)
    ws._append("review", proposal_id="ghost", reviewer="operator",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    ok, why = _trace_id_status(str(root), "contact-a", prop["id"])
    assert not ok
    assert "semantic_ok=False" in why
    assert "missing proposal" in why


def test_trace_id_requires_signed_venture_identity(tmp_path):
    root = tmp_path / "ventures"
    root.mkdir()
    ws = VentureWorkspace(str(root / "contact-a.jsonl"), "other",
                          business_type="service")
    today = date.today().isoformat()
    ev = ws.add_evidence("premise", "src", today, today,
                         basis="observed")
    prop = ws.draft_experiment(
        "h", "reply_rate", 0.2, 0.0, "stop", ["alt"], [ev["id"]],
        what_would_change="x", failure_modes=["y"],
        permissions_needed=["operator_approval"])
    ok, why = _trace_id_status(str(root), "contact-a", prop["id"])
    assert not ok
    assert "does not match" in why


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
    kernel, private, contacts, _ = _files(tmp_path, bind=False)
    with pytest.raises(PermissionDenied, match="active contact"):
        queue_approval_main([
            "--venture", "contact-a", "--kind", "email_send",
            "--db", kernel, "--private", str(private),
            "--sender", "Peterson", "--all"])
    Path(kernel).unlink()
    Path(contacts).unlink()


def test_non_contact_approval_kind_does_not_require_contact_binding(
        tmp_path):
    kernel, private, _, _ = _files(tmp_path, bind=False)
    assert queue_approval_main([
        "--venture", "contact-a", "--kind", "mail_poll",
        "--db", kernel, "--private", str(private)]) == 0
    op = Operator(kernel)
    pending = Approvals(op).pending(principal_id="operator")
    assert len(pending) == 1
    assert pending[0]["kind"] == "mail_poll"
    op.db.close()


def test_non_contact_exec_does_not_require_contact_store(
        tmp_path, monkeypatch, capsys):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    op = Operator(kernel)
    venture = op.create_venture("contact-a")
    approvals = Approvals(op)
    item_id = approvals.request(
        venture, "page_rollback",
        {"site_id": "site-1", "deploy_id": "deploy-1"},
        requested_by="operator")
    approvals.decide(item_id, True, decided_by="operator")
    op.db.close()
    monkeypatch.delenv("NETLIFY_AUTH_TOKEN", raising=False)

    assert approval_exec_main([
        "--db", kernel, "--item", str(item_id),
        "--private", str(private),
        "--env", str(tmp_path / "no-such.env")]) == 0
    assert not (private / "contacts.sqlite").exists()
    result = json.loads(capsys.readouterr().out)["executed"][0]
    assert result["status"] == "executed"
    assert result["result"]["dry_run"] is True


def test_empty_email_batch_returns_nonzero(tmp_path, capsys):
    kernel, private, contacts, _ = _files(tmp_path)
    book = ContactBook(contacts)
    book.suppress("owner@example.com", "opt_out")
    book.close()

    assert queue_approval_main([
        "--venture", "contact-a", "--kind", "email_send",
        "--db", kernel, "--private", str(private),
        "--sender", "Peterson", "--all"]) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["queued"] == []


def test_exec_argument_error_closes_contact_and_kernel_handles(tmp_path):
    kernel, private, contacts, _ = _files(tmp_path)
    with pytest.raises(SystemExit, match="--item ID"):
        approval_exec_main([
            "--db", kernel, "--private", str(private)])
    Path(kernel).unlink()
    Path(contacts).unlink()


def test_import_error_closes_contact_and_kernel_handles(tmp_path):
    kernel, private, contacts, venture = _files(tmp_path, bind=False)
    source = tmp_path / "contacts.csv"
    source.write_text("email,basis\nnew@example.com,inbound_optin\n",
                      encoding="utf-8")
    with pytest.raises(PermissionDenied, match="active contact"):
        import_contacts_main([
            "--csv", str(source), "--venture", "contact-a",
            "--venture-id", str(venture), "--db", contacts,
            "--kernel-db", kernel, "--actor", "operator"])
    Path(kernel).unlink()
    Path(contacts).unlink()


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
        private=str(private), marketplace=str(marketplace),
        principal="operator"))
    assert report["contacts"] == {
        "total": 1, "eligible": 1, "suppressed": 0}


def test_founder_tick_error_closes_contact_and_kernel_handles(tmp_path):
    kernel, private, contacts, _ = _files(tmp_path, bind=False)
    ventures = tmp_path / "ventures"
    ventures.mkdir()
    VentureWorkspace(
        str(ventures / "contact-a.jsonl"), "contact-a",
        business_type="service")
    with pytest.raises(PermissionDenied, match="active contact"):
        founder_tick_main([
            "--venture", "contact-a", "--ventures-dir", str(ventures),
            "--db", kernel, "--private", str(private)])
    Path(kernel).unlink()
    Path(contacts).unlink()


def test_weekly_report_error_closes_contact_and_kernel_handles(tmp_path):
    kernel, private, contacts, _ = _files(tmp_path, bind=False)
    ventures = tmp_path / "ventures"
    ventures.mkdir()
    VentureWorkspace(
        str(ventures / "contact-a.jsonl"), "contact-a",
        business_type="service")
    args = SimpleNamespace(
        venture="contact-a", ventures_dir=str(ventures), db=kernel,
        private=str(private), marketplace=str(tmp_path / "marketplace"),
        principal="operator")
    with pytest.raises(PermissionDenied, match="active contact"):
        weekly_report_build(args)
    Path(kernel).unlink()
    Path(contacts).unlink()


def test_all_approved_scopes_to_named_venture(
        tmp_path, monkeypatch, capsys):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    op = Operator(kernel)
    vid = op.create_venture("v")
    other = op.create_venture("other")
    approvals = Approvals(op)
    item_v = approvals.request(
        vid, "page_rollback",
        {"site_id": "s", "deploy_id": "v-deploy"},
        requested_by="operator")
    item_other = approvals.request(
        other, "page_rollback",
        {"site_id": "s", "deploy_id": "other-deploy"},
        requested_by="operator")
    approvals.decide(item_v, True, decided_by="operator")
    approvals.decide(item_other, True, decided_by="operator")
    op.db.close()
    monkeypatch.delenv("NETLIFY_AUTH_TOKEN", raising=False)

    assert approval_exec_main([
        "--db", kernel, "--all-approved", "--venture", "v",
        "--private", str(private),
        "--env", str(tmp_path / "no-such.env")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [r["id"] for r in out["executed"]] == [item_v]

    op = Operator(kernel)
    approvals = Approvals(op)
    assert approvals._get(item_v)["status"] == "executed"
    assert approvals._get(item_other)["status"] == "approved"
    op.db.close()


def test_item_from_other_venture_fails_closed(tmp_path):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    op = Operator(kernel)
    op.create_venture("v")
    other = op.create_venture("other")
    approvals = Approvals(op)
    item = approvals.request(
        other, "page_rollback",
        {"site_id": "s", "deploy_id": "other-deploy"},
        requested_by="operator")
    approvals.decide(item, True, decided_by="operator")
    op.db.close()

    with pytest.raises(SystemExit, match="does not belong"):
        approval_exec_main([
            "--db", kernel, "--item", str(item), "--venture", "v",
            "--private", str(private),
            "--env", str(tmp_path / "no-such.env")])

    op = Operator(kernel)
    approvals = Approvals(op)
    assert approvals._get(item)["status"] == "approved"
    assert op.db.execute(
        "SELECT count(*) FROM tool_receipts").fetchone()[0] == 0
    op.db.close()


def test_unknown_queue_venture_fails_closed(tmp_path):
    kernel = str(tmp_path / "kernel.sqlite")
    private = tmp_path / "private"
    with pytest.raises(SystemExit, match="unknown venture"):
        queue_approval_main([
            "--venture", "typo", "--kind", "mail_poll",
            "--db", kernel, "--private", str(private)])

    op = Operator(kernel)
    assert op.db.execute(
        "SELECT count(*) FROM ventures").fetchone()[0] == 0
    assert Approvals(op).pending(principal_id="operator") == []
    op.db.close()


def test_trace_id_status_rejects_invalid_venture_id(tmp_path):
    from scripts.queue_approval import _trace_id_status
    ok, why = _trace_id_status(str(tmp_path), "../escape", "abc123")
    assert ok is False
    assert "invalid venture id" in why
