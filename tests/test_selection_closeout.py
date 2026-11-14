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
