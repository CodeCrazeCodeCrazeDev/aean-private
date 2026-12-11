"""Adversarial tenant checks for the release-control plane."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.self_improve import SelfImproveLoop
from ops.tenant_access import TenantAccess


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("si-a")
    venture_b = op.create_venture("si-b")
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
            org, "release:freeze", 2, data_class="operational",
            idempotency_key=f"{org}-freeze")
        access.set_policy(
            org, "release:review", 2, data_class="operational",
            idempotency_key=f"{org}-review")
        access.set_policy(
            org, "release:rehearse", 1, data_class="operational",
            idempotency_key=f"{org}-rehearse")
        access.set_policy(
            org, "improve:sense", 1, data_class="operational",
            idempotency_key=f"{org}-sense")
        access.set_policy(
            org, "improve:propose", 1, data_class="operational",
            idempotency_key=f"{org}-propose")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, venture_a, venture_b


def _frozen(loop: SelfImproveLoop) -> int:
    gid = loop.record_capability("fixture", current=0.2, target=0.9)
    cid = loop.propose(gid, "fixture hypothesis")
    loop.lock_eval_contract(cid, "fixture", "accuracy",
                            baseline=0.2, min_delta=0.1, min_samples=1)
    loop.freeze_release(cid, development_cases=["d1"],
                        heldout_cases=["h1"],
                        baseline_version="v1", candidate_version="v2")
    return cid


def test_owner_freezes_release_on_own_venture():
    op, _, vid_a, _ = _world()
    loop = SelfImproveLoop(op, vid_a, principal_id="alice")
    cid = _frozen(loop)
    assert op.db.execute(
        "SELECT scope FROM release_evaluations WHERE candidate_id=?",
        (cid,)).fetchone()["scope"] == str(vid_a)


def test_member_below_admin_cannot_freeze_or_review():
    op, _, vid_a, _ = _world()
    loop = SelfImproveLoop(op, vid_a, principal_id="member-a")
    gid = loop.record_capability("fixture", current=0.2, target=0.9)
    cid = loop.propose(gid, "h")
    loop.lock_eval_contract(cid, "fixture", "accuracy", min_samples=1)
    with pytest.raises(PermissionDenied):
        loop.freeze_release(cid, development_cases=["d"],
                            heldout_cases=["h"],
                            baseline_version="v1", candidate_version="v2")
    assert op.db.execute(
        "SELECT COUNT(*) FROM release_evaluations WHERE candidate_id=?",
        (cid,)).fetchone()[0] == 0


def test_foreign_admin_cannot_freeze_or_review():
    op, _, vid_a, _ = _world()
    setup = SelfImproveLoop(op, vid_a, principal_id="alice")
    gid = setup.record_capability("fixture", current=0.2, target=0.9)
    cid = setup.propose(gid, "h")
    setup.lock_eval_contract(cid, "fixture", "accuracy", min_samples=1)
    loop = SelfImproveLoop(op, vid_a, principal_id="mallory")
    with pytest.raises(PermissionDenied):
        loop.freeze_release(cid, development_cases=["d"],
                            heldout_cases=["h"],
                            baseline_version="v1", candidate_version="v2")
    with pytest.raises(PermissionDenied):
        loop.review_release(cid, case_ids=["h"], reviewer="mallory",
                            review_seconds=10, by="mallory")


def test_missing_and_unknown_principals_denied():
    op, _, vid_a, _ = _world()
    setup = SelfImproveLoop(op, vid_a, principal_id="alice")
    for principal in (None, "ghost"):
        loop = SelfImproveLoop(op, vid_a, principal_id=principal)
        gid = setup.record_capability("fixture", current=0.2,
                                      target=0.9)
        cid = setup.propose(gid, "h")
        setup.lock_eval_contract(cid, "fixture", "accuracy",
                                 min_samples=1)
        with pytest.raises(PermissionDenied):
            loop.freeze_release(cid, development_cases=["d"],
                                heldout_cases=["h"],
                                baseline_version="v1",
                                candidate_version="v2")


def test_revoked_member_denied():
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    loop = SelfImproveLoop(op, vid_a, principal_id="member-a")
    with pytest.raises(PermissionDenied):
        loop.rehearse_rollback(1)


def test_release_scope_crosses_no_tenant():
    op, _, vid_a, vid_b = _world()
    loop_a = SelfImproveLoop(op, vid_a, principal_id="alice")
    cid_a = _frozen(loop_a)
    # bob legitimately administers venture_b, so tenant auth passes;
    # the release-scope check then refuses org-a's frozen contract.
    loop_b = SelfImproveLoop(op, vid_b, principal_id="bob")
    with pytest.raises(PermissionError):
        loop_b.review_release(cid_a, case_ids=["h1"],
                              reviewer="bob", review_seconds=10,
                              by="bob")


def test_owner_review_and_member_rehearse():
    op, _, vid_a, _ = _world()
    loop = SelfImproveLoop(op, vid_a, principal_id="alice")
    cid = _frozen(loop)
    op.db.execute(
        "INSERT INTO canary_results(candidate_id,metric,value,n,"
        "created_at) VALUES(?,?,?,?,0)",
        (cid, "accuracy", 0.4, 5))
    op.db.commit()
    loop.review_release(cid, case_ids=["h1"], reviewer="alice",
                        review_seconds=12, by="alice")
    member_loop = SelfImproveLoop(op, vid_a, principal_id="member-a")
    out = member_loop.rehearse_rollback(cid)
    assert out["restored"] is True


def test_operator_local_scope_unchanged():
    op = Operator(":memory:")
    loop = SelfImproveLoop(op)  # vid None: no tenant tables at all
    cid = _frozen(loop)
    op.db.execute(
        "INSERT INTO canary_results(candidate_id,metric,value,n,"
        "created_at) VALUES(?,?,?,?,0)",
        (cid, "accuracy", 0.4, 5))
    op.db.commit()
    loop.review_release(cid, case_ids=["h1"], reviewer="op",
                        review_seconds=5, by="operator")
    with pytest.raises(PermissionDenied):
        loop.review_release(cid, case_ids=["h1"], reviewer="x",
                            review_seconds=5, by="mallory")


def test_unowned_venture_optional_fallback():
    op = Operator(":memory:")
    TenantAccess(op)  # tenant tables exist, venture unowned
    vid = op.create_venture("si-free")
    loop = SelfImproveLoop(op, vid, principal_id=None)
    _frozen(loop)  # optional mode: local fallback preserved


def test_unowned_venture_strict_denies():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("si-strict")
    loop = SelfImproveLoop(op, vid, principal_id=None)
    gid = loop.record_capability("fixture", current=0.2, target=0.9)
    cid = loop.propose(gid, "h")
    loop.lock_eval_contract(cid, "fixture", "accuracy", min_samples=1)
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        loop.freeze_release(cid, development_cases=["d"],
                            heldout_cases=["h"],
                            baseline_version="v1",
                            candidate_version="v2")


def test_intake_writes_foreign_and_missing_denied():
    op, _, vid_a, _ = _world()
    foreign = SelfImproveLoop(op, vid_a, principal_id="mallory")
    with pytest.raises(PermissionDenied):
        foreign.record_capability("c", current=0.1, target=0.9)
    with pytest.raises(PermissionDenied):
        foreign.propose(1, "h")
    anon = SelfImproveLoop(op, vid_a, principal_id=None)
    with pytest.raises(PermissionDenied):
        anon.record_capability("c", current=0.1, target=0.9)
    assert op.db.execute(
        "SELECT COUNT(*) FROM improvement_candidates").fetchone()[0] == 0


def test_member_intake_writes_allowed():
    op, _, vid_a, _ = _world()
    loop = SelfImproveLoop(op, vid_a, principal_id="member-a")
    gid = loop.record_capability("c", current=0.1, target=0.9)
    assert gid is not None
    assert loop.propose(gid, "h")


def test_event_chain_valid():
    op, _, vid_a, _ = _world()
    loop = SelfImproveLoop(op, vid_a, principal_id="alice")
    _frozen(loop)
    assert op.verify_event_chain()["ok"] is True
