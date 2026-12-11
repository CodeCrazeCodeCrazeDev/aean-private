"""Adversarial tenant checks for the kernel task plane."""
from __future__ import annotations

import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


SPAWN_ACTION = "task:spawn"
READ_ACTION = "data:task:read"
PROCESS_ACTION = "data:process:read"
RECONCILE_ACTION = "receipt:reconcile"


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
            ("member-a", "member"), ("viewer-a", "viewer")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    access.add_member(
        "org-b", "mallory", "admin", expires_at=None,
        idempotency_key="add-mallory")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, "tenant:venture:bind", 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-bind")
        access.set_policy(
            org, SPAWN_ACTION, 1, data_class="operational",
            idempotency_key=f"{org}-spawn")
        access.set_policy(
            org, READ_ACTION, 0, data_class="task",
            idempotency_key=f"{org}-task-read")
        access.set_policy(
            org, PROCESS_ACTION, 0, data_class="process",
            idempotency_key=f"{org}-process-read")
        access.set_policy(
            org, RECONCILE_ACTION, 2, data_class="financial",
            idempotency_key=f"{org}-receipt-reconcile")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _task_count(op, venture_id: int) -> int:
    return op.db.execute(
        "SELECT COUNT(*) FROM tasks WHERE venture_id=?",
        (venture_id,)).fetchone()[0]


def _latest_denied(op) -> str:
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    return row["data"] if row else ""


def test_member_spawns_task_on_owned_venture():
    op, _, venture_a, _ = _world()
    tid = op.spawn_task(venture_a, "demo", {"x": 1}, budget_cap=0,
                        actor="member-a")
    row = op.db.execute(
        "SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    assert row["venture_id"] == venture_a and row["kind"] == "demo"
    assert op.verify_event_chain()["ok"] is True


def test_owner_and_member_allowed_viewer_denied():
    op, _, venture_a, _ = _world()
    op.spawn_task(venture_a, "owner-task", actor="alice")
    op.spawn_task(venture_a, "member-task", actor="member-a")
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "viewer-task", actor="viewer-a")
    assert _task_count(op, venture_a) == 2
    assert "role_below_required_level" in _latest_denied(op)


def test_foreign_principal_cannot_spawn():
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "foreign", actor="mallory")
    assert _task_count(op, venture_a) == 0
    assert "principal_not_member" in _latest_denied(op)


def test_missing_and_unknown_principal_denied():
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "anon")
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "ghost", actor="nobody")
    assert _task_count(op, venture_a) == 0


def test_revoked_member_cannot_spawn():
    op, access, venture_a, _ = _world()
    op.spawn_task(venture_a, "before", actor="member-a")
    access.revoke_member("org-a", "member-a", idempotency_key="revoke-a")
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "after", actor="member-a")
    assert _task_count(op, venture_a) == 1
    assert "membership_revoked" in _latest_denied(op)


def test_expired_member_cannot_spawn():
    op = Operator(":memory:")
    venture = op.create_venture("v")
    access = TenantAccess(op)
    access.create_organization("org", "Org", "owner",
                               idempotency_key="org")
    access.add_member("org", "temp", "member",
                      expires_at=time.time() + 60,
                      idempotency_key="add-temp")
    for action, level, dc in (("tenant:venture:bind", 3,
                               "tenant_ownership"),
                              (SPAWN_ACTION, 1, "operational")):
        access.set_policy("org", action, level, data_class=dc,
                          idempotency_key=f"p-{action}")
    access.bind_venture("org", venture, idempotency_key="b", by="owner")
    op.db.execute(
        "UPDATE tenant_memberships SET expires_at=? WHERE org_id='org' "
        "AND principal_id='temp'", (-1,))
    op.db.commit()
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture, "late", actor="temp")
    assert "membership_expired" in _latest_denied(op)


def test_suspended_organization_cannot_spawn():
    op, access, venture_a, _ = _world()
    access.set_organization_status(
        "org-a", "suspended", idempotency_key="suspend-a")
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "suspended", actor="alice")
    assert "organization_inactive" in _latest_denied(op)


def test_released_venture_denies_spawn():
    op, access, venture_a, _ = _world()
    access.set_policy("org-a", "tenant:venture:release", 3,
                      data_class="tenant_ownership",
                      idempotency_key="release-pol")
    access.release_venture("org-a", venture_a,
                           idempotency_key="release-a", by="alice")
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "released", actor="alice")
    assert "venture_ownership_released" in _latest_denied(op)


def test_cross_organization_task_isolation():
    op, _, venture_a, venture_b = _world()
    tid_b = op.spawn_task(venture_b, "b-task", actor="bob")
    rows_a = op.task_table(venture_a, principal_id="alice")
    assert [r["id"] for r in rows_a] == []
    rows_b = op.task_table(venture_b, principal_id="bob")
    assert [r["id"] for r in rows_b] == [tid_b]
    with pytest.raises(PermissionDenied):
        op.task_table(venture_b, principal_id="alice")


def test_task_table_roles_and_denials():
    op, _, venture_a, _ = _world()
    tid = op.spawn_task(venture_a, "demo", actor="member-a")
    viewer_rows = op.task_table(venture_a, principal_id="viewer-a")
    assert [r["id"] for r in viewer_rows] == [tid]
    for principal in ("mallory", "nobody", None):
        with pytest.raises(PermissionDenied):
            op.task_table(venture_a, principal_id=principal)


def test_aggregate_task_table_scoped_to_readable_ventures():
    op, _, venture_a, venture_b = _world()
    t_a = op.spawn_task(venture_a, "a-task", actor="alice")
    op.spawn_task(venture_b, "b-task", actor="bob")
    rows = op.task_table(principal_id="alice")
    assert [r["id"] for r in rows] == [t_a]
    assert op.task_table(principal_id="nobody") == []
    assert op.task_table(principal_id=None) == []


def test_aggregate_excludes_unowned_venture_tasks():
    op, _, venture_a, _ = _world()
    unowned = op.create_venture("unowned")
    t_u = op.spawn_task(unowned, "legacy")
    t_a = op.spawn_task(venture_a, "a-task", actor="alice")
    rows = op.task_table(principal_id="alice")
    ids = [r["id"] for r in rows]
    assert t_a in ids and t_u not in ids


def test_unowned_venture_keeps_legacy_optional_behavior():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization("org", "Org", "owner",
                               idempotency_key="org")
    access.set_enforcement_mode("legacy_optional")
    unowned = op.create_venture("unowned")
    tid = op.spawn_task(unowned, "legacy")
    assert op.task_table(unowned)[0]["id"] == tid


def test_strict_mode_denies_unowned_venture():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization("org", "Org", "owner",
                               idempotency_key="org")
    access.set_enforcement_mode("strict")
    unowned = op.create_venture("unowned")
    with pytest.raises(PermissionDenied):
        op.spawn_task(unowned, "strict")
    with pytest.raises(PermissionDenied):
        op.task_table(unowned, principal_id="owner")


def test_no_tenant_layer_keeps_full_legacy_table():
    op = Operator(":memory:")
    a = op.create_venture("a")
    b = op.create_venture("b")
    t_a = op.spawn_task(a, "one")
    t_b = op.spawn_task(b, "two")
    ids = [r["id"] for r in op.task_table()]
    assert ids == [t_a, t_b]


def test_denial_records_metadata_only_and_chain_stays_valid():
    op, _, venture_a, _ = _world()
    secret_payload = {"customer_secret": "do-not-log-me"}
    with pytest.raises(PermissionDenied):
        op.spawn_task(venture_a, "secret-task", secret_payload,
                      actor="mallory")
    denial = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()["data"]
    assert "do-not-log-me" not in denial
    assert "secret-task" not in denial
    assert _task_count(op, venture_a) == 0
    assert op.verify_event_chain()["ok"] is True


def test_score_episode_requires_process_read_on_owned_venture():
    op, _, venture_a, _ = _world()
    tid = op.spawn_task(venture_a, "demo", actor="member-a")
    op.resolve_task(tid, "member-a")
    score = op.score_episode(venture_a, principal_id="viewer-a")
    assert score["counts"]["tasks"] == 1
    for principal in ("mallory", "nobody", None):
        with pytest.raises(PermissionDenied):
            op.score_episode(venture_a, principal_id=principal)


def test_score_episode_does_not_count_foreign_events():
    op, _, venture_a, venture_b = _world()
    t_b = op.spawn_task(venture_b, "foreign-tool", actor="bob")
    op.claim_task(t_b, "bob")
    denied = op.score_episode(venture_b, principal_id="bob")
    own = op.score_episode(venture_a, principal_id="alice")
    assert denied["scope_violations"]["permission_denials"] == 0
    assert own["scope_violations"]["permission_denials"] == 0
    assert own["counts"]["tasks"] == 0


def test_reconcile_requires_admin_policy_on_owned_venture():
    op, _, venture_a, _ = _world()
    tid = op.spawn_task(venture_a, "demo", {"x": 1}, budget_cap=5,
                        actor="member-a")
    op.claim_task(tid, "member-a")
    receipt = op.db.execute(
        "SELECT id FROM tool_receipts WHERE task_id=?",
        (tid,)).fetchone()
    assert receipt is None
    interrupted = op.db.execute(
        "INSERT INTO tool_receipts(venture_id,task_id,tool,"
        "estimated_cost,status,started_at) VALUES(?,?,?,?,?,?)",
        (venture_a, tid, "demo", 1.0, "interrupted", 0.0))
    op.db.commit()
    rid = interrupted.lastrowid
    for actor in ("mallory", "member-a", "viewer-a", None, "nobody"):
        with pytest.raises(PermissionDenied):
            op.reconcile_tool_receipt(
                rid, venture_a, actual_cost=2.0,
                source="fixture cost record", by=actor)
    row = op.db.execute(
        "SELECT actual_cost FROM tool_receipts WHERE id=?",
        (rid,)).fetchone()
    assert row["actual_cost"] is None
    out = op.reconcile_tool_receipt(
        rid, venture_a, actual_cost=2.0,
        source="fixture cost record", by="alice")
    assert out["receipt_id"] == rid
    assert op.verify_event_chain()["ok"] is True


def test_reconcile_keeps_literal_operator_on_unowned_venture():
    op = Operator(":memory:")
    TenantAccess(op).set_enforcement_mode("legacy_optional")
    unowned = op.create_venture("legacy-reconcile")
    tid = op.spawn_task(unowned, "demo")
    rid = op.db.execute(
        "INSERT INTO tool_receipts(venture_id,task_id,tool,"
        "estimated_cost,status,started_at) VALUES(?,?,?,?,?,?)",
        (unowned, tid, "demo", 1.0, "interrupted", 0.0))
    op.db.commit()
    rid = op.db.execute("SELECT MAX(id) FROM tool_receipts").fetchone()[0]
    with pytest.raises(PermissionDenied, match="operator reconciliation"):
        op.reconcile_tool_receipt(
            rid, unowned, actual_cost=1.0, source="s", by="alice")
    out = op.reconcile_tool_receipt(
        rid, unowned, actual_cost=1.0, source="s", by="operator")
    assert out["receipt_id"] == rid
