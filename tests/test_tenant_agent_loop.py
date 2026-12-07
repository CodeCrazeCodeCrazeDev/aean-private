"""Adversarial tenant checks for the agent-loop prediction/memory plane."""
from __future__ import annotations

import pytest

from ops.agent_loop import AgentLoop
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("loop-a")
    venture_b = op.create_venture("loop-b")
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
            org, "loop:predict", 1, data_class="operational",
            idempotency_key=f"{org}-predict")
        access.set_policy(
            org, "loop:observe", 1, data_class="operational",
            idempotency_key=f"{org}-observe")
        access.set_policy(
            org, "data:process:read", 0, data_class="process",
            idempotency_key=f"{org}-process-read")
        access.set_policy(
            org, "data:research:read", 0, data_class="research",
            idempotency_key=f"{org}-research-read")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _loop(op, vid, principal):
    return AgentLoop(op, vid, principal_id=principal)


def _prediction_count(op, vid) -> int:
    return op.db.execute(
        "SELECT COUNT(*) FROM predictions WHERE venture_id=?",
        (vid,)).fetchone()[0]


def _latest_denied(op) -> str:
    row = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    return row["data"] if row else ""


def test_member_predicts_observes_and_reads_own_venture():
    op, _, venture_a, _ = _world()
    loop = _loop(op, venture_a, "member-a")
    pid = loop.predict("sales", "reply within a week", 0.6, "member-a")
    assert _prediction_count(op, venture_a) == 1
    out = loop.observe_result(pid, "no reply", expected_value=1.0,
                              realized_value=0.0)
    assert out["resolved"] is True
    model = loop.self_model()
    assert model["sales"]["n"] == 1
    mem = loop.memory()
    assert isinstance(mem["episodic"], list)
    assert op.verify_event_chain()["ok"] is True


def test_viewer_reads_but_cannot_write_predictions():
    op, _, venture_a, _ = _world()
    viewer = _loop(op, venture_a, "viewer-a")
    assert viewer.self_model() == {}
    assert viewer.memory()["procedural"] == []
    with pytest.raises(PermissionDenied):
        viewer.predict("sales", "x", 0.5, "viewer-a")
    with pytest.raises(PermissionDenied):
        viewer.observe_result(1, "x")
    assert _prediction_count(op, venture_a) == 0
    assert "role_below_required_level" in _latest_denied(op)


@pytest.mark.parametrize("principal", [None, "mallory", "nobody"])
def test_foreign_missing_unknown_cannot_predict_or_read(principal):
    op, _, venture_a, _ = _world()
    loop = _loop(op, venture_a, principal)
    with pytest.raises(PermissionDenied):
        loop.predict("sales", "x", 0.5, principal or "anon")
    with pytest.raises(PermissionDenied):
        loop.self_model()
    with pytest.raises(PermissionDenied):
        loop.memory()
    assert _prediction_count(op, venture_a) == 0


def test_cross_organization_prediction_isolation():
    op, _, venture_a, venture_b = _world()
    b_loop = _loop(op, venture_b, "bob")
    b_loop.predict("sales", "b-claim", 0.5, "bob")
    a_loop = _loop(op, venture_a, "alice")
    a_loop.predict("sales", "a-claim", 0.5, "alice")
    assert _prediction_count(op, venture_a) == 1
    assert _prediction_count(op, venture_b) == 1
    with pytest.raises(PermissionDenied):
        _loop(op, venture_b, "alice").predict("sales", "x", 0.5, "alice")
    with pytest.raises(PermissionDenied):
        _loop(op, venture_a, "bob").self_model()


def test_revoked_member_loses_write_and_read():
    op, access, venture_a, _ = _world()
    loop = _loop(op, venture_a, "member-a")
    loop.predict("sales", "before", 0.5, "member-a")
    access.revoke_member(
        "org-a", "member-a", idempotency_key="revoke-member-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        loop.predict("sales", "after", 0.5, "member-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        loop.self_model()
    assert _prediction_count(op, venture_a) == 1


def test_denial_records_metadata_only_and_chain_stays_valid():
    op, _, venture_a, _ = _world()
    loop = _loop(op, venture_a, "mallory")
    with pytest.raises(PermissionDenied):
        loop.predict("sales", "do-not-log-this-expected", 0.5,
                     "mallory")
    denial = _latest_denied(op)
    assert "do-not-log-this-expected" not in denial
    assert _prediction_count(op, venture_a) == 0
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_keeps_legacy_loop_behavior():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization("org", "Org", "owner",
                               idempotency_key="org")
    access.set_enforcement_mode("legacy_optional")
    unowned = op.create_venture("legacy-loop")
    loop = AgentLoop(op, unowned)
    pid = loop.predict("sales", "legacy", 0.5, "local")
    assert loop.observe_result(pid, "done")["resolved"] is True
    assert "sales" in loop.self_model()
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        loop.predict("sales", "strict", 0.5, "local")
    with pytest.raises(PermissionDenied):
        loop.self_model()


def test_no_tenant_layer_keeps_full_legacy_behavior():
    op = Operator(":memory:")
    vid = op.create_venture("plain")
    loop = AgentLoop(op, vid)
    pid = loop.predict("sales", "x", 0.5, "local")
    assert loop.observe_result(pid, "y")["resolved"] is True
    assert "sales" in loop.self_model()
    assert isinstance(loop.memory()["episodic"], list)
