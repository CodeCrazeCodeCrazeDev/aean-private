"""selection-closeout-v1 — pilot outcome recording + closeout report."""
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.selection_closeout import closeout_report, record_outcome
from ops.software_selection import SoftwareSelectionService


def _setup():
    op = Operator(":memory:")
    vid = op.create_venture("closeout-fixture")
    op.register_agent("cat", "worker")
    op.register_agent("verifier", "verifier")
    for p in ("software:catalog", "software:selection", "software:review"):
        op.grant(vid, p, 1, "operator")
    return op, SoftwareSelectionService(op), vid


def _case(service, vid, key="k1"):
    return service.open_case(vid, "cust-a", {
        "goal": "cut support cost", "required_capabilities": ["invoicing"],
        "required_integrations": ["shopify"], "preferred_capabilities": [],
        "excluded_vendors": [], "non_goals": [], "budget_minor": 100000,
        "currency": "KES", "billing_period": "month",
        "consent_ref": "consent-1", "consent_status": "active",
        "consent_expires_at": time.time() + 3600,
    }, idempotency_key=key)["case_id"]


def _reviewed(op, service, vid):
    observed = time.time() - 1
    art = op.store_artifact(vid, "src-1", content="docs",
                            excerpt="docs", observed_at=observed,
                            agent_id="cat")
    rep = op.submit_report(vid, "cat", "docs", "reported_by_source",
                           evidence=[art], known_at=time.time())
    op.verify_report(rep, "verifier", "supported")
    op.commit_report(rep)
    service.register_product(vid, {"product_id": "p1", "version": 1,
        "vendor_id": "v1", "name": "P1", "category": "ops",
        "product_type": "saas"})
    for cid, subj in (("c-inv", "capability:invoicing"),
                      ("c-shop", "integration:shopify")):
        service.record_claim(vid, {"claim_id": cid, "product_id": "p1",
            "product_version": 1, "subject": subj, "value": True,
            "asserted_by": "v1", "source_id": "src-1", "report_id": rep,
            "provenance": "reported_by_source",
            "valid_until": time.time() + 3600})
    service.register_offer(vid, {"offer_id": "o1", "product_id": "p1",
        "product_version": 1, "vendor_id": "v1",
        "payment_recipient_id": "v1-pay", "amount_minor": 5000,
        "currency": "KES", "billing_period": "month",
        "effective_from": time.time() - 10, "effective_until": None,
        "resale_rights_status": "not_required_direct_purchase",
        "source_id": "src-1", "report_id": rep})
    case_id = _case(service, vid)
    res = service.compare(case_id, vid, idempotency_key="cmp-1")
    service.review(res["result_id"], case_id, vid, decision="approve",
                   notes="ok", reviewer="operator")
    return case_id, res["result_id"]


def test_outcome_recorded_and_reported():
    op, service, vid = _setup()
    case_id, result_id = _reviewed(op, service, vid)
    out = record_outcome(op, vid, case_id, result_id=result_id,
                         customer_response="accepted_recommendation",
                         delivery_effort_minutes=45,
                         delivery_cash_minor=0, currency="KES",
                         notes="customer accepted", actor="operator")
    assert out["recorded"] and out["payment_executed"] is False
    rep = closeout_report(op, vid, case_id)
    assert rep["customer_response"] == "accepted_recommendation"
    assert rep["review_decision"] == "approve"
    assert rep["recommendation"] == "continue"
    assert rep["total_delivery_effort_minutes"] == 45
    assert rep["commercial_viability_established"] is False
    assert rep["real_customer_outcomes"] == 1


def test_rejected_recommendation_cannot_take_outcome():
    op, service, vid = _setup()
    case_id, result_id = _reviewed(op, service, vid)
    # second case rejected at review -> no customer outcome allowed
    case2 = _case(service, vid, key="k2")
    res2 = service.compare(case2, vid, idempotency_key="cmp-2")
    service.review(res2["result_id"], case2, vid, decision="reject",
                   notes="no", reviewer="operator")
    with pytest.raises(PermissionDenied):
        record_outcome(op, vid, case2, result_id=res2["result_id"],
                       customer_response="no_response", actor="operator")


def test_response_vocabulary_and_guards():
    op, service, vid = _setup()
    case_id, result_id = _reviewed(op, service, vid)
    with pytest.raises(ValueError):
        record_outcome(op, vid, case_id, result_id=result_id,
                       customer_response="maybe", actor="operator")
    with pytest.raises(ValueError):
        record_outcome(op, vid, case_id, result_id=result_id,
                       customer_response="no_response",
                       delivery_effort_minutes=-1, actor="operator")


def test_closeout_report_missing_case_denied():
    op, service, vid = _setup()
    with pytest.raises(PermissionDenied):
        closeout_report(op, vid, "no-such-case")


def _backdate_review(op, days):
    op.db.execute(
        "UPDATE software_selection_reviews SET created_at=? "
        "WHERE created_at=(SELECT MAX(created_at) "
        "FROM software_selection_reviews)",
        (time.time() - days * 86400,))
    op.db.commit()


def test_followups_due_present_and_absent():
    from ops.selection_closeout import followups_due
    op, service, vid = _setup()
    # no cases at all -> nothing due
    assert followups_due(op, vid) == []
    case_id, result_id = _reviewed(op, service, vid)
    # fresh delivery: no checkpoint passed yet
    assert followups_due(op, vid) == []
    # day-14 checkpoint passed, day-30 not yet
    _backdate_review(op, 15)
    due = followups_due(op, vid)
    assert len(due) == 1 and due[0]["case_id"] == case_id
    assert [c["day"] for c in due[0]["due_checkpoints"]] == [14]
    assert due[0]["anchor"] == "review_approved_at"
    # record an outcome now (after the day-14 checkpoint) -> day-14
    # satisfied, day-30 still pending until it passes
    record_outcome(op, vid, case_id, result_id=result_id,
                   customer_response="accepted_recommendation",
                   actor="operator")
    assert followups_due(op, vid) == []
    # the day-30 checkpoint is still open: it only clears when an
    # outcome is recorded at/after it becomes due — evaluate the clock
    # 16 days forward (delivery was 15d ago -> day-30 due in ~15d)
    due = followups_due(op, vid, today=time.time() + 16 * 86400)
    assert [c["day"] for c in due[0]["due_checkpoints"]] == [30]


def test_followup_due_card_in_tick(tmp_path):
    import datetime
    from aean.memory import VentureWorkspace
    from ops import founder_tick
    from ops.ledger_read import load
    today = datetime.date.today().isoformat()
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), "v",
                          business_type="svc")
    ws.add_evidence("prior", "src", today, today, basis="observed")
    view = load(str(tmp_path / "v.jsonl"))
    fups = [{"case_id": "sel-x", "customer_alias": "cust-a",
             "delivered_at": 0.0, "anchor": "review_approved_at",
             "due_checkpoints": [{"day": 14, "due_at": 1.0}],
             "next_due_day": 14}]
    out = founder_tick.tick({"ledger": view, "registry": [],
                             "selection_followups": fups})
    card = [c for c in out["cards"] if c["kind"] == "followup_due"]
    assert len(card) == 1 and card[0]["priority"] == 1
    assert card[0]["cases"] == ["sel-x"]
    assert "day-14" in card[0]["detail"]
    # absent/empty -> no card
    out2 = founder_tick.tick({"ledger": view, "registry": [],
                              "selection_followups": []})
    assert not [c for c in out2["cards"]
                if c["kind"] == "followup_due"]
