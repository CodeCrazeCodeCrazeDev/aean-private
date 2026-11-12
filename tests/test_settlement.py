"""settlement-v1: typed settlement instructions — recommendation
records only, payment_executed False by construction."""
import json

import pytest

from ops.package_registry import PackageRegistry
from ops.settlement import SettlementLedger
from ops.work_orders import WorkOrderRegistry


def _world():
    pkgs = PackageRegistry()
    pkg = {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 500, "authorized_budget": 50, "currency": "KES",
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
    wo = WorkOrderRegistry(packages=pkgs)
    return pkgs, wo


def _to_candidate(wo):
    wid = wo.quote("callback-plan-v1", customer="c", goal="g",
                   acceptance_criteria="a", approved_budget=0,
                   deadline="d", idempotency_key="k1"
                   )["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c")
    wo.transition(wid, "executing", kernel_receipt_id=1)
    wo.transition(wid, "review")
    wo.transition(wid, "accepted", acceptance={"by": "c"})
    wo.transition(wid, "settlement_candidate", outcome={
        "package_id": "callback-plan-v1", "metric": "m",
        "baseline": "b", "realized": "r", "observed_at": "d",
        "evidence_ids": ["e"],
        "verification_status": "verified_observed"})
    return wid


def test_recommend_requires_settleable_state():
    pkgs, wo = _world()
    led = SettlementLedger(work_orders=wo)
    wid = wo.quote("callback-plan-v1", customer="c", goal="g",
                   acceptance_criteria="a", approved_budget=0,
                   deadline="d", idempotency_key="k2"
                   )["work_order"]["work_order_id"]
    with pytest.raises(ValueError):
        led.recommend(wid, amount=500, currency="KES",
                      payee_alias="alias-1")


def test_recommend_records_instruction_never_payment():
    pkgs, wo = _world()
    led = SettlementLedger(work_orders=wo)
    wid = _to_candidate(wo)
    rec = led.recommend(wid, amount=500.0, currency="KES",
                        payee_alias="payee-alias-1",
                        rail="manual_offline",
                        basis="stage2-outcome-1")
    assert rec["payment_executed"] is False
    assert rec["amount"] == 500.0 and rec["rail"] == "manual_offline"
    assert rec["wo_state_at_issue"] == "settlement_candidate"
    # one recommendation per work order
    with pytest.raises(ValueError):
        led.recommend(wid, amount=1, currency="KES",
                      payee_alias="x")


def test_recommend_validates_fields():
    pkgs, wo = _world()
    led = SettlementLedger(work_orders=wo)
    wid = _to_candidate(wo)
    for kw in ({"amount": -1}, {"amount": float("nan")},
               {"currency": " "}, {"payee_alias": ""},
               {"rail": "crypto"}):
        base = {"amount": 1, "currency": "KES",
                "payee_alias": "a"}
        base.update(kw)
        with pytest.raises(ValueError):
            led.recommend(wid, **base)


def test_unverified_outcome_blocks_settlement():
    pkgs, wo = _world()
    led = SettlementLedger(work_orders=wo)
    wid = _to_candidate(wo)
    # outcome downgraded post-hoc — the ledger's own gate must catch
    # what the state machine already refused to store
    wo._orders[wid]["outcome"]["verification_status"] = "proxy"
    with pytest.raises(ValueError, match="verified_observed"):
        led.recommend(wid, amount=1, currency="KES",
                      payee_alias="a")


def test_settlement_persistence_roundtrip(tmp_path):
    path = str(tmp_path / "settlements.json")
    pkgs, wo = _world()
    led = SettlementLedger(path, work_orders=wo)
    wid = _to_candidate(wo)
    led.recommend(wid, amount=500, currency="KES",
                  payee_alias="a")
    led.save()
    led2 = SettlementLedger.load(path, work_orders=wo)
    recs = led2.list(wid)
    assert len(recs) == 1 and recs[0]["payment_executed"] is False
