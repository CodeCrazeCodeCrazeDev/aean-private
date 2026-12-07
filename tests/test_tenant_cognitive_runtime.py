"""Adversarial tenant checks for the cognitive-runtime cycle plane."""
from __future__ import annotations

import pytest

from ops.cognitive_runtime import UnifiedCognitiveRuntime
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("ucr-a")
    venture_b = op.create_venture("ucr-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, "tenant:venture:bind", 3, data_class="tenant_ownership",
            idempotency_key=f"{org}-bind")
        access.set_policy(
            org, "cognitive:run", 1, data_class="operational",
            idempotency_key=f"{org}-run")
        for action, level, dc in (
                ("task:spawn", 1, "operational"),
                ("loop:predict", 1, "operational"),
                ("loop:observe", 1, "operational"),
                ("data:process:read", 0, "process"),
                ("data:research:read", 0, "research"),
                ("data:goal:read", 0, "goal"),
                ("research:write", 1, "research"),
                ("permission:grant", 3, "tenant_ownership"),
                ("tool:synthetic_measure", 1, "operational"),
                ("improve:sense", 1, "operational"),
                ("improve:propose", 1, "operational"),
                ("exec:goal", 1, "operational"),
                ("exec:belief", 1, "operational"),
                ("exec:tick", 1, "operational"),
                ("data:exec:read", 0, "operational")):
            access.set_policy(
                org, action, level, data_class=dc,
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    op.grant(venture_a, "tool:synthetic_measure", 1, "alice")
    return op, access, venture_a, venture_b


def _fixture(name):
    import sys
    sys.path.insert(0, "tests")
    import test_cognitive_runtime as tcr  # noqa: E402
    return getattr(tcr, name)


def _spec():
    return _fixture("_spec")()


def _rt(op, vid, principal, tmp_path, name="ucr.jsonl"):
    return UnifiedCognitiveRuntime(
        op, str(tmp_path / name), vid,
        _fixture("_registry")(op), principal_id=principal)


def test_member_run_allowed(tmp_path):
    op, _, vid_a, _ = _world()
    rt = _rt(op, vid_a, "member-a", tmp_path)
    out = rt.run(_spec())
    assert out["status"] == "synthetic_cycle_complete"


def test_foreign_and_missing_denied(tmp_path):
    op, _, vid_a, _ = _world()
    for principal in ("bob", None, "ghost"):
        rt = _rt(op, vid_a, principal, tmp_path,
                 name=f"u-{principal}.jsonl")
        with pytest.raises(PermissionDenied):
            rt.run(_spec())
    assert op.db.execute(
        "SELECT COUNT(*) FROM ucr_runs").fetchone()[0] == 0


def test_revoked_member_denied(tmp_path):
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    rt = _rt(op, vid_a, "member-a", tmp_path)
    with pytest.raises(PermissionDenied):
        rt.run(_spec())


def test_replay_reauthorized(tmp_path):
    op, _, vid_a, _ = _world()
    rt = _rt(op, vid_a, "member-a", tmp_path)
    rt.run(_spec())
    access = TenantAccess(op)
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-2")
    with pytest.raises(PermissionDenied):
        rt.run(_spec())  # stored receipts never returned to a dead principal


def test_unowned_optional_and_strict(tmp_path):
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("ucr-free")
    rt = _rt(op, vid, None, tmp_path)
    rt.run(_spec())
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        rt.run(_spec())


def test_event_chain_valid(tmp_path):
    op, _, vid_a, _ = _world()
    rt = _rt(op, vid_a, "member-a", tmp_path)
    rt.run(_spec())
    assert op.verify_event_chain()["ok"] is True
