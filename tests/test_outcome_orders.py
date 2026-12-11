import time
import json

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.outcome_orders import OutcomeOrderService


def package(venture_id):
    return {
        "package_id": "manual-callback-plan", "version": 1,
        "expert_id": "expert-1", "venture_id": str(venture_id),
        "title": "Reviewed manual callback plan",
        "promised_outcome": "One reviewed callback plan",
        "metric": "reviewed_callback_plan", "baseline": "no reviewed plan",
        "target": "one accepted plan", "deadline": "two business days",
        "procedure": "Prioritize owned missed-call records for manual review",
        "stop_rule": "stop on consent withdrawal or evidence conflict",
        "refund_rule": "refund if the accepted deliverable is absent",
        "data_policy": "venture isolated and delete on withdrawal",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["read_owned_call_log"],
        "required_evidence_subjects": ["authorized budget", "delivery capacity"],
        "consent_required": True,
    }


def claim(claim_id, subject, value, *, supersedes=(), source_owner="customer-1"):
    now = time.time()
    return {"claim_id": claim_id, "subject": subject, "value": value,
            "units": "units", "currency": None, "period": None,
            "source_id": f"source-{claim_id}", "source_owner": source_owner,
            "event_time": now - 1, "retrieval_time": now,
            "provenance": "reported_by_source",
            "verification_status": "verified", "uncertainty": 0,
            "valid_until": now + 3600, "supersedes": list(supersedes)}


def record_claim(op, service, venture_id, value):
    artifact_id = op.store_artifact(
        venture_id, value["source_id"], content=json.dumps(value, sort_keys=True),
        excerpt=f"{value['subject']}={value['value']}",
        observed_at=value["event_time"], agent_id="collector")
    report_id = op.submit_report(
        venture_id, "collector", f"{value['subject']}={value['value']}",
        value["provenance"], evidence=[artifact_id],
        known_at=value["retrieval_time"])
    op.verify_report(report_id, "verifier", "supported")
    op.commit_report(report_id)
    value = dict(value, report_id=report_id)
    return service.record_claim(venture_id, value)


def setup_service(path=":memory:"):
    op = Operator(path)
    venture_id = op.create_venture("callback-fixture")
    op.register_agent("collector", "worker")
    op.register_agent("verifier", "verifier")
    for permission in ("marketplace:publish", "marketplace:order",
                       "order:authorize", "order:execute", "order:deliver",
                       "order:review", "order:outcome", "order:settle",
                       "order:finalize", "order:cancel", "order:dispute",
                       "order:refund", "order:delete", "evidence:delete"):
        op.grant(venture_id, permission, 1, "operator")
    service = OutcomeOrderService(op)
    service.publish_package(venture_id, package(venture_id))
    record_claim(op, service, venture_id,
                 claim("budget-1", "authorized budget", 0))
    record_claim(op, service, venture_id,
                 claim("capacity-1", "delivery capacity", 2))
    return op, service, venture_id


def create_order(service, venture_id, key="order-key"):
    return service.create_order(
        venture_id, "manual-callback-plan", 1, "customer-1",
        {"goal": "produce a reviewed callback plan",
         "acceptance_criteria": "operator verifies every row against owned records",
         "deadline": "2026-11-20", "consent_ref": "consent-1",
         "consent_status": "active", "authorized_budget": 0,
         "currency": "KES"}, idempotency_key=key)


def test_late_correction_pauses_then_reauthorizes_and_replays():
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    first = service.authorize_order(order_id, venture_id)
    service.start_order(order_id, venture_id)

    correction = record_claim(
        op, service, venture_id,
        claim("capacity-2", "delivery capacity", 4,
              supersedes=["capacity-1"]))
    assert correction["paused_orders"] == [order_id]
    paused = service.replay_order(order_id, venture_id)
    assert paused["current_status"] == "paused_evidence_change"
    assert paused["correction_pauses"][0]["data"] == {
        "replacement_claim_id": "capacity-2",
        "superseded_claim_id": "capacity-1"}
    assert op.db.execute("SELECT status FROM tasks WHERE id=?",
                         (first["task_id"],)).fetchone()["status"] == "cancelled"

    second = service.authorize_order(
        order_id, venture_id,
        review_notes="reviewed capacity-v2 and revised the delivery plan")
    assert second["task_id"] != first["task_id"]
    service.start_order(order_id, venture_id)
    receipt = service.record_delivery(
        order_id, venture_id, {"artifact": "callback-plan-v2"},
        artifact_hash="sha256:plan-v2", idempotency_key="delivery-1")
    accepted = service.review_delivery(
        order_id, venture_id, reviewer="operator", decision="accept",
        receipt_id=receipt["receipt_id"], evidence_ids=["capacity-2"],
        notes="capacity correction checked against the revised plan")
    assert accepted["status"] == "accepted"

    record_claim(op, service, venture_id,
                 claim("outcome-claim", "delivery result", 1))
    outcome = service.record_outcome(
        order_id, venture_id, metric="reviewed_callback_plan",
        baseline=0, realized=1, observed_at=time.time(),
        evidence_ids=["outcome-claim"],
        verification_status="verified_observed")
    settlement = service.propose_settlement(
        order_id, venture_id, outcome["outcome_id"], amount=0)
    assert settlement["status"] == "settlement_candidate"
    assert settlement["payment_executed"] is False
    assert service.propose_settlement(
        order_id, venture_id, outcome["outcome_id"], amount=0)["replayed"] is True

    replay = service.replay_order(order_id, venture_id)
    assert replay["event_chain_valid"]
    assert replay["current_status"] == "settlement_candidate"
    assert [t["to_status"] for t in replay["transitions"]] == [
        "quoted", "authorized", "executing", "paused_evidence_change",
        "authorized", "executing", "review", "accepted",
        "settlement_candidate"]
    assert replay["operator_reviews"][0]["decision"] == "evidence_reauthorized"
    assert replay["operator_reviews"][0]["notes"] == \
        "reviewed capacity-v2 and revised the delivery plan"
    assert replay["operator_reviews"][1]["notes"] == \
        "capacity correction checked against the revised plan"
    assert any(d["claim_id"] == "capacity-2" and
               d["decision_kind"] == "acceptance" for d in replay["dependencies"])

def test_conflict_blocks_order_and_cross_venture_access():
    op, service, venture_id = setup_service()
    record_claim(op, service, venture_id,
                 claim("capacity-conflict", "delivery capacity", 9))
    with pytest.raises(ValueError, match="delivery capacity=conflict"):
        create_order(service, venture_id)
    other = op.create_venture("other")
    with pytest.raises(PermissionDenied):
        service.replay_order("missing", other)


def test_order_and_delivery_idempotency():
    _, service, venture_id = setup_service()
    first = create_order(service, venture_id)
    assert create_order(service, venture_id)["order_id"] == first["order_id"]
    service.authorize_order(first["order_id"], venture_id)
    service.start_order(first["order_id"], venture_id)
    receipt = service.record_delivery(
        first["order_id"], venture_id, {"artifact": "plan"},
        artifact_hash="sha256:plan", idempotency_key="delivery")
    replayed = service.record_delivery(
        first["order_id"], venture_id, {"artifact": "plan"},
        artifact_hash="sha256:plan", idempotency_key="delivery")
    assert replayed["receipt_id"] == receipt["receipt_id"]
    assert replayed["replayed"] is True


def test_correction_requires_same_source_authority():
    op, service, venture_id = setup_service()
    with pytest.raises(PermissionDenied, match="lacks authority"):
        record_claim(
            op, service, venture_id,
            claim("capacity-bad", "delivery capacity", 4,
                  supersedes=["capacity-1"], source_owner="stranger"))


def test_verified_label_without_committed_report_is_rejected():
    _, service, venture_id = setup_service()
    unbound = claim("unbound", "delivery capacity", 3)
    unbound["report_id"] = 999
    with pytest.raises(PermissionDenied, match="committed kernel report"):
        service.record_claim(venture_id, unbound)


def test_report_source_change_blocks_new_order():
    op, service, venture_id = setup_service()
    report_id = op.db.execute(
        "SELECT report_id FROM outcome_claims WHERE claim_id='capacity-1'").fetchone()[0]
    artifact_id = json.loads(op.db.execute(
        "SELECT evidence FROM reports WHERE id=?", (report_id,)).fetchone()[0])[0]
    with op._tx("fixture_source_removed", "artifact", artifact_id, "operator"):
        op.db.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
    with pytest.raises(ValueError, match="delivery capacity=stale"):
        create_order(service, venture_id)


def test_customer_consent_withdrawal_cancels_active_task():
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    authorized = service.authorize_order(order_id, venture_id)
    service.start_order(order_id, venture_id)
    result = service.withdraw_consent(
        order_id, venture_id, consent_ref="consent-1", actor="customer-1")
    assert result["status"] == "cancelled"
    assert op.db.execute("SELECT status FROM tasks WHERE id=?",
                         (authorized["task_id"],)).fetchone()[0] == "cancelled"
    replay = service.replay_order(order_id, venture_id)
    assert replay["transitions"][-1]["reason"] == "customer_consent_withdrawn"


def _accepted_order(op, service, venture_id, key="complete-key"):
    order_id = create_order(service, venture_id, key=key)["order_id"]
    service.authorize_order(order_id, venture_id)
    service.start_order(order_id, venture_id)
    receipt = service.record_delivery(
        order_id, venture_id, {"artifact": "reviewed-plan"},
        artifact_hash="sha256:reviewed-plan", idempotency_key="delivery-" + key)
    service.review_delivery(
        order_id, venture_id, reviewer="operator", decision="accept",
        receipt_id=receipt["receipt_id"], evidence_ids=["capacity-1"],
        notes="accepted against the explicit package criteria")
    record_claim(op, service, venture_id,
                 claim("outcome-" + key, "delivery result", 1))
    outcome = service.record_outcome(
        order_id, venture_id, metric="reviewed_callback_plan",
        baseline=0, realized=1, observed_at=time.time(),
        evidence_ids=["outcome-" + key],
        verification_status="verified_observed")
    return order_id, outcome["outcome_id"]


def test_expired_consent_is_rejected_before_order_creation():
    _, service, venture_id = setup_service()
    with pytest.raises(PermissionDenied, match="expired"):
        service.create_order(
            venture_id, "manual-callback-plan", 1, "customer-1",
            {"goal": "review plan", "acceptance_criteria": "review every row",
             "deadline": "2026-11-20", "consent_ref": "expired-consent",
             "consent_status": "active", "consent_expires_at": time.time() - 1,
             "authorized_budget": 0, "currency": "KES"},
            idempotency_key="expired-order")


def test_cancel_is_idempotent_and_stops_task():
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    task_id = service.authorize_order(order_id, venture_id)["task_id"]
    first = service.cancel_order(
        order_id, venture_id, reason="customer no longer needs the plan",
        idempotency_key="cancel-1")
    second = service.cancel_order(
        order_id, venture_id, reason="customer no longer needs the plan",
        idempotency_key="cancel-1")
    assert first["replayed"] is False and second["replayed"] is True
    assert op.db.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0] \
        == "cancelled"


def test_deleted_evidence_invalidates_active_order_and_blocks_reauthorization():
    _, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    service.authorize_order(order_id, venture_id)
    service.start_order(order_id, venture_id)
    deleted = service.delete_claim(
        venture_id, "capacity-1", deletion_ref="customer-delete-1")
    assert deleted["affected_orders"] == [order_id]
    assert service.replay_order(order_id, venture_id)["current_status"] == \
        "paused_evidence_change"
    with pytest.raises(ValueError, match="delivery capacity=unresolved"):
        service.authorize_order(
            order_id, venture_id, review_notes="claim was deleted")


def test_dispute_resolution_and_refund_are_idempotent():
    op, service, venture_id = setup_service()
    order_id, outcome_id = _accepted_order(op, service, venture_id)
    settlement = service.propose_settlement(
        order_id, venture_id, outcome_id, amount=0)
    finalized = service.finalize_settlement(
        order_id, venture_id, settlement_id=settlement["settlement_id"],
        authorization_ref="zero-value-approval", idempotency_key="final-1")
    replayed = service.finalize_settlement(
        order_id, venture_id, settlement_id=settlement["settlement_id"],
        authorization_ref="zero-value-approval", idempotency_key="final-1")
    assert finalized["status"] == "settled" and replayed["replayed"] is True
    dispute = service.open_dispute(
        order_id, venture_id, reason="late correction requires review",
        idempotency_key="dispute-1")
    service.resolve_dispute(
        dispute["dispute_id"], order_id, venture_id,
        resolution="zero-value order cancelled after review", decision="cancel")
    refund = service.record_refund(
        order_id, venture_id, amount=0, reason="package refund rule applied",
        authorization_ref="refund-approval-1", idempotency_key="refund-1")
    retry = service.record_refund(
        order_id, venture_id, amount=0, reason="package refund rule applied",
        authorization_ref="refund-approval-1", idempotency_key="refund-1")
    assert refund["status"] == "refunded" and retry["replayed"] is True
    assert service.replay_order(order_id, venture_id)["current_status"] == "refunded"


def test_order_data_deletion_redacts_payloads_but_keeps_hash_tombstone():
    _, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    result = service.delete_order_data(
        order_id, venture_id, deletion_ref="customer-erasure-1")
    retry = service.delete_order_data(
        order_id, venture_id, deletion_ref="customer-erasure-1")
    replay = service.replay_order(order_id, venture_id)
    assert result["recoverable"] is False and retry["replayed"] is True
    assert replay["current_status"] == "deleted"
    assert replay["contract"]["deleted"] is True
    assert replay["consent"]["status"] == "deleted"
    assert replay["event_chain_valid"]


def test_operator_screen_contains_required_decision_context():
    from ops.outcome_order_screen import build_order_screen, render_order_markdown

    _, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    service.authorize_order(order_id, venture_id)
    screen = build_order_screen(service, order_id, venture_id)
    rendered = render_order_markdown(screen)
    assert screen["contract"] and screen["evidence"] and screen["task"]
    assert screen["budget"] == {"cap": 0.0, "currency": "KES"}
    assert "Evidence and corrections" in rendered
    assert "Acceptance decision" in rendered


def test_outcome_rejected_without_delivery_and_on_terminal_orders():
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    # quoted: no delivery exists to measure
    with pytest.raises(ValueError, match="no delivery"):
        service.record_outcome(
            order_id, venture_id, metric="reviewed_callback_plan",
            baseline=0, realized=1, observed_at=time.time(),
            evidence_ids=["capacity-1"],
            verification_status="verified_observed")
    # cancelled: terminal, nothing delivered
    service.cancel_order(order_id, venture_id, reason="customer withdrew",
                         idempotency_key="cancel-x")
    with pytest.raises(ValueError, match="no delivery"):
        service.record_outcome(
            order_id, venture_id, metric="reviewed_callback_plan",
            baseline=0, realized=1, observed_at=time.time(),
            evidence_ids=["capacity-1"],
            verification_status="verified_observed")
    # deleted: tombstoned contract must not crash on customer_id
    service.delete_order_data(order_id, venture_id,
                              deletion_ref="customer-erasure-2")
    with pytest.raises(ValueError, match="no delivery"):
        service.record_outcome(
            order_id, venture_id, metric="reviewed_callback_plan",
            baseline=0, realized=1, observed_at=time.time(),
            evidence_ids=["capacity-1"],
            verification_status="verified_observed")
    assert service.replay_order(order_id, venture_id)["outcomes"] == []


def test_consent_withdrawal_keeps_terminal_status():
    op, service, venture_id = setup_service()
    order_id, outcome_id = _accepted_order(op, service, venture_id)
    settlement = service.propose_settlement(
        order_id, venture_id, outcome_id, amount=0)
    service.finalize_settlement(
        order_id, venture_id, settlement_id=settlement["settlement_id"],
        authorization_ref="zero-value-approval",
        idempotency_key="final-w")
    service.record_refund(
        order_id, venture_id, amount=0, reason="package refund rule",
        authorization_ref="ref-approval", idempotency_key="refund-w")
    result = service.withdraw_consent(
        order_id, venture_id, consent_ref="consent-1", actor="customer-1")
    # withdrawal recorded; refunded terminality is NOT overwritten
    assert result["status"] == "refunded"
    replay = service.replay_order(order_id, venture_id)
    assert replay["current_status"] == "refunded"
    assert replay["consent"]["status"] == "withdrawn"
    assert replay["transitions"][-1]["reason"] == "customer_consent_withdrawn"


def test_consent_withdrawal_on_deleted_order_is_clean_error():
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    service.delete_order_data(order_id, venture_id,
                              deletion_ref="customer-erasure-3")
    with pytest.raises(ValueError, match="deleted"):
        service.withdraw_consent(order_id, venture_id, consent_ref="deleted",
                                 actor="operator")


def test_cancel_refuses_when_status_raced(monkeypatch):
    """A status flip between the order read and the status UPDATE must
    be refused by the conditional transition itself — the cancel can
    never land on a row that already moved."""
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    service.authorize_order(order_id, venture_id)
    real_order = service._order

    def stale(oid, vid):
        row = dict(real_order(oid, vid))
        row["status"] = "executing"   # raced read — real is 'authorized'
        return row
    monkeypatch.setattr(service, "_order", stale)
    with pytest.raises(ValueError, match="concurrently"):
        service.cancel_order(order_id, venture_id, reason="r",
                             idempotency_key="k-race")
    assert real_order(order_id, venture_id)["status"] == "authorized"


def test_withdraw_consent_refuses_stale_status(monkeypatch):
    """The consent-withdrawal transition carries the same conditional
    guard — a raced status read can never retarget a moved order."""
    op, service, venture_id = setup_service()
    order_id = create_order(service, venture_id)["order_id"]
    service.authorize_order(order_id, venture_id)
    real_order = service._order

    def stale(oid, vid):
        row = dict(real_order(oid, vid))
        row["status"] = "review"   # raced read — real is 'authorized'
        return row
    monkeypatch.setattr(service, "_order", stale)
    with pytest.raises(ValueError, match="concurrently"):
        service.withdraw_consent(
            order_id, venture_id, consent_ref="consent-1",
            actor="customer-1")
    row = real_order(order_id, venture_id)
    assert row["status"] == "authorized"
    assert row["consent_status"] == "active"
