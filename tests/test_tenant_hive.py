"""Adversarial tenant checks for the Hive coordination plane.

Hive tables carry no venture column; the tenant boundary is the
`venture_id` bound at construction plus the per-action gate. A
`venture_id=None` hive keeps the documented supervisor-global path.
"""
from __future__ import annotations

import pytest

from ops.hive import Hive
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("hive:agent", 1),
    ("hive:message", 1),
    ("hive:write", 1),
    ("hive:task", 1),
    ("data:hive:read", 0),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("hive-a")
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
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    return op, access, vid_a


def _hive(op, vid, principal="member-a"):
    return Hive(op, vid, principal_id=principal)


def test_member_full_flow():
    op, _, vid = _world()
    h = _hive(op, vid)
    a1 = h.spawn("worker", ["research"])
    a2 = h.spawn("worker", ["research"])
    tid = h.add_task("probe", required_caps=["research"])
    h.assign(tid, a1)
    h.submit(tid, a1, "answer")
    h.submit(tid, a2, "answer")
    assert h.verify_independence(tid) is True
    mid = h.post(a1, a2, "result", "evidence-pack", task_id=tid)
    assert mid
    h.write("research", "k1", {"v": 1}, author_id=a1)
    assert h.read("research", "k1")["k"] == "k1"
    assert h.history("research", "k1")
    assert h.token_allows(a1, "research") is True
    h.complete_task(tid, result="done", agent_id=a1)
    h.evaluate_agent(a1, "research", correct=True, confidence=0.8)
    assert h.calibration(a1, "research")["n"] == 1
    assert isinstance(h.contest(tid), dict)
    assert isinstance(h.meta_coordinate(tid), dict)
    assert isinstance(h.inbox(a2), list)
    h.transition(a1, "reported")
    h.terminate(a1, reason="done")


def test_viewer_read_only():
    op, _, vid = _world()
    member = _hive(op, vid)
    aid = member.spawn("worker", ["research"])
    member.write("research", "k1", 1, author_id=aid)
    viewer = _hive(op, vid, principal="viewer-a")
    assert viewer.read("research", "k1") is not None
    assert isinstance(viewer.inbox(aid), list)
    assert isinstance(viewer.ready_tasks(), list)
    assert isinstance(viewer.blocked_tasks(), list)
    with pytest.raises(PermissionDenied):
        viewer.spawn("worker", ["research"])
    with pytest.raises(PermissionDenied):
        viewer.write("research", "k2", 2, author_id=aid)
    with pytest.raises(PermissionDenied):
        viewer.post(aid, None, "result", "x")
    with pytest.raises(PermissionDenied):
        viewer.add_task("t")
    with pytest.raises(PermissionDenied):
        viewer.terminate(aid)


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_denied_every_class(principal):
    op, _, vid = _world()
    member = _hive(op, vid)
    aid = member.spawn("worker", ["research"])
    tid = member.add_task("probe")
    foreign = _hive(op, vid, principal=principal)
    for call in (
            lambda: foreign.spawn("worker", ["research"]),
            lambda: foreign.terminate(aid),
            lambda: foreign.transition(aid, "idle"),
            lambda: foreign.evaluate_agent(aid, "d", True, 0.5),
            lambda: foreign.post(aid, None, "result", "x"),
            lambda: foreign.write("d", "k", 1, author_id=aid),
            lambda: foreign.add_task("t"),
            lambda: foreign.assign(tid, aid),
            lambda: foreign.complete_task(tid),
            lambda: foreign.reclaim_stale(60),
            lambda: foreign.submit(tid, aid, "a"),
            lambda: foreign.referee(tid, aid, "r"),
            lambda: foreign.token_allows(aid, "x"),
            lambda: foreign.inbox(aid),
            lambda: foreign.read("d", "k"),
            lambda: foreign.history("d", "k"),
            lambda: foreign.ready_tasks(),
            lambda: foreign.blocked_tasks(),
            lambda: foreign.contest(tid),
            lambda: foreign.verify_independence(tid),
            lambda: foreign.calibration(aid, "d"),
            lambda: foreign.meta_coordinate(tid)):
        with pytest.raises(PermissionDenied):
            call()


def test_revoked_member_denied():
    op, access, vid = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    h = _hive(op, vid)
    with pytest.raises(PermissionDenied):
        h.spawn("worker", ["research"])
    with pytest.raises(PermissionDenied):
        h.read("d", "k")


def test_vid_none_supervisor_path_unchanged():
    """Hive(op) with no venture keeps the documented global path —
    same posture as the AgentOS supervisor."""
    op = Operator(":memory:")
    TenantAccess(op)
    h = Hive(op)
    aid = h.spawn("worker", ["research"])
    tid = h.add_task("probe", required_caps=["research"])
    h.assign(tid, aid)
    h.complete_task(tid, result="done")
    assert isinstance(h.blocked_tasks(), list)


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    vid = op.create_venture("hive-unowned")
    h = Hive(op, vid)
    aid = h.spawn("worker", ["research"])
    assert h.read("d", "k") is None
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        Hive(op, vid).spawn("worker", ["research"])
    with pytest.raises(PermissionDenied):
        h.read("d", "k")


def test_event_chain_valid_after_denials():
    op, _, vid = _world()
    foreign = _hive(op, vid, principal="member-b")
    with pytest.raises(PermissionDenied):
        foreign.spawn("worker", ["research"])
    _hive(op, vid).spawn("worker", ["research"])
    assert op.verify_event_chain()["ok"] is True
