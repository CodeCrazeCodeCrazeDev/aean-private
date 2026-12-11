"""Adversarial tenant checks for the filesystem sensing plane."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.sensing import Sensor
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("sense-a")
    venture_b = op.create_venture("sense-b")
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
            org, "sense:emit", 1, data_class="operational",
            idempotency_key=f"{org}-emit")
        access.set_policy(
            org, "sense:resolve", 1, data_class="operational",
            idempotency_key=f"{org}-resolve")
        access.set_policy(
            org, "data:signal:read", 0, data_class="operational",
            idempotency_key=f"{org}-signal-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _sensor(op, vid, principal, tmp_path):
    watch = tmp_path / f"watch-{vid}-{principal or 'none'}"
    watch.mkdir(parents=True, exist_ok=True)
    (watch / "src.txt").write_text("fixture")
    return Sensor(op, vid, str(watch), principal_id=principal)


def test_member_poll_emits_and_pending_reads(tmp_path):
    op, _, vid_a, _ = _world()
    sensor = _sensor(op, vid_a, "member-a", tmp_path)
    signals = sensor.poll()
    assert signals and signals[0]["kind"] == "new_source"
    viewer = Sensor(op, vid_a, str(tmp_path / "w2"),
                    principal_id="viewer-a")
    (tmp_path / "w2").mkdir(exist_ok=True)
    assert viewer.pending()
    sensor.resolve_signal(signals[0]["id"], status="triaged")


def test_foreign_admin_cannot_emit_read_or_resolve(tmp_path):
    op, _, vid_a, _ = _world()
    sensor = _sensor(op, vid_a, "bob", tmp_path)
    with pytest.raises(PermissionDenied):
        sensor.poll()
    with pytest.raises(PermissionDenied):
        sensor.pending()
    assert op.db.execute(
        "SELECT COUNT(*) FROM signals WHERE venture_id=?",
        (vid_a,)).fetchone()[0] == 0


def test_missing_and_unknown_principals_denied(tmp_path):
    op, _, vid_a, _ = _world()
    for principal in (None, "ghost"):
        sensor = _sensor(op, vid_a, principal, tmp_path)
        with pytest.raises(PermissionDenied):
            sensor.poll()
        with pytest.raises(PermissionDenied):
            sensor.pending()


def test_cross_venture_signal_scope(tmp_path):
    op, _, vid_a, vid_b = _world()
    sensor_b = _sensor(op, vid_b, "bob", tmp_path)
    sid = sensor_b.poll()[0]["id"]
    # a tenant-authorized principal on venture_a cannot triage
    # venture_b's signal — the ownership row check denies it.
    sensor_a = Sensor(op, vid_a, str(tmp_path / "wa"),
                      principal_id="member-a")
    (tmp_path / "wa").mkdir(exist_ok=True)
    with pytest.raises(PermissionError):
        sensor_a.resolve_signal(sid)


def test_revoked_member_denied(tmp_path):
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    sensor = _sensor(op, vid_a, "member-a", tmp_path)
    with pytest.raises(PermissionDenied):
        sensor.poll()


def test_unowned_optional_fallback(tmp_path):
    op = Operator(":memory:")
    TenantAccess(op)
    vid = op.create_venture("sense-free")
    watch = tmp_path / "free"
    watch.mkdir()
    (watch / "s.txt").write_text("x")
    sensor = Sensor(op, vid, str(watch))
    assert sensor.poll()
    assert sensor.pending()


def test_unowned_strict_denies(tmp_path):
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.set_enforcement_mode("strict")
    vid = op.create_venture("sense-strict")
    watch = tmp_path / "strict"
    watch.mkdir()
    (watch / "s.txt").write_text("x")
    sensor = Sensor(op, vid, str(watch))
    with pytest.raises(PermissionDenied):
        sensor.poll()


def test_no_tenant_tables_legacy(tmp_path):
    op = Operator(":memory:")
    vid = op.create_venture("sense-legacy")
    watch = tmp_path / "legacy"
    watch.mkdir()
    (watch / "s.txt").write_text("x")
    sensor = Sensor(op, vid, str(watch))
    assert sensor.poll()
    assert sensor.pending()
    assert op.verify_event_chain()["ok"] is True
