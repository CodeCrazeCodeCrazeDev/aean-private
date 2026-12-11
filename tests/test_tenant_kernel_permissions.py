"""Adversarial tenant checks for kernel permission grants and revocations."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


GRANT_ACTION = "permission:grant"
REVOKE_ACTION = "permission:revoke"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("permission-a")
    venture_b = op.create_venture("permission-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (
            ("owner-two", "owner"), ("admin-a", "admin"),
            ("member-a", "member"), ("viewer-a", "viewer")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    for org in ("org-a", "org-b"):
        for action in (GRANT_ACTION, REVOKE_ACTION):
            access.set_policy(
                org, action, 3, data_class="kernel_permission",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    return op, access, venture_a, venture_b


def test_same_organization_owner_can_grant_and_revoke_kernel_permission():
    op, _, venture_a, _ = _world()
    op.grant(venture_a, "tool:x", 1, "alice")
    row = op.db.execute(
        "SELECT level,granted_by FROM permissions WHERE venture_id=? "
        "AND action_class='tool:x'", (venture_a,)).fetchone()
    assert dict(row) == {"level": 1, "granted_by": "alice"}
    assert op.check(venture_a, "tool:x", 1)
    op.revoke(venture_a, "tool:x", by="alice")
    assert not op.check(venture_a, "tool:x", 1)
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_grant_denies_foreign_missing_unknown_and_below_owner(actor):
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        op.grant(venture_a, "tool:x", 1, actor)
    assert not op.db.execute(
        "SELECT 1 FROM permissions WHERE venture_id=? AND "
        "action_class='tool:x'", (venture_a,)).fetchone()
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and GRANT_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_revoke_denies_foreign_missing_unknown_and_below_owner(actor):
    op, _, venture_a, _ = _world()
    op.grant(venture_a, "tool:x", 1, "alice")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        op.revoke(venture_a, "tool:x", by=actor)
    assert op.check(venture_a, "tool:x", 1)
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and REVOKE_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_permission_changes_immediately():
    op, access, venture_a, _ = _world()
    op.grant(venture_a, "tool:x", 1, "alice")
    access.revoke_member("org-a", "alice", idempotency_key="alice-revoke")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        op.revoke(venture_a, "tool:x", by="alice")
    assert op.check(venture_a, "tool:x", 1)
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_retains_local_operator_fallback():
    op, _, _, _ = _world()
    unowned = op.create_venture("permission-unowned")
    with pytest.raises(PermissionDenied, match="only the operator"):
        op.grant(unowned, "tool:x", 1, "alice")
    op.grant(unowned, "tool:x", 1, "operator")
    assert op.check(unowned, "tool:x", 1)
    op.revoke(unowned, "tool:x", by="operator")
    assert not op.check(unowned, "tool:x", 1)
    assert op.verify_event_chain()["ok"] is True


def test_grants_are_isolated_between_organizations():
    op, _, venture_a, venture_b = _world()
    op.grant(venture_a, "tool:x", 1, "alice")
    op.grant(venture_b, "tool:x", 1, "bob")
    assert op.check(venture_a, "tool:x", 1)
    assert op.check(venture_b, "tool:x", 1)
    op.revoke(venture_a, "tool:x", by="alice")
    assert not op.check(venture_a, "tool:x", 1)
    assert op.check(venture_b, "tool:x", 1)
    assert op.verify_event_chain()["ok"] is True
