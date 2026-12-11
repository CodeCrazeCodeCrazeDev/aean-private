"""Adversarial tenant checks for the goal-contract plane."""
from __future__ import annotations

import time

import pytest

from ops.goals import GoalEngine
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("goal-a")
    venture_b = op.create_venture("goal-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (("member-a", "member"),
                            ("viewer-a", "viewer")):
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
            org, "goal:contract", 1, data_class="operational",
            idempotency_key=f"{org}-contract")
        access.set_policy(
            org, "goal:review", 2, data_class="control_policy",
            idempotency_key=f"{org}-review")
        access.set_policy(
            org, "data:goal:read", 0, data_class="goal",
            idempotency_key=f"{org}-goal-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, GoalEngine(op), venture_a, venture_b


def _goal(engine) -> int:
    return engine.propose("close the loop", success_metric="one receipt")


def _contract_count(op, venture_id: int) -> int:
    return op.db.execute(
        "SELECT COUNT(*) FROM goal_contracts WHERE venture_id=?",
        (venture_id,)).fetchone()[0]


def _latest_denied(op) -> str:
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    return row["data"] if row else ""


def _locked(engine, op, gid, venture_id):
    engine.approve(gid, operator_approved=True)
    engine.lock_contract(
        gid, venture_id, guardrails={"minutes": 30},
        non_goals=["paid tools"], abandonment=["no capacity"],
        deadline=time.time() + 3600, budget=0, actor="member-a")
    engine.review_contract(gid, reviewer="owner", seconds=60,
                           source="fixture review", by="alice")


def test_member_locks_owner_reviews_and_execution_passes():
    op, _, engine, venture_a, _ = _world()
    gid = _goal(engine)
    _locked(engine, op, gid, venture_a)
    row = op.db.execute(
        "SELECT * FROM goal_contracts WHERE goal_id=?", (gid,)).fetchone()
    assert row["venture_id"] == venture_a and row["reviewer"]
    policy = engine.require_execution(
        gid, venture_a, {"minutes": 10, "spend": 0},
        principal_id="viewer-a")
    assert policy["metric"] == "one receipt"
    assert op.verify_event_chain()["ok"] is True


def test_viewer_cannot_lock_or_review():
    op, _, engine, venture_a, _ = _world()
    gid = _goal(engine)
    with pytest.raises(PermissionDenied):
        engine.lock_contract(
            gid, venture_a, guardrails={"minutes": 30},
            non_goals=["x"], abandonment=["y"],
            deadline=time.time() + 3600, budget=0, actor="viewer-a")
    assert _contract_count(op, venture_a) == 0
    engine.lock_contract(
        gid, venture_a, guardrails={"minutes": 30}, non_goals=["x"],
        abandonment=["y"], deadline=time.time() + 3600, budget=0,
        actor="member-a")
    with pytest.raises(PermissionDenied):
        engine.review_contract(gid, reviewer="r", seconds=60,
                               source="s", by="viewer-a")


@pytest.mark.parametrize("actor", [None, "mallory", "nobody"])
def test_foreign_missing_unknown_cannot_lock(actor):
    op, _, engine, venture_a, _ = _world()
    gid = _goal(engine)
    with pytest.raises(PermissionDenied):
        engine.lock_contract(
            gid, venture_a, guardrails={"minutes": 30},
            non_goals=["x"], abandonment=["y"],
            deadline=time.time() + 3600, budget=0, actor=actor)
    assert _contract_count(op, venture_a) == 0


def test_foreign_cannot_review_org_contract():
    op, _, engine, venture_a, _ = _world()
    gid = _goal(engine)
    engine.lock_contract(
        gid, venture_a, guardrails={"minutes": 30}, non_goals=["x"],
        abandonment=["y"], deadline=time.time() + 3600, budget=0,
        actor="member-a")
    for actor in ("mallory", "nobody", "member-a", None):
        with pytest.raises(PermissionDenied):
            engine.review_contract(gid, reviewer="r", seconds=60,
                                   source="s", by=actor)
    row = op.db.execute(
        "SELECT reviewer FROM goal_contracts WHERE goal_id=?",
        (gid,)).fetchone()
    assert row["reviewer"] is None


def test_require_execution_denied_across_organizations():
    op, _, engine, venture_a, venture_b = _world()
    gid = _goal(engine)
    _locked(engine, op, gid, venture_a)
    for principal in ("bob", "mallory", "nobody", None):
        with pytest.raises(PermissionDenied):
            engine.require_execution(
                gid, venture_a, {"minutes": 1, "spend": 0},
                principal_id=principal)
    assert op.verify_event_chain()["ok"] is True


def test_revoked_member_cannot_lock():
    op, access, engine, venture_a, _ = _world()
    access.revoke_member(
        "org-a", "member-a", idempotency_key="revoke-member-a")
    gid = _goal(engine)
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        engine.lock_contract(
            gid, venture_a, guardrails={"minutes": 30}, non_goals=["x"],
            abandonment=["y"], deadline=time.time() + 3600, budget=0,
            actor="member-a")
    assert _contract_count(op, venture_a) == 0


def test_unowned_venture_keeps_literal_operator_review():
    op = Operator(":memory:")
    TenantAccess(op).set_enforcement_mode("legacy_optional")
    engine = GoalEngine(op)
    unowned = op.create_venture("legacy-goal")
    gid = engine.propose("legacy", success_metric="m")
    engine.approve(gid, operator_approved=True)
    engine.lock_contract(
        gid, unowned, guardrails={"minutes": 10}, non_goals=["x"],
        abandonment=["y"], deadline=time.time() + 3600, budget=0)
    with pytest.raises(PermissionError, match="operator must record"):
        engine.review_contract(gid, reviewer="r", seconds=60,
                               source="s", by="alice")
    engine.review_contract(gid, reviewer="r", seconds=60, source="s",
                           by="operator")
    policy = engine.require_execution(
        gid, unowned, {"minutes": 1, "spend": 0})
    assert policy["metric"] == "m"


def test_strict_mode_denies_unowned_goal_surfaces():
    op = Operator(":memory:")
    TenantAccess(op).set_enforcement_mode("strict")
    engine = GoalEngine(op)
    unowned = op.create_venture("strict-goal")
    gid = engine.propose("strict", success_metric="m")
    with pytest.raises(PermissionDenied):
        engine.lock_contract(
            gid, unowned, guardrails={"minutes": 10}, non_goals=["x"],
            abandonment=["y"], deadline=time.time() + 3600, budget=0)
    with pytest.raises(PermissionDenied):
        engine.require_execution(gid, unowned, {},
                                 principal_id="owner")


def test_no_tenant_layer_keeps_full_legacy_behavior():
    op = Operator(":memory:")
    engine = GoalEngine(op)
    vid = op.create_venture("plain")
    gid = engine.propose("plain", success_metric="m")
    engine.approve(gid, operator_approved=True)
    engine.lock_contract(
        gid, vid, guardrails={"minutes": 10}, non_goals=["x"],
        abandonment=["y"], deadline=time.time() + 3600, budget=0)
    engine.review_contract(gid, reviewer="r", seconds=60, source="s")
    assert engine.require_execution(
        gid, vid, {"minutes": 1, "spend": 0})["metric"] == "m"
