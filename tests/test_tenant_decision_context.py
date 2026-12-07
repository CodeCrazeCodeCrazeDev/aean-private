"""Adversarial tenant checks for the decision-context assembly reads.

`build_context` resolves the ledger's venture name to a kernel venture
and previously ran `pending`/`scoped_or_legacy`/`followups_due` under the
literal 'operator' — a fail-closed dead path on owned ventures. It now
requires `data:venture:read` for the executing principal; a denial is
fail-visible (warning, kernel fields withheld) rather than an exception,
matching the report-builder contract. `business_gates.assess_business`
reads venture/interview/pain rows and now requires the same read gate
attributed to the engine's principal.
"""
from __future__ import annotations

import pytest

from aean.memory import VentureWorkspace
from ops.business_gates import assess_business
from ops.contacts import ContactBook
from ops.decision_spine import build_context
from ops.entrepreneur import EntrepreneurEngine
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from ops.tenant_contacts import TenantContactBridge

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("contact:bind", 3),
    ("data:venture:read", 0),
    ("data:approval:read", 0),
    ("data:selection:read", 0),
    ("data:contact:read", 0),
)


def _gate_world():
    op = Operator(":memory:")
    vid = op.create_venture("dc-a")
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
    return op, access, vid


def _ctx_world(tmp_path):
    """Kernel on a real file (build_context opens its own Operator), a
    dc-a ledger with a genesis event, and a bound contact book."""
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("dc-a")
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
    book.add("dc-a", "a@example.com", "inbound_optin")
    TenantContactBridge(op, book).bind("dc-a", vid, by="alice")
    book.close()
    op.db.close()
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    VentureWorkspace(str(vdir / "dc-a.jsonl"), "dc-a", "svc")
    return kdb, str(vdir), str(private)


# --- build_context ----------------------------------------------------------

def test_member_and_viewer_build_context(tmp_path):
    kdb, vdir, private = _ctx_world(tmp_path)
    for principal in ("member-a", "viewer-a"):
        ctx = build_context(vdir, "dc-a", kernel_db=kdb,
                            private_dir=private,
                            principal_id=principal)
        assert ctx["founder_ctx"].get("pending") == []
        assert ctx["founder_ctx"]["contacts"]["eligible"] == 1


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_build_context_denied_withholds_kernel_fields(tmp_path, principal):
    kdb, vdir, private = _ctx_world(tmp_path)
    ctx = build_context(vdir, "dc-a", kernel_db=kdb,
                        private_dir=private, principal_id=principal)
    fctx = ctx["founder_ctx"]
    assert "pending" not in fctx and "contacts" not in fctx
    assert any("tenant access denied" in w or "denied" in w
               for w in ctx["warnings"])


def test_build_context_unbound_name_stays_local(tmp_path):
    """A ledger name that resolves to no kernel venture has no tenant
    owner — the local path proceeds regardless of principal."""
    kdb, vdir, private = _ctx_world(tmp_path)
    VentureWorkspace(f"{vdir}/dc-ghost.jsonl", "dc-ghost", "svc")
    ctx = build_context(vdir, "dc-ghost", kernel_db=kdb,
                        private_dir=private, principal_id=None)
    assert ctx["founder_ctx"].get("pending") is None


def test_build_context_unowned_optional_and_strict(tmp_path):
    kdb, vdir, private = _ctx_world(tmp_path)
    op = Operator(kdb)
    vid = op.create_venture("dc-x")
    access = TenantAccess(op)
    VentureWorkspace(f"{vdir}/dc-x.jsonl", "dc-x", "svc")
    ctx = build_context(vdir, "dc-x", kernel_db=kdb,
                        private_dir=private, principal_id=None)
    assert ctx["founder_ctx"].get("pending") == []
    access.set_enforcement_mode("strict")
    op.db.commit()
    op.db.close()
    ctx = build_context(vdir, "dc-x", kernel_db=kdb,
                        private_dir=private, principal_id=None)
    assert "pending" not in ctx["founder_ctx"]


# --- assess_business ---------------------------------------------------------

def test_member_assess_business_returns_gate():
    op, _, _ = _gate_world()
    out = EntrepreneurEngine(
        op, principal_id="member-a").assess_business("dc-a")
    assert isinstance(out, dict)


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_assess_business_denied_principals(principal):
    op, _, _ = _gate_world()
    with pytest.raises(PermissionDenied):
        assess_business(
            EntrepreneurEngine(op, principal_id=principal), "dc-a")


def test_assess_business_unknown_name_stays_local():
    op, _, _ = _gate_world()
    out = assess_business(
        EntrepreneurEngine(op, principal_id="member-a"), "no-such")
    assert isinstance(out, dict)


def test_event_chain_valid_after_denials():
    op, _, _ = _gate_world()
    with pytest.raises(PermissionDenied):
        EntrepreneurEngine(op).assess_business("dc-a")
    EntrepreneurEngine(
        op, principal_id="member-a").assess_business("dc-a")
    assert op.verify_event_chain()["ok"] is True
