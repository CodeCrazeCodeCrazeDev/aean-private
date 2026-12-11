"""Adversarial tenant checks for the label-keyed EntrepreneurEngine."""
from __future__ import annotations

import pytest

from ops.entrepreneur import EntrepreneurEngine
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("entrepreneur:pain", 1),
    ("entrepreneur:score", 1),
    ("entrepreneur:economics", 1),
    ("entrepreneur:cashflow", 1),
    ("data:venture:read", 0),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("ent-a")
    vid_b = op.create_venture("ent-b")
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


def _ee(op, principal="member-a"):
    return EntrepreneurEngine(op, principal_id=principal)


def _score_args():
    return dict(description="d", market_size=0.5, pain_intensity=0.5,
                wtp=0.5, competition=0.5, feasibility=0.5,
                capital_req=0.5, time_to_revenue=0.5, optionality=0.5,
                evidence_quality=0.5, unknowns=["u"])


def _cash_args():
    return dict(cash_on_hand=1000.0, monthly_fixed_cost=100.0,
                price=50.0, new_customers_per_month=2, churn=0.05,
                cac=20.0)


def test_member_full_assessment_flow():
    op, _, _, _ = _world()
    ee = _ee(op)
    pid = ee.record_pain("ent-a", "who", 5.0, 100.0, "voicemail",
                         "lost bookings", 50.0)
    assert pid
    gate = ee.pain_gate("ent-a", record_id=pid)
    assert gate["pass"] is True
    assert ee.score_opportunity("ent-a", **_score_args())["score"]
    econ = ee.unit_economics("ent-a", 10.0, 100.0, 0.8, 3.0, 0.05)
    assert isinstance(econ, dict)
    cf = ee.cashflow_survival("ent-a", **_cash_args())
    assert isinstance(cf, dict)
    burn = ee.burn_check("ent-a", 1000.0)
    assert isinstance(burn, dict)
    assert isinstance(ee.assess_business("ent-a"), dict)
    assert isinstance(ee.tick("ent-a"), dict)


def test_viewer_reads_writes_denied():
    op, _, _, _ = _world()
    ee = _ee(op)
    ee.record_pain("ent-a", "who", 5.0, 100.0, "vm", "lb", 50.0)
    viewer = _ee(op, "viewer-a")
    assert viewer.pain_gate("ent-a")["pass"] is True
    assert isinstance(viewer.burn_check("ent-a", 1000.0), dict)
    assert isinstance(viewer.assess_business("ent-a"), dict)
    with pytest.raises(PermissionDenied):
        viewer.record_pain("ent-a", "w", 1.0, 1.0, "c", "i", 1.0)
    with pytest.raises(PermissionDenied):
        viewer.score_opportunity("ent-a", **_score_args())
    with pytest.raises(PermissionDenied):
        viewer.cashflow_survival("ent-a", **_cash_args())
    with pytest.raises(PermissionDenied):
        viewer.unit_economics("ent-a", 1.0, 2.0, 0.5, 1.0, 0.1)


def test_foreign_and_missing_denied_every_surface():
    op, _, _, _ = _world()
    for principal in ("bob", None, "ghost"):
        ee = _ee(op, principal)
        with pytest.raises(PermissionDenied):
            ee.record_pain("ent-a", "w", 1.0, 1.0, "c", "i", 1.0)
        with pytest.raises(PermissionDenied):
            ee.pain_gate("ent-a")
        with pytest.raises(PermissionDenied):
            ee.score_opportunity("ent-a", **_score_args())
        with pytest.raises(PermissionDenied):
            ee.unit_economics("ent-a", 1.0, 2.0, 0.5, 1.0, 0.1)
        with pytest.raises(PermissionDenied):
            ee.cashflow_survival("ent-a", **_cash_args())
        with pytest.raises(PermissionDenied):
            ee.burn_check("ent-a", 1000.0)
        with pytest.raises(PermissionDenied):
            ee.assess_business("ent-a")
        with pytest.raises(PermissionDenied):
            ee.tick("ent-a")
        with pytest.raises(PermissionDenied):
            ee.commercial_cycle("ent-a")
    assert op.db.execute(
        "SELECT COUNT(*) FROM pain_records").fetchone()[0] == 0


def test_member_cannot_touch_foreign_venture():
    op, _, _, _ = _world()
    ee = _ee(op)
    with pytest.raises(PermissionDenied):
        ee.record_pain("ent-b", "w", 1.0, 1.0, "c", "i", 1.0)
    with pytest.raises(PermissionDenied):
        ee.pain_gate("ent-b")


def test_commercial_cycle_gate_before_isolate():
    op, _, _, _ = _world()
    # member passes the tenant read gate, then _isolate's dedicated
    # single-venture requirement denies on this two-venture database
    with pytest.raises(PermissionError):
        _ee(op).commercial_cycle("ent-a")
    # foreign principal is denied at the tenant gate first
    with pytest.raises(PermissionDenied):
        _ee(op, "bob").commercial_cycle("ent-a")


def test_non_venture_labels_stay_local():
    op, _, _, _ = _world()
    ee = _ee(op, "bob")
    # free-form labels resolving to no venture keep legacy behavior
    pid = ee.record_pain("reply-time", "who", 1.0, 1.0, "c", "i", 1.0)
    assert pid
    assert isinstance(ee.pain_gate("reply-time"), dict)


def test_revoked_member_denied():
    op, access, _, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    ee = _ee(op)
    with pytest.raises(PermissionDenied):
        ee.record_pain("ent-a", "w", 1.0, 1.0, "c", "i", 1.0)
    with pytest.raises(PermissionDenied):
        ee.pain_gate("ent-a")


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    op.create_venture("ent-free")
    ee = EntrepreneurEngine(op)
    ee.record_pain("ent-free", "w", 1.0, 1.0, "c", "i", 1.0)
    assert ee.pain_gate("ent-free")["pass"] is True
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        ee.record_pain("ent-free", "w", 1.0, 1.0, "c", "i", 1.0)
    with pytest.raises(PermissionDenied):
        ee.pain_gate("ent-free")


def test_event_chain_valid():
    op, _, _, _ = _world()
    _ee(op).record_pain("ent-a", "w", 1.0, 1.0, "c", "i", 1.0)
    with pytest.raises(PermissionDenied):
        _ee(op, "bob").record_pain("ent-a", "w", 1.0, 1.0, "c", "i", 1.0)
    assert op.verify_event_chain()["ok"] is True
