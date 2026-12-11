"""Adversarial tenant checks for organization ownership control."""
from __future__ import annotations

import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


BIND_ACTION = "tenant:venture:bind"
RELEASE_ACTION = "tenant:venture:release"
READ_ACTION = "data:organization:read"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("owned-a")
    venture_b = op.create_venture("owned-b")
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
        access.set_policy(
            org, READ_ACTION, 0, data_class="organization",
            idempotency_key=f"{org}-{READ_ACTION}")
        access.set_policy(
            org, BIND_ACTION, 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-{BIND_ACTION}")
        access.set_policy(
            org, RELEASE_ACTION, 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-{RELEASE_ACTION}")
    return op, access, venture_a, venture_b


def _ownership(op, venture_id: int):
    return op.db.execute(
        "SELECT * FROM tenant_venture_ownership WHERE venture_id=?",
        (venture_id,)).fetchone()


def _latest_denied(op) -> str:
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    return row["data"] if row else ""


def test_same_organization_owner_binds_and_releases_venture():
    op, access, venture_a, _ = _world()
    result = access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    assert result["replayed"] is False
    row = _ownership(op, venture_a)
    assert row["org_id"] == "org-a" and row["status"] == "active"
    assert row["bound_by"] == "alice"

    view = access.organization_view("org-a", "viewer-a")
    assert [v["venture_id"] for v in view["ventures"]] == [venture_a]
    assert view["members"] == []

    released = access.release_venture(
        "org-a", venture_a, idempotency_key="release-a", by="alice")
    assert released["status"] == "released"
    row = _ownership(op, venture_a)
    assert row["status"] == "released"
    assert row["released_at"] is not None
    decision = access.decision(
        venture_a, "alice", "data:organization:read", 0)
    assert decision["allowed"] is False
    assert decision["reason"] == "venture_ownership_released"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_bind_denies_foreign_missing_unknown_and_below_owner(actor):
    op, access, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        access.bind_venture(
            "org-a", venture_a, idempotency_key="bad-bind", by=actor)
    assert _ownership(op, venture_a) is None
    denied = _latest_denied(op)
    assert BIND_ACTION in denied and "org-a" in denied
    assert "venture_id" not in denied.lower()
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "admin-a", "member-a", "viewer-a"])
def test_release_denies_foreign_missing_unknown_and_below_owner(actor):
    op, access, venture_a, _ = _world()
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        access.release_venture(
            "org-a", venture_a, idempotency_key="bad-release",
            by=actor)
    assert _ownership(op, venture_a)["status"] == "active"
    denied = _latest_denied(op)
    assert RELEASE_ACTION in denied and "org-a" in denied
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_organization_view_denies_foreign_missing_and_unknown(principal):
    op, access, venture_a, _ = _world()
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        access.organization_view("org-a", principal)
    denied = _latest_denied(op)
    assert READ_ACTION in denied
    assert "alice" not in denied and "member-a" not in denied
    assert op.verify_event_chain()["ok"] is True


def test_organization_view_is_org_scoped_and_audited_without_payload():
    op, access, venture_a, venture_b = _world()
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    viewer = access.organization_view("org-a", "viewer-a")
    admin = access.organization_view("org-a", "admin-a")
    other = access.organization_view("org-b", "bob")
    assert [v["venture_id"] for v in viewer["ventures"]] == [venture_a]
    assert [v["venture_id"] for v in other["ventures"]] == [venture_b]
    assert viewer["members"] == []
    assert {m["principal_id"] for m in admin["members"]} >= {
        "alice", "owner-two", "admin-a", "member-a", "viewer-a"}
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_read_authorized' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert row and READ_ACTION in row["data"]
    assert "tenant_memberships" not in row["data"]
    assert "venture_id" not in row["data"]
    assert op.verify_event_chain()["ok"] is True


def test_idempotent_replay_is_reauthorized_not_trusted():
    op, access, venture_a, _ = _world()
    first = access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    replay = access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    assert first["replayed"] is False
    assert replay["replayed"] is True

    access.revoke_member(
        "org-a", "alice", idempotency_key="revoke-alice")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        access.bind_venture(
            "org-a", venture_a, idempotency_key="bind-a", by="alice")
    assert _ownership(op, venture_a)["status"] == "active"
    assert op.verify_event_chain()["ok"] is True


def test_owner_expiry_and_revocation_block_ownership_control():
    op, access, venture_a, venture_b = _world()
    access.add_member(
        "org-a", "expiring-owner", "owner", expires_at=time.time() + 60,
        idempotency_key="expiring-owner")
    op.db.execute(
        "UPDATE tenant_memberships SET expires_at=? WHERE org_id='org-a' "
        "AND principal_id='expiring-owner'", (-1,))
    op.db.commit()
    with pytest.raises(PermissionDenied, match="membership_expired"):
        access.bind_venture(
            "org-a", venture_a, idempotency_key="expired-bind",
            by="expiring-owner")
    assert _ownership(op, venture_a) is None

    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-owner-two",
        by="owner-two")
    access.revoke_member(
        "org-a", "owner-two", idempotency_key="revoke-owner-two")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        access.release_venture(
            "org-a", venture_a, idempotency_key="release-owner-two",
            by="owner-two")
    assert _ownership(op, venture_a)["status"] == "active"
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    assert _ownership(op, venture_b)["org_id"] == "org-b"
    assert op.verify_event_chain()["ok"] is True


def test_missing_policy_and_suspended_organization_fail_closed():
    op, access, venture_a, venture_b = _world()
    op.db.execute(
        "DELETE FROM tenant_action_policies WHERE org_id='org-a' AND "
        "action_class=?", (BIND_ACTION,))
    op.db.commit()
    with pytest.raises(PermissionDenied, match="policy_missing"):
        access.bind_venture(
            "org-a", venture_a, idempotency_key="missing-policy",
            by="alice")
    assert _ownership(op, venture_a) is None

    access.set_organization_status(
        "org-b", "suspended", idempotency_key="suspend-b")
    with pytest.raises(PermissionDenied, match="organization_inactive"):
        access.bind_venture(
            "org-b", venture_b, idempotency_key="suspended-bind",
            by="bob")
    with pytest.raises(PermissionDenied, match="organization_inactive"):
        access.organization_view("org-b", "bob")
    assert _ownership(op, venture_b) is None
    assert op.verify_event_chain()["ok"] is True


def test_bound_venture_cannot_be_claimed_by_another_organization():
    op, access, venture_a, _ = _world()
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    with pytest.raises(PermissionDenied, match="already bound"):
        access.bind_venture(
            "org-b", venture_a, idempotency_key="bind-b",
            by="bob")
    row = _ownership(op, venture_a)
    assert row["org_id"] == "org-a" and row["status"] == "active"
    assert op.verify_event_chain()["ok"] is True


def test_unbound_and_unknown_ventures_keep_existing_validation():
    op, access, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="active Kernel venture"):
        access.bind_venture(
            "org-a", 9999, idempotency_key="missing-venture",
            by="alice")
    assert _ownership(op, venture_a) is None
    assert op.verify_event_chain()["ok"] is True
