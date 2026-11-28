"""manual-outcome-v1: Stage-2 record layer — consent, manual
delivery, measured outcome, reopen. Records only; nothing here
contacts anyone, spends, or verifies an outcome by itself."""
import json

import pytest

from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.work_orders import WorkOrderRegistry


def _world():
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
    wo = WorkOrderRegistry(packages=pkgs)
    o = wo.quote("callback-plan-v1", customer="cust-alias-1",
                 goal="g", acceptance_criteria="a",
                 approved_budget=0, deadline="d",
                 idempotency_key="k1")["work_order"]
    return pkgs, wo, o


def _to_executing(wo, wid):
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="consent-rec-1")
    wo.transition(wid, "executing", kernel_receipt_id=1)


def _to_accepted(wo, wid):
    _to_executing(wo, wid)
    wo.transition(wid, "review")
    wo.transition(wid, "accepted",
                  acceptance={"by": "cust-alias-1"})


GOOD_OUTCOME = {"metric": "verified_callback_plan",
                "baseline": "no plan", "realized": "one reviewed plan",
                "observed_at": "2026-11-12",
                "evidence_ids": ["photo-1", "email-2"],
                "verification_status": "verified_observed"}


def test_consent_record_requires_fields_and_known_wo():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    with pytest.raises(KeyError):
        mo.record_consent("wo-nope", customer="c", scope="s",
                          method="m")
    with pytest.raises(ValueError):
        mo.record_consent(wid, customer=" ", scope="s", method="m")
    rec = mo.record_consent(wid, customer="cust-alias-1",
                            scope="delivery of callback plan",
                            method="signed form",
                            evidence_ref="consent-scan-1")
    assert rec["kind"] == "consent" and rec["customer"] == \
        "cust-alias-1"


def test_delivery_requires_executing_or_review_state():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    with pytest.raises(ValueError):
        mo.record_delivery(wid, delivered_by="operator",
                           artifact_ref="plan.pdf")
    _to_executing(wo, wid)
    rec = mo.record_delivery(wid, delivered_by="operator",
                             artifact_ref="plan-v1.pdf",
                             owner_minutes=45.0, cost=0.0,
                             notes="hand-delivered")
    assert rec["kind"] == "delivery" and rec["owner_minutes"] == 45.0


def test_outcome_produces_settlement_compatible_dict():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    _to_accepted(wo, wid)
    rec = mo.record_outcome(wid, **GOOD_OUTCOME,
                            owner_minutes=45.0, complaints=0,
                            delayed={"day7_checkin": "pending"})
    out = rec["outcome"]
    assert out["package_id"] == "callback-plan-v1"   # pulled from wo
    assert out["verification_status"] == "verified_observed"
    assert rec["settlement_ready"] is True
    assert mo.latest_outcome(wid)["metric"] == \
        "verified_callback_plan"
    # unverified outcome is recorded but NOT settlement-ready
    rec2 = mo.record_outcome(
        wid, metric="m", baseline="b", realized="r",
        observed_at="2026-11-12", evidence_ids=["e1"],
        verification_status="proxy")
    assert rec2["settlement_ready"] is False


def test_outcome_rejects_negative_owner_minutes():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    _to_accepted(wo, wid)
    with pytest.raises(ValueError):
        mo.record_outcome(wid, **GOOD_OUTCOME, owner_minutes=-5.0)


def test_outcome_requires_evidence_references():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    with pytest.raises(ValueError):
        mo.record_outcome(wid, metric="m", baseline="b",
                          realized="r", observed_at="d",
                          evidence_ids=[])


def test_reopen_transitions_accepted_wo_back_to_review():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    _to_accepted(wo, wid)
    rec = mo.request_reopen(wid, reason="customer disputes scope")
    assert rec["transitioned"] == "disputed->review"
    assert wo.get(wid)["state"] == "review"


def test_reopen_on_settled_is_recorded_not_executed():
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(work_orders=wo)
    wid = o["work_order_id"]
    _to_accepted(wo, wid)
    wo.transition(wid, "settlement_candidate", outcome={
        "package_id": "callback-plan-v1", "metric": "m",
        "baseline": "b", "realized": "r", "observed_at": "d",
        "evidence_ids": ["e"],
        "verification_status": "verified_observed"})
    wo.transition(wid, "settled", settlement_ref="auth-1")
    rec = mo.request_reopen(wid, reason="post-settlement complaint")
    assert rec["transitioned"] is None
    assert wo.get(wid)["state"] == "settled"   # untouched


def test_records_are_operator_only_and_persist(tmp_path):
    path = str(tmp_path / "mo.json")
    pkgs, wo, o = _world()
    mo = ManualOutcomeStore(path, work_orders=wo)
    wid = o["work_order_id"]
    mo.record_consent(wid, customer="c", scope="s", method="m")
    with pytest.raises(PermissionError):
        mo.record_consent(wid, customer="c", scope="s",
                          method="m", by="agent-1")
    mo.save()
    mo2 = ManualOutcomeStore.load(path, work_orders=wo)
    kinds = [r["kind"] for r in mo2.list(wid)]
    assert kinds == ["consent"]
