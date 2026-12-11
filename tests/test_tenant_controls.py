"""Adversarial tenant checks for the label-keyed Controls plane."""
from __future__ import annotations

import pytest

from ops.controls import Controls
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("ctl-a")
    venture_b = op.create_venture("ctl-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    access.add_member(
        "org-a", "viewer-a", "viewer", expires_at=None,
        idempotency_key="add-viewer-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, "tenant:venture:bind", 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-bind")
        access.set_policy(
            org, "controls:monitor", 1, data_class="operational",
            idempotency_key=f"{org}-monitor")
        access.set_policy(
            org, "controls:event", 1, data_class="operational",
            idempotency_key=f"{org}-event")
        access.set_policy(
            org, "data:control:read", 0, data_class="operational",
            idempotency_key=f"{org}-control-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def test_member_monitor_pause_and_read():
    op, _, vid_a, _ = _world()
    c = Controls(op)
    r = c.monitor("ctl-a", "loss_streak", 3, 3, actor="member-a")
    assert r["action"] == "AUTO-PAUSED"
    assert c.is_paused("ctl-a", principal_id="viewer-a")
    c.customer_event("ctl-a", "support_ticket", "x", actor="member-a")


def test_foreign_admin_denied_all_surfaces():
    op, _, vid_a, _ = _world()
    c = Controls(op)
    with pytest.raises(PermissionDenied):
        c.monitor("ctl-a", "loss_streak", 3, 3, actor="bob")
    with pytest.raises(PermissionDenied):
        c.is_paused("ctl-a", principal_id="bob")
    with pytest.raises(PermissionDenied):
        c.customer_event("ctl-a", "support_ticket", "x", actor="bob")
    assert op.db.execute(
        "SELECT COUNT(*) FROM failure_monitors").fetchone()[0] == 0
    assert op.db.execute(
        "SELECT COUNT(*) FROM customer_events").fetchone()[0] == 0


def test_missing_and_unknown_actors_denied():
    op, _, vid_a, _ = _world()
    c = Controls(op)
    for actor in (None, "ghost"):
        with pytest.raises(PermissionDenied):
            c.monitor("ctl-a", "r", 3, 3, actor=actor)
        with pytest.raises(PermissionDenied):
            c.is_paused("ctl-a", principal_id=actor)
        with pytest.raises(PermissionDenied):
            c.customer_event("ctl-a", "k", "d", actor=actor)


def test_revoked_member_denied():
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    c = Controls(op)
    with pytest.raises(PermissionDenied):
        c.monitor("ctl-a", "r", 3, 3, actor="member-a")


def test_non_venture_labels_stay_local():
    op, _, _, _ = _world()
    c = Controls(op)
    # free-form monitor targets that resolve to no venture keep legacy
    r = c.monitor("reply-time", "loss_streak", 3, 3)
    assert r["action"] == "AUTO-PAUSED"
    assert c.is_paused("reply-time")
    c.customer_event("reply-time", "note", "local")


def test_unowned_venture_label_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    op.create_venture("ctl-free")
    c = Controls(op)
    c.monitor("ctl-free", "r", 1, 1)
    assert c.is_paused("ctl-free")
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        c.monitor("ctl-free", "r2", 1, 1)
    with pytest.raises(PermissionDenied):
        c.is_paused("ctl-free")


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    c = Controls(op)
    c.monitor("ctl-a", "r", 1, 1, actor="member-a")
    assert op.verify_event_chain()["ok"] is True
