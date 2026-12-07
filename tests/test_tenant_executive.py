"""Adversarial tenant checks for the ExecutiveCore cognition plane."""
from __future__ import annotations

import pytest

from ops.executive import ExecutiveCore
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("exec:goal", 1),
    ("exec:belief", 1),
    ("exec:tick", 1),
    ("data:goal:read", 0),
    ("data:exec:read", 0),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("ex-a")
    vid_b = op.create_venture("ex-b")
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
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", vid_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, vid_a, vid_b


def _ec(op, vid, principal="member-a"):
    return ExecutiveCore(op, vid, principal_id=principal)


def test_member_goal_and_belief_flow():
    op, _, vid_a, _ = _world()
    ec = _ec(op, vid_a)
    oid = ec.compile_goal("grow", metrics=[{"k": "v"}])
    assert ec.goal(oid)["text"] == "grow"
    bid = ec.record_belief("claim", 0.5)
    assert bid
    assert ec.stale_beliefs(older_than=-1)  # everything is stale
    out = ec.tick({"candidates": []})
    assert out["verdict"] == "no_candidates"
    assert out["action_authorized"] is False


def test_viewer_reads_writes_denied():
    op, _, vid_a, _ = _world()
    ec = _ec(op, vid_a)
    oid = ec.compile_goal("g", metrics=[{"k": "v"}])
    viewer = _ec(op, vid_a, "viewer-a")
    assert viewer.goal(oid)["text"] == "g"
    assert isinstance(viewer.stale_beliefs(), list)
    with pytest.raises(PermissionDenied):
        viewer.compile_goal("x", metrics=[{"k": "v"}])
    with pytest.raises(PermissionDenied):
        viewer.record_belief("c", 0.1)
    with pytest.raises(PermissionDenied):
        viewer.tick({})


def test_foreign_and_missing_denied_every_surface():
    op, _, vid_a, _ = _world()
    ec = _ec(op, vid_a)
    oid = ec.compile_goal("g", metrics=[{"k": "v"}])
    for principal in ("bob", None, "ghost"):
        foreign = _ec(op, vid_a, principal)
        with pytest.raises(PermissionDenied):
            foreign.compile_goal("x", metrics=[{"k": "v"}])
        with pytest.raises(PermissionDenied):
            foreign.goal(oid)
        with pytest.raises(PermissionDenied):
            foreign.record_belief("c", 0.1)
        with pytest.raises(PermissionDenied):
            foreign.stale_beliefs()
        with pytest.raises(PermissionDenied):
            foreign.tick({})
    assert op.db.execute(
        "SELECT COUNT(*) FROM objectives").fetchone()[0] == 1
    assert op.db.execute(
        "SELECT COUNT(*) FROM belief_ledger").fetchone()[0] == 0


def test_cross_venture_isolation():
    op, _, vid_a, vid_b = _world()
    ea = _ec(op, vid_a)
    eb = _ec(op, vid_b, "bob")
    oid_a = ea.compile_goal("a-goal", metrics=[{"k": "v"}])
    oid_b = eb.compile_goal("b-goal", metrics=[{"k": "v"}])
    assert ea.goal(oid_a)["text"] == "a-goal"
    assert eb.goal(oid_b)["text"] == "b-goal"
    # bob's executive on venture_b cannot read venture_a's objective
    with pytest.raises((KeyError, PermissionDenied)):
        eb.goal(oid_a)


def test_revoked_member_denied():
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    ec = _ec(op, vid_a)
    with pytest.raises(PermissionDenied):
        ec.compile_goal("x", metrics=[{"k": "v"}])
    with pytest.raises(PermissionDenied):
        ec.tick({})


def test_no_venture_context_still_denies_scoped_state():
    op, _, _, _ = _world()
    ec = ExecutiveCore(op)
    with pytest.raises(PermissionError):
        ec.compile_goal("x", metrics=[{"k": "v"}])
    with pytest.raises(PermissionError):
        ec.record_belief("c", 0.1)
    # vid=None tick keeps the documented operator-global cognition path
    out = ec.tick({"candidates": []})
    assert out["verdict"] == "no_candidates"


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("ex-free")
    ec = ExecutiveCore(op, vid)
    oid = ec.compile_goal("g", metrics=[{"k": "v"}])
    assert ec.goal(oid)["text"] == "g"
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        ec.compile_goal("x", metrics=[{"k": "v"}])
    with pytest.raises(PermissionDenied):
        ec.goal(oid)


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    ec = _ec(op, vid_a)
    ec.compile_goal("g", metrics=[{"k": "v"}])
    with pytest.raises(PermissionDenied):
        _ec(op, vid_a, "bob").tick({})
    assert op.verify_event_chain()["ok"] is True
