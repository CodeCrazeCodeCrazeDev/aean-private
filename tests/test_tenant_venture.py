"""Adversarial tenant checks for the Venture founder-workspace plane."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from ops.venture import Venture

ACTIONS = (
    ("venture:contact", 1),
    ("venture:offer", 1),
    ("venture:experiment", 1),
    ("experiment:lock", 1),
    ("venture:opportunity", 1),
    ("venture:pattern", 1),
    ("venture:escalate", 1),
    ("venture:outcome", 1),
    ("venture:cash", 1),
    ("data:venture:read", 0),
    ("task:spawn", 1),
    ("tenant:venture:bind", 3),
)


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("v-a")
    venture_b = op.create_venture("v-b")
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
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _v(op, vid, principal="member-a"):
    return Venture(op, vid, principal_id=principal)


def test_member_full_workspace_flow():
    op, _, vid_a, _ = _world()
    v = _v(op, vid_a)
    cid = v.add_contact("alias-1", "email", "signup-form")
    oid = v.add_offer("offer", 0.5, 1e12)
    eid = v.open_experiment("h", "interview")
    opp = v.add_opportunity("pain", 0.8)
    assert all(x for x in (cid, oid, eid, opp))
    assert v.record_pattern("seg", 1.0, 25)
    assert v.escalate("member-a", "note", "same_day")
    v.cash(10.0, "earn", "member-a")
    assert v.balance() == 10.0
    board = v.board()
    assert board["cash_balance"] == 10.0
    assert len(board["escalations_open"]) == 1


def test_viewer_can_read_not_write():
    op, _, vid_a, _ = _world()
    v = _v(op, vid_a)
    v.cash(5.0, "seed", "member-a")
    viewer = _v(op, vid_a, "viewer-a")
    assert viewer.balance() == 5.0
    assert viewer.board()["cash_balance"] == 5.0
    assert isinstance(viewer.escalation_queue(), list)
    with pytest.raises(PermissionDenied):
        viewer.cash(1.0, "x", "viewer-a")
    with pytest.raises(PermissionDenied):
        viewer.add_offer("o", 0.1, 1e12)


def test_foreign_principal_denied_all_surfaces():
    op, _, vid_a, _ = _world()
    for principal in ("bob", None, "ghost"):
        v = _v(op, vid_a, principal)
        with pytest.raises(PermissionDenied):
            v.add_offer("o", 0.1, 1e12)
        with pytest.raises(PermissionDenied):
            v.cash(1.0, "x", principal or "ghost")
        with pytest.raises(PermissionDenied):
            v.balance()
        with pytest.raises(PermissionDenied):
            v.board()
        with pytest.raises(PermissionDenied):
            v.add_opportunity("p", 0.5)
        with pytest.raises(PermissionDenied):
            v.open_experiment("h", "a")
        with pytest.raises(PermissionDenied):
            v.record_pattern("t", 1.0, 25)
        with pytest.raises(PermissionDenied):
            v.escalate(principal or "ghost", "k", "same_day")
        with pytest.raises(PermissionDenied):
            v.add_contact("n", "c", "consent")
        with pytest.raises(PermissionDenied):
            v.escalation_queue()
        with pytest.raises(PermissionDenied):
            v.drain_escalations()
    for table in ("offers", "cash_ledger", "opportunities",
                  "experiments", "winning_patterns", "escalations",
                  "contacts"):
        assert op.db.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_actor_param_attributed_not_principal():
    op, _, vid_a, _ = _world()
    # a member principal cannot launder a write through a foreign actor
    v = _v(op, vid_a, "member-a")
    with pytest.raises(PermissionDenied):
        v.cash(1.0, "x", "bob")
    with pytest.raises(PermissionDenied):
        v.escalate("bob", "k", "same_day")
    with pytest.raises(PermissionDenied):
        v.record_outcome(1, "m", 1.0, 1.0, "s", by="bob")


def test_cross_venture_isolation():
    op, _, vid_a, vid_b = _world()
    va = _v(op, vid_a)
    vb = _v(op, vid_b, "bob")
    va.cash(10.0, "a", "member-a")
    vb.cash(-3.0, "b", "bob")
    assert va.balance() == 10.0
    assert vb.balance() == -3.0
    eid_a = va.open_experiment("ha", "act-a")
    # bob owns venture_b's org but is foreign to venture_a
    vbob = Venture(op, vid_a, principal_id="bob")
    with pytest.raises(PermissionDenied):
        vbob.record_outcome(eid_a, "m", 1.0, 1.0, "s", by="bob")


def test_revoked_member_denied():
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    v = _v(op, vid_a)
    with pytest.raises(PermissionDenied):
        v.add_offer("o", 0.1, 1e12)
    with pytest.raises(PermissionDenied):
        v.balance()


def test_experiment_lock_and_amend_gated():
    op, _, vid_a, _ = _world()
    v = _v(op, vid_a)
    eid = v.open_experiment("h", "a", cost_cap=0)
    v.amend_experiment(eid, hypothesis="h2")
    v.lock_experiment(eid, by="member-a")
    with pytest.raises(PermissionError):
        v.amend_experiment(eid, hypothesis="h3")
    foreign = Venture(op, vid_a, principal_id="bob")
    with pytest.raises(PermissionDenied):
        foreign.lock_experiment(eid, by="bob")
    with pytest.raises(PermissionDenied):
        foreign.amend_experiment(eid, hypothesis="h4")


def test_record_outcome_flow():
    op, _, vid_a, _ = _world()
    v = _v(op, vid_a)
    eid = v.open_experiment("h", "a", baseline=1.0, stop_rule="s",
                            cost_cap=5.0)
    out = v.record_outcome(eid, "metric", 2.0, 123.0, "obs", by="member-a")
    assert out["delta"] == 1.0
    assert out["report_id"]


def test_drain_escalations_gated_and_scoped():
    op, _, vid_a, vid_b = _world()
    va = _v(op, vid_a)
    vb = _v(op, vid_b, "bob")
    # a foreign actor denied on vid_b queues a tenant denial for vid_b only
    with pytest.raises(PermissionDenied):
        vb.cash(1.0, "x", "member-a")
    n = vb.drain_escalations()
    assert n >= 1
    kinds = [r["kind"] for r in vb.escalation_queue()]
    assert "tenant_access_denied" in kinds
    # venture_a's queue sees nothing — the denial is attributed to vid_b
    assert va.drain_escalations() == 0
    assert va.escalation_queue() == []


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("v-free")
    v = Venture(op, vid)
    v.add_offer("o", 0.1, 1e12)
    v.cash(2.0, "x", "local")
    assert v.balance() == 2.0
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        v.add_offer("o2", 0.1, 1e12)
    with pytest.raises(PermissionDenied):
        v.balance()


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    v = _v(op, vid_a)
    v.add_offer("o", 0.1, 1e12)
    with pytest.raises(PermissionDenied):
        v.cash(1.0, "x", "bob")
    assert op.verify_event_chain()["ok"] is True
