"""Adversarial tenant checks for autonomy grant and revocation authority."""
from __future__ import annotations

import pytest

from ops.autonomy import AutonomyPolicy
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


GRANT_ACTION = "autonomy:grant"
REVOKE_ACTION = "autonomy:revoke"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("autonomy-a")
    venture_b = op.create_venture("autonomy-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (
            ("owner-two", "owner"), ("admin-a", "admin"),
            ("member-a", "member"),
            ("viewer-a", "viewer")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    for org in ("org-a", "org-b"):
        for action in (GRANT_ACTION, REVOKE_ACTION):
            access.set_policy(
                org, action, 3, data_class="control_policy",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    return op, access, AutonomyPolicy(op), venture_a, venture_b


def test_same_organization_owner_can_grant_bounded_autonomy():
    op, _, policy, venture_a, venture_b = _world()
    result = policy.grant(
        venture_a, "research", "L3", 0, actor="alice")
    assert result["level"] == "L3"
    row = op.db.execute(
        "SELECT venture_id,action_class,granted_by FROM autonomy_grants "
        "WHERE id=?", (result["grant_id"],)).fetchone()
    assert dict(row) == {
        "venture_id": venture_a, "action_class": "research",
        "granted_by": "alice"}
    foreign = policy.grant(
        venture_b, "research", "L3", 0, actor="bob")
    assert foreign["level"] == "L3"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_grant_denies_foreign_missing_unknown_and_below_owner(actor):
    op, _, policy, venture_a, _ = _world()
    policy._ensure_schema()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        policy.grant(venture_a, "research", "L1", actor=actor)
    assert not op.db.execute("SELECT 1 FROM autonomy_grants").fetchone()
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and GRANT_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_grant_immediately():
    op, access, policy, venture_a, _ = _world()
    access.revoke_member("org-a", "alice", idempotency_key="alice-revoke")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        policy.grant(venture_a, "draft", "L1", actor="alice")
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_retains_local_operator_fallback():
    op, _, policy, _, _ = _world()
    unowned = op.create_venture("autonomy-unowned")
    with pytest.raises(PermissionError, match="only the operator"):
        policy.grant(unowned, "draft", "L1", actor="alice")
    result = policy.grant(unowned, "draft", "L1", actor="operator")
    assert result["level"] == "L1"
    assert op.verify_event_chain()["ok"] is True


def test_same_organization_owner_can_revoke_its_grant():
    op, _, policy, venture_a, _ = _world()
    grant = policy.grant(venture_a, "draft", "L3", actor="alice")
    result = policy.revoke(
        grant["grant_id"], reason="owner review", actor="alice")
    assert result["status"] == "revoked"
    row = op.db.execute(
        "SELECT revoked_at,revoke_reason FROM autonomy_grants WHERE id=?",
        (grant["grant_id"],)).fetchone()
    assert row["revoked_at"] is not None
    assert row["revoke_reason"] == "owner review"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_revoke_denies_foreign_missing_unknown_and_below_owner(actor):
    op, _, policy, venture_a, _ = _world()
    grant = policy.grant(venture_a, "draft", "L3", actor="alice")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        policy.revoke(grant["grant_id"], reason="attempt", actor=actor)
    assert op.db.execute(
        "SELECT revoked_at FROM autonomy_grants WHERE id=?",
        (grant["grant_id"],)).fetchone()[0] is None
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and REVOKE_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_revocation_of_membership_blocks_revoke_and_preserves_grant():
    op, access, policy, venture_a, _ = _world()
    grant = policy.grant(venture_a, "draft", "L3", actor="alice")
    access.revoke_member("org-a", "alice", idempotency_key="alice-revoke-2")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        policy.revoke(grant["grant_id"], reason="attempt", actor="alice")
    assert op.db.execute(
        "SELECT revoked_at FROM autonomy_grants WHERE id=?",
        (grant["grant_id"],)).fetchone()[0] is None
    assert op.verify_event_chain()["ok"] is True


def test_grant_rejects_unknown_or_inactive_venture_before_authorization():
    op, _, policy, venture_a, _ = _world()
    with pytest.raises(ValueError, match="unknown venture"):
        policy.grant(9999, "draft", "L1", actor="alice")
    op.db.execute("UPDATE ventures SET status='paused' WHERE id=?",
                  (venture_a,))
    with pytest.raises(PermissionDenied, match="no longer active"):
        policy.grant(venture_a, "draft", "L1", actor="alice")
    assert op.verify_event_chain()["ok"] is True
