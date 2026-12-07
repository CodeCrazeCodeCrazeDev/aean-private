"""Adversarial tenant checks for the AgentOS monitor plane."""
from __future__ import annotations

import pytest

from ops.agentos import AgentOS
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("os-a")
    venture_b = op.create_venture("os-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "viewer-a", "viewer", expires_at=None,
        idempotency_key="add-viewer-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, "tenant:venture:bind", 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-bind")
        access.set_policy(
            org, "data:process:read", 0, data_class="process",
            idempotency_key=f"{org}-process-read")
        access.set_policy(
            org, "data:hive:read", 0, data_class="hive",
            idempotency_key=f"{org}-hive-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def test_owner_and_viewer_monitor_tick():
    op, _, vid_a, _ = _world()
    report = AgentOS(op, vid_a, principal_id="alice").monitor_tick()
    assert report["alerts"] == []
    AgentOS(op, vid_a, principal_id="viewer-a").monitor_tick()


def test_foreign_admin_denied():
    op, _, vid_a, _ = _world()
    with pytest.raises(PermissionDenied):
        AgentOS(op, vid_a, principal_id="bob").monitor_tick()


def test_missing_and_unknown_principals_denied():
    op, _, vid_a, _ = _world()
    for principal in (None, "ghost"):
        with pytest.raises(PermissionDenied):
            AgentOS(op, vid_a, principal_id=principal).monitor_tick()


def test_revoked_viewer_denied():
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "viewer-a",
                         idempotency_key="revoke-viewer-a")
    with pytest.raises(PermissionDenied):
        AgentOS(op, vid_a, principal_id="viewer-a").monitor_tick()


def test_cross_org_alert_isolation():
    op, access, vid_a, vid_b = _world()
    op.db.execute(
        "INSERT INTO tasks(venture_id,kind,assignee,status,"
        "created_at,updated_at) VALUES(?,?,?,?,0,0)",
        (vid_b, "research", "bob", "claimed"))
    op.db.commit()
    report = AgentOS(op, vid_a, principal_id="alice").monitor_tick()
    stalled = [a for a in report["alerts"]
               if a["kind"] == "stalled_tasks"]
    assert not stalled or all(
        t["assignee"] != "bob" for t in stalled[0]["tasks"])


def test_global_supervisor_unchanged():
    op, _, vid_a, _ = _world()
    # vid=None is the documented operator-global supervisor path.
    AgentOS(op).monitor_tick()


def test_unowned_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("os-free")
    AgentOS(op, vid).monitor_tick()
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        AgentOS(op, vid).monitor_tick()


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    AgentOS(op, vid_a, principal_id="alice").monitor_tick()
    assert op.verify_event_chain()["ok"] is True
