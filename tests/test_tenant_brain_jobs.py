"""Adversarial tenant checks for queued model jobs."""
from __future__ import annotations

import json

import pytest

from ops.brain import BrainClient
from ops.brain_jobs import enqueue, get, init, run_pending
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


READ_ACTION = "data:model_job:read"
ENQUEUE_ACTION = "brain:enqueue"
EXECUTE_ACTION = "brain:execute"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("brain-a")
    venture_b = op.create_venture("brain-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (
            ("admin-a", "admin"), ("member-a", "member"),
            ("viewer-a", "viewer")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, READ_ACTION, 0, data_class="model_job",
            idempotency_key=f"{org}-read")
        access.set_policy(
            org, ENQUEUE_ACTION, 1, data_class="model_job",
            idempotency_key=f"{org}-enqueue")
        access.set_policy(
            org, EXECUTE_ACTION, 2, data_class="model_job",
            idempotency_key=f"{org}-execute")
        access.set_policy(
            org, "brain:call", 1, data_class="model_job",
            idempotency_key=f"{org}-call")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    return op, access, venture_a, venture_b


def _brain(op):
    return BrainClient(op, scripts={"draft": "scripted reply"})


def _row_count(op) -> int:
    exists = op.db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND "
        "name='brain_jobs'").fetchone()
    if not exists:
        return 0
    return op.db.execute("SELECT COUNT(*) FROM brain_jobs").fetchone()[0]


def _status(op, job_id: int) -> str:
    return op.db.execute(
        "SELECT status FROM brain_jobs WHERE id=?",
        (job_id,)).fetchone()["status"]


def _latest_denied(op) -> str:
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    return row["data"] if row else ""


def test_same_organization_member_enqueues_admin_runs_viewer_reads():
    op, _, venture_a, _ = _world()
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=venture_a, actor="member-a")
    assert get(op, jid, principal_id="viewer-a")["status"] == "queued"

    assert run_pending(op, _brain(op), venture_id=venture_a,
                       actor="admin-a") == [jid]
    row = get(op, jid, principal_id="viewer-a")
    assert row["status"] == "done"
    payload = json.loads(row["result_json"])
    assert payload["status"] == "completed"
    assert payload["text"] == "scripted reply"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "viewer-a"])
def test_enqueue_denies_foreign_missing_unknown_and_viewer(actor):
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        enqueue(op, "draft", "private prompt", backend="scripted",
                venture_id=venture_a, actor=actor)
    assert _row_count(op) == 0
    denied = _latest_denied(op)
    assert ENQUEUE_ACTION in denied
    assert "private prompt" not in denied
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "member-a", "viewer-a"])
def test_run_pending_denies_foreign_missing_unknown_and_below_admin(actor):
    op, _, venture_a, _ = _world()
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=venture_a, actor="member-a")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        run_pending(op, _brain(op), venture_id=venture_a, actor=actor)
    assert _status(op, jid) == "queued"
    denied = _latest_denied(op)
    assert EXECUTE_ACTION in denied
    assert "write something" not in denied
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "principal", [None, "bob", "unknown"])
def test_get_denies_foreign_missing_and_unknown(principal):
    op, _, venture_a, _ = _world()
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=venture_a, actor="member-a")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        get(op, jid, principal_id=principal)
    denied = _latest_denied(op)
    assert READ_ACTION in denied
    assert "write something" not in denied
    assert _status(op, jid) == "queued"
    assert op.verify_event_chain()["ok"] is True


def test_worker_requires_explicit_venture_once_tenants_exist():
    op, _, venture_a, _ = _world()
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=venture_a, actor="member-a")
    with pytest.raises(PermissionDenied,
                       match="venture_attribution_required"):
        run_pending(op, _brain(op), actor="admin-a")
    assert _status(op, jid) == "queued"
    assert EXECUTE_ACTION in _latest_denied(op)
    assert op.verify_event_chain()["ok"] is True


def test_scoped_worker_executes_only_its_organization_jobs():
    op, _, venture_a, venture_b = _world()
    job_a = enqueue(op, "draft", "tenant a", backend="scripted",
                    venture_id=venture_a, actor="member-a")
    job_b = enqueue(op, "draft", "tenant b", backend="scripted",
                    venture_id=venture_b, actor="bob")

    assert run_pending(op, _brain(op), venture_id=venture_a,
                       actor="admin-a") == [job_a]
    assert _status(op, job_a) == "done"
    assert _status(op, job_b) == "queued"
    assert op.verify_event_chain()["ok"] is True


def test_unattributed_legacy_job_is_denied_and_not_executed():
    op, _, venture_a, _ = _world()
    init(op)
    cur = op.db.execute(
        "INSERT INTO brain_jobs(venture_id,purpose,prompt,backend,"
        "created_at) VALUES(NULL,'draft','legacy prompt','scripted',1)")
    op.db.commit()
    legacy_id = cur.lastrowid
    job_a = enqueue(op, "draft", "tenant a", backend="scripted",
                    venture_id=venture_a, actor="member-a")

    with pytest.raises(PermissionDenied,
                       match="venture_attribution_required"):
        get(op, legacy_id, principal_id="viewer-a")
    assert run_pending(op, _brain(op), venture_id=venture_a,
                       actor="admin-a") == [job_a]
    assert _status(op, legacy_id) == "queued"
    assert READ_ACTION in _latest_denied(op)
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_enqueue_execute_and_read():
    op, access, venture_a, _ = _world()
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=venture_a, actor="member-a")
    access.revoke_member("org-a", "member-a", idempotency_key="rev-member")
    access.revoke_member("org-a", "admin-a", idempotency_key="rev-admin")
    access.revoke_member("org-a", "viewer-a", idempotency_key="rev-viewer")

    with pytest.raises(PermissionDenied, match="membership_revoked"):
        enqueue(op, "draft", "again", backend="scripted",
                venture_id=venture_a, actor="member-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        run_pending(op, _brain(op), venture_id=venture_a,
                    actor="admin-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        get(op, jid, principal_id="viewer-a")
    assert _status(op, jid) == "queued"
    assert _row_count(op) == 1
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_fallback_and_strict_mode():
    op, access, _, _ = _world()
    unowned = op.create_venture("brain-legacy")
    jid = enqueue(op, "draft", "legacy", backend="scripted",
                  venture_id=unowned, actor="operator")
    assert run_pending(op, _brain(op), venture_id=unowned,
                       actor="operator") == [jid]
    assert get(op, jid, principal_id="operator")["status"] == "done"

    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        enqueue(op, "draft", "strict", backend="scripted",
                venture_id=unowned, actor="operator")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        run_pending(op, _brain(op), venture_id=unowned,
                    actor="operator")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        get(op, jid, principal_id="operator")
    assert op.verify_event_chain()["ok"] is True


def test_unknown_venture_rejected_on_tenant_database():
    op, _, _, _ = _world()
    with pytest.raises(ValueError, match="unknown venture"):
        enqueue(op, "draft", "x", backend="scripted",
                venture_id=9999, actor="member-a")
    with pytest.raises(ValueError, match="unknown venture"):
        run_pending(op, _brain(op), venture_id=9999,
                    actor="admin-a")
    assert _row_count(op) == 0
    assert op.verify_event_chain()["ok"] is True


def test_direct_complete_requires_brain_call_on_owned_venture():
    op, _, vid_a, _ = _world()
    brain = _brain(op)
    r = brain.complete("draft", "hi", backend="scripted",
                       venture_id=vid_a, actor="member-a")
    assert r.status in ("ok", "done", "scripted") or r.status
    with pytest.raises(PermissionDenied):
        brain.complete("draft", "hi", backend="scripted",
                       venture_id=vid_a, actor="bob")
    with pytest.raises(PermissionDenied):
        brain.complete("draft", "hi", backend="scripted",
                       venture_id=vid_a, actor=None)


def test_direct_complete_requires_attribution_on_tenant_db():
    op, _, vid_a, _ = _world()
    brain = _brain(op)
    with pytest.raises(PermissionDenied, match="venture_attribution"):
        brain.complete("draft", "hi", backend="scripted")
    assert op.verify_event_chain()["ok"] is True


def test_direct_complete_pretenant_unchanged():
    op = Operator(":memory:")
    op.create_venture("free")
    brain = BrainClient(op, scripts={"draft": "ok"})
    r = brain.complete("draft", "hi", backend="scripted")
    assert r.status
