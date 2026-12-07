"""Adversarial tenant checks for residual publics on guarded planes.

`Controls.require` writes intervention/audit rows and can verify an
authorization receipt scoped to a venture — gated at `controls:intervene`
when `venture_id` binds; `venture_id=None` keeps the documented global
audit path. `TrustedToolRegistry.execute` now denies foreign principals
BEFORE consulting the trusted binding table — registration state is not
probe-able by non-members — then delegates to the already-gated
`Operator.execute_tool`. `TenantContactBridge.verify` is a cross-venture
integrity audit scoped to the caller's readable ventures once the tenant
layer exists.
"""
from __future__ import annotations

import pytest

from ops.contacts import ContactBook
from ops.controls import Controls
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from ops.tenant_contacts import TenantContactBridge
from ops.tool_registry import TrustedToolRegistry

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("permission:grant", 3),
    ("task:spawn", 1),
    ("controls:intervene", 1),
    ("tool:probe", 1),
    ("contact:bind", 3),
    ("data:contact:read", 0),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("rp-a")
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
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    return op, access, vid_a


# --- Controls.require -----------------------------------------------------

def test_member_require_allowed():
    op, _, vid = _world()
    out = Controls(op).require("external_message", "interview:1",
                               approved=True, venture_id=vid,
                               principal_id="member-a")
    assert out == {"allowed": True, "tier": "hard"}


@pytest.mark.parametrize("principal", ["viewer-a", "member-b", "ghost", None])
def test_require_denied_principals(principal):
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        Controls(op).require("external_message", "interview:1",
                             approved=True, venture_id=vid,
                             principal_id=principal)


def test_require_global_path_ungated():
    """venture_id=None is the documented operator-global audit path —
    the same posture as the Hive/AgentOS supervisor paths."""
    op, _, _ = _world()
    out = Controls(op).require("external_message", "interview:1",
                               approved=True)
    assert out == {"allowed": True, "tier": "hard"}


# --- TrustedToolRegistry.execute -------------------------------------------

def _task(op, vid, actor="member-a"):
    return op.spawn_task(vid, "probe-run", actor=actor)


def test_member_execute_allowed():
    op, _, vid = _world()
    op.grant(vid, "tool:probe", 1, "alice")
    tid = _task(op, vid)
    reg = TrustedToolRegistry(op)
    reg.register("probe", lambda a: {"ok": True})
    out = reg.execute(tid, vid, "member-a", "probe", {})
    assert out["ok"] is True
    receipt = op.db.execute(
        "SELECT status FROM tool_receipts WHERE venture_id=?",
        (vid,)).fetchone()
    assert receipt["status"] == "completed"


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_execute_denied_before_binding(principal):
    """Foreign principals are denied before the trusted binding table is
    consulted — tool registration state is not probe-able."""
    op, _, vid = _world()
    op.grant(vid, "tool:probe", 1, "alice")
    tid = _task(op, vid)
    reg = TrustedToolRegistry(op)
    reg.register("probe", lambda a: {"ok": True})
    with pytest.raises(PermissionDenied):
        reg.execute(tid, vid, principal, "probe", {})
    # an unregistered name is denied as tenant access, not revealed
    with pytest.raises(PermissionDenied):
        reg.execute(tid, vid, principal, "not-registered", {})


def test_viewer_execute_denied():
    op, _, vid = _world()
    op.grant(vid, "tool:probe", 1, "alice")
    tid = _task(op, vid)
    reg = TrustedToolRegistry(op)
    reg.register("probe", lambda a: {"ok": True})
    with pytest.raises(PermissionDenied):
        reg.execute(tid, vid, "viewer-a", "probe", {})


# --- TenantContactBridge.verify ---------------------------------------------

def _book(tmp_path):
    return ContactBook(str(tmp_path / "contacts.sqlite"))


def _bridge_world(tmp_path):
    op = Operator(":memory:")
    vid_a = op.create_venture("contact-a")
    vid_b = op.create_venture("contact-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="contact",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", vid_b, idempotency_key="bind-b",
                        by="bob")
    book = _book(tmp_path)
    book.add("label-a", "a@example.com", "inbound_optin")
    book.add("label-b", "b@example.com", "inbound_optin")
    book.add("unbound", "u@example.com", "inbound_optin")
    bridge = TenantContactBridge(op, book)
    bridge.bind("label-a", vid_a, by="alice")
    bridge.bind("label-b", vid_b, by="bob")
    return op, access, book, bridge, vid_a, vid_b


def test_verify_scoped_to_callers_ventures(tmp_path):
    _, _, _, bridge, vid_a, vid_b = _bridge_world(tmp_path)
    out = bridge.verify(principal_id="alice")
    assert out["scoped"] is True and out["valid"] is False
    # alice sees her org's binding only — the unattributable label is
    # count-only and the foreign-org binding is invisible
    assert out["binding_count"] == 1
    assert out["unbound_unattributable"] == 1
    assert out["unbound_contact_ventures"] == []
    out_b = bridge.verify(principal_id="bob")
    assert out_b["binding_count"] == 1


@pytest.mark.parametrize("principal", [None, "", "ghost"])
def test_verify_denied_principals(tmp_path, principal):
    _, _, _, bridge, *_ = _bridge_world(tmp_path)
    with pytest.raises(PermissionDenied):
        bridge.verify(principal_id=principal)


def test_verify_released_binding_attributed_to_owner_only(tmp_path):
    """A released binding's label is unbound but still attributable to
    the binding's (visible) venture — the owning org sees its name,
    other orgs do not. Foreign-actively-bound labels stay invisible."""
    _, _, _, bridge, _, vid_b = _bridge_world(tmp_path)
    bridge.release(vid_b, by="bob")
    out_b = bridge.verify(principal_id="bob")
    assert out_b["unbound_contact_ventures"] == ["label-b"]
    assert out_b["unbound_unattributable"] == 1  # 'unbound' count-only
    out_a = bridge.verify(principal_id="alice")
    assert out_a["unbound_contact_ventures"] == []
    assert out_a["unbound_unattributable"] == 1


def test_verify_legacy_global_path(tmp_path):
    """No tenant layer: the global audit is the only view — unchanged."""
    op = Operator(":memory:")
    book = _book(tmp_path)
    book.add("legacy", "l@example.com", "inbound_optin")
    out = TenantContactBridge(op, book).verify()
    assert out["scoped"] is False and out["valid"] is True
    assert out["unbound_contact_ventures"] == ["legacy"]


# --- shared optional/strict -----------------------------------------------

def test_unowned_optional_and_strict(tmp_path):
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    for action, level in ACTIONS:
        access.set_policy(
            "org-a", action, level, data_class="operational",
            idempotency_key=f"org-a-{action}")
    vid = op.create_venture("rp-x")
    out = Controls(op).require("external_message", "t",
                               approved=True, venture_id=vid)
    assert out == {"allowed": True, "tier": "hard"}
    op.grant(vid, "tool:probe", 1, "operator")
    tid = op.spawn_task(vid, "probe-run")
    reg = TrustedToolRegistry(op)
    reg.register("probe", lambda a: {"ok": True})
    assert reg.execute(tid, vid, "operator", "probe", {})["ok"] is True
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        Controls(op).require("external_message", "t",
                             approved=True, venture_id=vid)
    with pytest.raises(PermissionDenied):
        reg.execute(tid, vid, "operator", "probe", {})


def test_event_chain_valid_after_denials():
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        Controls(op).require("external_message", "t",
                             approved=True, venture_id=vid,
                             principal_id="member-b")
    Controls(op).require("external_message", "t", approved=True,
                         venture_id=vid, principal_id="member-a")
    op.grant(vid, "tool:probe", 1, "alice")
    tid = _task(op, vid)
    reg = TrustedToolRegistry(op)
    reg.register("probe", lambda a: {"ok": True})
    with pytest.raises(PermissionDenied):
        reg.execute(tid, vid, "ghost", "probe", {})
    reg.execute(tid, vid, "member-a", "probe", {})
    assert op.verify_event_chain()["ok"] is True
