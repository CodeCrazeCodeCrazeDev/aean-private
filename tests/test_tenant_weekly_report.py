"""Adversarial tenant checks for the weekly-report kernel reads.

`build` resolved a bound venture then ran `pending`, `history`,
`scoped_or_legacy`, `followups_due` and `operator_time.totals` under the
literal 'operator' — a fail-closed dead path on owned ventures — plus a
raw `tool_receipts` spend SUM with no gate at all. The report now
requires `data:venture:read` + `data:process:read` for the executing
principal and threads it through every inner call.
"""
from __future__ import annotations

from argparse import Namespace

import pytest

from aean.memory import VentureWorkspace
from ops.contacts import ContactBook
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from ops.tenant_contacts import TenantContactBridge
from scripts.weekly_report import build

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("contact:bind", 3),
    ("data:venture:read", 0),
    ("data:process:read", 0),
    ("data:approval:read", 0),
    ("data:selection:read", 0),
    ("data:economic:read", 0),
    ("data:contact:read", 0),
)


def _world(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("wr-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for pid, role in (("member-a", "member"), ("viewer-a", "viewer")):
        access.add_member(
            "org-a", pid, role, expires_at=None,
            idempotency_key=f"add-{pid}")
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    private = tmp_path / "private"
    private.mkdir()
    book = ContactBook(str(private / "contacts.sqlite"))
    book.add("wr-a", "a@example.com", "inbound_optin")
    TenantContactBridge(op, book).bind("wr-a", vid, by="alice")
    book.close()
    op.db.close()
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    VentureWorkspace(str(vdir / "wr-a.jsonl"), "wr-a", "svc")
    return kdb, str(vdir), str(private)


def _args(vdir, private, kdb, principal):
    return Namespace(ventures_dir=vdir, venture="wr-a", db=kdb,
                     private=private,
                     marketplace=str(private) + "-marketplace",
                     principal=principal)


def _empty_private(tmp_path):
    """A private dir with no contacts.sqlite — the contacts block is
    skipped entirely, isolating the kernel-read gate."""
    p = tmp_path / "private-empty"
    p.mkdir()
    return str(p)


def test_member_and_viewer_report(tmp_path):
    kdb, vdir, private = _world(tmp_path)
    for principal in ("member-a", "viewer-a"):
        out = build(_args(vdir, private, kdb, principal))
        assert out["contacts"]["eligible"] == 1
        assert out["pending"] == []


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_report_denied_principals(tmp_path, principal):
    kdb, vdir, private = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        build(_args(vdir, private, kdb, principal))


def test_report_unbound_name_stays_local(tmp_path):
    """A ledger name with no kernel row has no tenant owner — the local
    report path proceeds regardless of principal."""
    kdb, vdir, private = _world(tmp_path)
    VentureWorkspace(f"{vdir}/wr-ghost.jsonl", "wr-ghost", "svc")
    args = _args(vdir, _empty_private(tmp_path), kdb, None)
    args.venture = "wr-ghost"
    out = build(args)
    assert out["pending"] == []


def test_report_unowned_optional_and_strict(tmp_path):
    kdb, vdir, private = _world(tmp_path)
    op = Operator(kdb)
    op.create_venture("wr-x")
    access = TenantAccess(op)
    VentureWorkspace(f"{vdir}/wr-x.jsonl", "wr-x", "svc")
    args = _args(vdir, _empty_private(tmp_path), kdb, None)
    args.venture = "wr-x"
    assert build(args)["pending"] == []
    access.set_enforcement_mode("strict")
    op.db.commit()
    op.db.close()
    with pytest.raises(PermissionDenied):
        build(args)


def test_event_chain_valid_after_denial(tmp_path):
    kdb, vdir, private = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        build(_args(vdir, private, kdb, "member-b"))
    out = build(_args(vdir, private, kdb, "member-a"))
    assert out["contacts"]["eligible"] == 1
    op = Operator(kdb)
    assert op.verify_event_chain()["ok"] is True
    op.db.close()
