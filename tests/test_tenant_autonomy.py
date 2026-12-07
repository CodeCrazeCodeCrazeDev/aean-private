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
        access.set_policy(
            org, "data:autonomy:read", 0, data_class="control_plane",
            idempotency_key=f"{org}-data:autonomy:read")
        access.set_policy(
            org, "data:economic:read", 0, data_class="economic",
            idempotency_key=f"{org}-data:economic:read")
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


def test_promotion_review_and_self_funding_require_organization_read():
    op, _, policy, venture_a, venture_b = _world()
    review = policy.promotion_review(venture_a, principal_id="member-a")
    assert review["venture_id"] == venture_a
    assert review["self_promotion"] is False
    status = policy.self_funding_status(venture_a, principal_id="viewer-a")
    assert status["mutates"] is False
    assert status["revenue_minor"] == 0


@pytest.mark.parametrize(
    "principal", [None, "bob", "unknown", "mallory"])
def test_telemetry_reads_deny_foreign_missing_and_unknown(principal):
    op, _, policy, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        policy.promotion_review(venture_a, principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        policy.self_funding_status(venture_a, principal_id=principal)
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and "data:economic:read" in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_telemetry_reads_stop_at_organization_boundary():
    op, _, policy, venture_a, venture_b = _world()
    policy.grant(venture_a, "draft", "L2", actor="alice")
    policy.grant(venture_b, "draft", "L3", actor="bob")
    review_a = policy.promotion_review(venture_a, principal_id="alice")
    review_b = policy.promotion_review(venture_b, principal_id="bob")
    assert review_a["venture_id"] != review_b["venture_id"]
    with pytest.raises(PermissionDenied):
        policy.promotion_review(venture_b, principal_id="alice")
    with pytest.raises(PermissionDenied):
        policy.self_funding_status(venture_a, principal_id="bob")


def test_revoked_member_loses_telemetry_reads():
    op, access, policy, venture_a, _ = _world()
    policy.self_funding_status(venture_a, principal_id="member-a")
    access.revoke_member(
        "org-a", "member-a", idempotency_key="member-a-revoke-read")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        policy.promotion_review(venture_a, principal_id="member-a")
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_keeps_legacy_telemetry_behavior():
    op = Operator(":memory:")
    TenantAccess(op).set_enforcement_mode("legacy_optional")
    policy = AutonomyPolicy(op)
    unowned = op.create_venture("legacy-telemetry")
    assert policy.promotion_review(unowned)["self_promotion"] is False
    assert policy.self_funding_status(unowned)["mutates"] is False
    TenantAccess(op).set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        policy.promotion_review(unowned, principal_id="owner")
    with pytest.raises(PermissionDenied):
        policy.self_funding_status(unowned, principal_id="owner")
