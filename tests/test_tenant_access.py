"""Synthetic tests for Kernel-resident tenant-access-v1."""
from __future__ import annotations

import time

import pytest

from ops import Operator
from ops.kernel import PermissionDenied
from ops.tenant_access import TenantAccess


def world():
    now = time.time()
    op = Operator(":memory:")
    venture = op.create_venture("owned")
    foreign = op.create_venture("foreign")
    access = TenantAccess(op, clock=lambda: now)
    access.create_organization(
        "acme", "Acme", "operator", idempotency_key="org-acme")
    access.create_organization(
        "other", "Other", "other-owner", idempotency_key="org-other")
    access.add_member(
        "acme", "alice", "member", expires_at=None,
        idempotency_key="alice")
    access.add_member(
        "acme", "auditor", "viewer", expires_at=None,
        idempotency_key="auditor")
    access.add_member(
        "other", "mallory", "admin", expires_at=None,
        idempotency_key="mallory")
    access.set_policy(
        "acme", "tool:demo", 1, data_class="operational",
        idempotency_key="policy-demo")
    access.set_policy(
        "acme", "finance:journal:post", 2, data_class="financial",
        idempotency_key="policy-finance")
    access.set_policy(
        "acme", "tenant:read", 0, data_class="internal",
        idempotency_key="policy-read")
    access.set_policy(
        "acme", "permission:grant", 3, data_class="control",
        idempotency_key="policy-permission-grant")
    access.set_policy(
        "acme", "data:organization:read", 0,
        data_class="organization",
        idempotency_key="policy-organization-read")
    access.set_policy(
        "acme", "tenant:venture:bind", 3,
        data_class="tenant_ownership",
        idempotency_key="policy-venture-bind")
    access.set_policy(
        "acme", "tenant:venture:release", 3,
        data_class="tenant_ownership",
        idempotency_key="policy-venture-release")
    access.set_policy(
        "acme", "task:spawn", 1, data_class="operational",
        idempotency_key="policy-task-spawn")
    access.set_policy(
        "other", "tenant:venture:bind", 3,
        data_class="tenant_ownership",
        idempotency_key="other-policy-venture-bind")
    access.bind_venture("acme", venture, idempotency_key="bind-owned")
    for action in ("tool:demo", "finance:journal:post", "tenant:read"):
        op.grant(venture, action, 3, "operator")
    return op, access, venture, foreign, now


def test_bound_venture_requires_membership_policy_and_role():
    op, access, venture, _, _ = world()
    op.require(venture, "tool:demo", 1, "alice")
    with pytest.raises(PermissionDenied, match="role_below"):
        op.require(venture, "finance:journal:post", 1, "alice")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        op.require(venture, "tool:demo", 1, "mallory")
    op.grant(venture, "order:publish", 1, "operator")
    with pytest.raises(PermissionDenied, match="action_policy_missing"):
        op.require(venture, "order:publish", 1, "operator")
    decision = access.decision(venture, "alice", "tool:demo", 1)
    assert decision["allowed"] is True and decision["org_id"] == "acme"
    assert decision["enforced"] is True


def test_membership_revocation_expiry_and_org_suspension_are_immediate():
    op, access, venture, _, now = world()
    access.revoke_member("acme", "alice", idempotency_key="revoke-alice")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        op.require(venture, "tool:demo", 1, "alice")
    access.add_member(
        "acme", "short", "member", expires_at=now + 10,
        idempotency_key="short")
    op.db.execute(
        "UPDATE tenant_memberships SET expires_at=? WHERE org_id='acme' "
        "AND principal_id='short'", (time.time() - 1,))
    op.db.commit()
    with pytest.raises(PermissionDenied, match="membership_expired"):
        op.require(venture, "tool:demo", 1, "short")
    access.set_organization_status(
        "acme", "suspended", idempotency_key="suspend-acme")
    with pytest.raises(PermissionDenied, match="organization_inactive"):
        op.require(venture, "tool:demo", 1, "operator")


def test_released_binding_never_falls_back_to_unowned_legacy_access():
    op, access, venture, _, _ = world()
    access.release_venture("acme", venture, idempotency_key="release")
    with pytest.raises(PermissionDenied, match="ownership_released"):
        op.require(venture, "tool:demo", 1, "operator")
    with pytest.raises(PermissionDenied, match="already bound"):
        access.bind_venture(
            "other", venture, idempotency_key="hijack",
            by="other-owner")


def test_strict_mode_denies_unowned_venture_while_legacy_mode_is_explicit():
    op, access, _, foreign, _ = world()
    op.grant(foreign, "tool:demo", 1, "operator")
    decision = access.decision(foreign, "mallory", "tool:demo", 1)
    assert decision["allowed"] is True
    assert decision["reason"] == "legacy_unowned_venture"
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        op.require(foreign, "tool:demo", 1, "mallory")


def test_idempotency_last_owner_and_scoped_organization_view():
    _, access, _, _, _ = world()
    first = access.add_member(
        "acme", "admin1", "admin", expires_at=None,
        idempotency_key="admin-add")
    replay = access.add_member(
        "acme", "admin1", "admin", expires_at=None,
        idempotency_key="admin-add")
    assert first["replayed"] is False and replay["replayed"] is True
    with pytest.raises(ValueError, match="idempotency"):
        access.add_member(
            "acme", "changed", "admin", expires_at=None,
            idempotency_key="admin-add")
    with pytest.raises(ValueError, match="last active owner"):
        access.revoke_member(
            "acme", "operator", idempotency_key="last-owner")
    admin_view = access.organization_view("acme", "admin1")
    assert len(admin_view["members"]) >= 4
    viewer_view = access.organization_view("acme", "auditor")
    assert viewer_view["members"] == []
    with pytest.raises(PermissionDenied):
        access.organization_view("acme", "mallory")


def test_tool_gateway_rechecks_tenant_and_flags_completion_after_revocation():
    op, access, venture, _, _ = world()
    task = op.spawn_task(venture, "demo", {}, budget_cap=0,
                         actor="alice")
    op.register_agent("alice", "worker")
    op.claim_task(task, "alice")

    def effect(_args):
        access.revoke_member(
            "acme", "alice", idempotency_key="revoke-during-call")
        return {"ok": True, "cost": 0}

    receipt = op.execute_tool(
        task, venture, "alice", "demo", {}, effect, est_cost=0,
        idempotency_key="tenant-call")
    assert receipt["ok"] is True
    row = op.db.execute(
        "SELECT status FROM tool_receipts WHERE task_id=?", (task,)).fetchone()
    assert row["status"] == "completed_after_revocation"
    assert op.verify_event_chain()["ok"] is True


def test_verify_and_kernel_events_remain_valid():
    op, access, venture, _, _ = world()
    result = access.verify()
    assert result["valid"] is True
    assert result["organization_count"] == 2
    assert result["owned_venture_count"] == 1
    denial = access.decision(venture, "nobody", "tool:demo", 1)
    assert denial["allowed"] is False
    assert op.verify_event_chain()["ok"] is True
