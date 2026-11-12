"""authorization-v1: operator authorization receipts — issue/verify/
revoke/expiry, and the work-order executing gate accepting either a
tool receipt or an authorization receipt."""
import time

import pytest

from ops import Operator
from ops.authorization import AuthorizationLedger
from ops.package_registry import PackageRegistry
from ops.work_orders import WorkOrderRegistry


def _world():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    op.register_agent("a", "worker")
    auth = AuthorizationLedger(op)
    pkgs = PackageRegistry()
    pkg = {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["x"],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }
    ev = {"authorized budget": {"a": "The authorized budget is KES 0."},
          "delivery capacity": {"a": "The delivery capacity is 2."}}
    pkgs.register(pkg)
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified", {"evidence_by_subject": ev}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    wo = WorkOrderRegistry(packages=pkgs, op=op, auth=auth)
    o = wo.quote("callback-plan-v1", customer="c", goal="g",
                 acceptance_criteria="a", approved_budget=0,
                 deadline="d", idempotency_key="k1",
                 venture_id=vid)["work_order"]
    return op, vid, auth, wo, o


def _to_authorized(wo, wid):
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c-1")


def test_issue_verify_revoke():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    auth = AuthorizationLedger(op)
    r = auth.issue(vid, "work_order.execute",
                   {"package": "callback-plan-v1"})
    assert auth.verify(r["id"], venture_id=vid,
                       action_class="work_order.execute")["valid"]
    assert not auth.verify(r["id"], venture_id=vid + 9)["valid"]
    assert not auth.verify(r["id"], venture_id=vid,
                           action_class="other")["valid"]
    auth.revoke(r["id"])
    v = auth.verify(r["id"])
    assert not v["valid"] and v["reason"] == "status_revoked"
    with pytest.raises(PermissionError):
        auth.issue(vid, "x", by="agent-1")


def test_expired_authorization_fails():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    auth = AuthorizationLedger(op)
    r = auth.issue(vid, "x", expires_at=time.time() + 0.01)
    time.sleep(0.02)
    assert auth.verify(r["id"])["reason"] == "expired"


def test_wo_executes_on_authorization_receipt():
    op, vid, auth, wo, o = _world()
    wid = o["work_order_id"]
    _to_authorized(wo, wid)
    rid = auth.issue(vid, "work_order.execute",
                     {"work_order": wid})["id"]
    wo.transition(wid, "executing", authorization_id=rid)
    e = wo.get(wid)
    assert e["state"] == "executing"
    assert e["authorization_id"] == rid
    assert e["receipt_verified"] is True


def test_wo_rejects_invalid_or_unbound_authorization():
    op, vid, auth, wo, o = _world()
    wid = o["work_order_id"]
    _to_authorized(wo, wid)
    # revoked receipt cannot authorize execution
    rid = auth.issue(vid, "work_order.execute")["id"]
    auth.revoke(rid)
    with pytest.raises(ValueError):
        wo.transition(wid, "executing", authorization_id=rid)
    # unknown id
    with pytest.raises(ValueError):
        wo.transition(wid, "executing", authorization_id=424242)
    # venture mismatch: wo names vid, auth issued to another venture
    vid2 = op.create_venture("other")
    rid2 = auth.issue(vid2, "work_order.execute")["id"]
    with pytest.raises(ValueError):
        wo.transition(wid, "executing", authorization_id=rid2)
    # no ledger bound at all
    wo2 = WorkOrderRegistry(packages=wo.packages, op=op)
    wid2 = wo2.quote("callback-plan-v1", customer="c", goal="g",
                     acceptance_criteria="a", approved_budget=0,
                     deadline="d", idempotency_key="k2",
                     venture_id=vid)["work_order"]["work_order_id"]
    wo2.transition(wid2, "awaiting_consent")
    wo2.transition(wid2, "authorized", consent_ref="c")
    with pytest.raises(ValueError):
        wo2.transition(wid2, "executing", authorization_id=rid)
