"""Entitlement, subscription, license and provisioning lifecycle checks."""
from __future__ import annotations

import hashlib
import json
import time

import pytest

from ops.authorization import AuthorizationLedger
from ops.entitlements import EntitlementService
from ops.kernel import Operator, PermissionDenied
from ops.outcome_orders import OutcomeOrderService


class Clock:
    def __init__(self, value=1000.0):
        self.value = value

    def __call__(self):
        return self.value


def package(venture_id):
    return {
        "package_id": "software-access", "version": 1,
        "expert_id": "expert-1", "venture_id": str(venture_id),
        "title": "Synthetic reviewed software access",
        "promised_outcome": "One reviewed access record",
        "metric": "reviewed_access", "baseline": "none", "target": "one",
        "deadline": "two days", "procedure": "operator review",
        "stop_rule": "stop on consent withdrawal",
        "refund_rule": "no payment in fixture",
        "data_policy": "synthetic and venture isolated", "price": 0,
        "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["software_access"],
        "required_evidence_subjects": ["authorized budget"],
        "consent_required": True,
    }


def setup():
    op = Operator(":memory:")
    venture = op.create_venture("entitlement-fixture")
    op.register_agent("collector", "worker")
    op.register_agent("verifier", "verifier")
    permissions = (
        "marketplace:publish", "marketplace:order", "order:authorize",
        "order:execute", "order:cancel", "entitlement:create",
        "entitlement:authorize", "entitlement:provision",
        "entitlement:record", "entitlement:suspend", "entitlement:revoke",
        "entitlement:renew", "entitlement:expire",
    )
    for permission in permissions:
        op.grant(venture, permission, 1, "operator")
    orders = OutcomeOrderService(op)
    orders.publish_package(venture, package(venture))
    observed = time.time()
    claim = {
        "claim_id": "budget-1", "subject": "authorized budget", "value": 0,
        "units": "KES", "currency": "KES", "period": "experiment",
        "source_id": "synthetic-budget-source", "source_owner": "customer-1",
        "event_time": observed - 1, "retrieval_time": observed,
        "provenance": "reported_by_source",
        "verification_status": "verified", "uncertainty": 0,
        "valid_until": observed + 3600, "supersedes": [],
    }
    artifact = op.store_artifact(
        venture, claim["source_id"], content=json.dumps(claim, sort_keys=True),
        excerpt="authorized budget=0 KES", observed_at=claim["event_time"],
        agent_id="collector")
    report = op.submit_report(
        venture, "collector", "authorized budget=0 KES",
        "reported_by_source", evidence=[artifact],
        known_at=claim["retrieval_time"])
    op.verify_report(report, "verifier", "supported")
    op.commit_report(report)
    orders.record_claim(venture, dict(claim, report_id=report))
    created = orders.create_order(
        venture, "software-access", 1, "customer-1",
        {"goal": "record bounded software access",
         "acceptance_criteria": "provider receipt reviewed",
         "deadline": "2026-11-30", "consent_ref": "consent-1",
         "consent_status": "active", "authorized_budget": 0,
         "currency": "KES"}, idempotency_key="order-1")
    order_id = created["order_id"]
    orders.authorize_order(order_id, venture)
    auth = AuthorizationLedger(op)
    clock = Clock()
    entitlements = EntitlementService(op, auth, clock=clock)
    return op, orders, auth, entitlements, venture, order_id, clock


def terms(*, subscription=True):
    result = {
        "product_type": "saas", "provider_id": "synthetic-provider",
        "license_type": "named-seat",
        "license_terms_hash": hashlib.sha256(b"fixture terms").hexdigest(),
        "billing_period": "monthly" if subscription else "none",
        "starts_at": 900.0, "ends_at": 2000.0,
        "seats": 2, "scope": {"workspace": "fixture"},
        "organization_id": "buyer-org", "auto_renew": False,
    }
    result["renewal_at"] = 1500.0 if subscription else None
    return result


def scope(entitlement_id, order_id, **extra):
    return {"entitlement_id": entitlement_id, "order_id": order_id,
            "customer_id": "customer-1", **extra}


def issue(auth, venture, action, entitlement_id, order_id, **extra):
    return auth.issue(
        venture, action, scope(entitlement_id, order_id, **extra),
        expires_at=time.time() + 3600)["id"]


def activate(subscription=True):
    op, orders, auth, service, venture, order_id, clock = setup()
    created = service.create(
        order_id, venture, terms(subscription=subscription),
        idempotency_key="ent-create")
    entitlement_id = created["entitlement"]["entitlement_id"]
    authorization_id = issue(
        auth, venture, "granting_software_permissions",
        entitlement_id, order_id)
    service.authorize(
        entitlement_id, venture, authorization_id=authorization_id,
        idempotency_key="ent-auth")
    orders.start_order(order_id, venture)
    service.begin_provisioning(
        entitlement_id, venture, idempotency_key="ent-provision")
    service.record_provider_receipt(
        entitlement_id, venture, outcome="granted",
        provider_reference_hash="a" * 64, artifact_hash="sha256:fixture",
        observed_at=clock(), verification_status="verified_provider_receipt",
        license_reference_hash="b" * 64, idempotency_key="receipt-grant")
    return op, orders, auth, service, venture, order_id, entitlement_id, clock


def test_create_is_idempotent_and_does_not_provision():
    _, _, _, service, venture, order_id, _ = setup()
    first = service.create(
        order_id, venture, terms(), idempotency_key="same-create")
    second = service.create(
        order_id, venture, terms(), idempotency_key="same-create")
    assert first["replayed"] is False and second["replayed"] is True
    assert first["entitlement"]["entitlement_id"] == \
        second["entitlement"]["entitlement_id"]
    assert first["entitlement"]["status"] == "pending_authorization"
    assert first["entitlement"]["external_provisioning_executed_by_aean"] is False
    changed = terms()
    changed["seats"] = 3
    with pytest.raises(ValueError, match="idempotency"):
        service.create(order_id, venture, changed,
                       idempotency_key="same-create")


def test_scoped_authorization_provider_receipt_and_access():
    op, _, auth, service, venture, order_id, entitlement_id, _ = activate()
    access = service.effective_access(entitlement_id, venture)
    assert access["effective"] is True and access["brain_required"] is False
    replay = service.replay(entitlement_id, venture)
    assert [event["to_status"] for event in replay["events"]] == [
        "pending_authorization", "authorized", "provisioning", "active"]
    assert replay["kernel_event_chain_valid"] is True
    assert replay["external_provisioning_executed_by_aean"] is False
    assert replay["payment_executed_by_aean"] is False
    auth.revoke(service.get(entitlement_id, venture)["authorization_id"])
    assert service.effective_access(entitlement_id, venture)["effective"] is False
    assert "authorization_status_revoked" in \
        service.effective_access(entitlement_id, venture)["reasons"]
    assert op.verify_event_chain()["ok"] is True


def test_cross_venture_and_mismatched_scope_fail_closed():
    op, _, auth, service, venture, order_id, _ = setup()
    entitlement_id = service.create(
        order_id, venture, terms(), idempotency_key="ent-create")[
            "entitlement"]["entitlement_id"]
    other = op.create_venture("other")
    with pytest.raises(PermissionDenied, match="another venture"):
        service.get(entitlement_id, other)
    wrong = auth.issue(
        venture, "granting_software_permissions",
        scope(entitlement_id, "different-order"),
        expires_at=time.time() + 3600)["id"]
    with pytest.raises(PermissionDenied, match="scope"):
        service.authorize(
            entitlement_id, venture, authorization_id=wrong,
            idempotency_key="bad-scope")
    wrong_action = issue(
        auth, venture, "revoking_software_permissions",
        entitlement_id, order_id)
    with pytest.raises(PermissionDenied, match="action_mismatch"):
        service.authorize(
            entitlement_id, venture, authorization_id=wrong_action,
            idempotency_key="bad-action")


def test_secret_fields_and_automatic_renewal_are_rejected():
    _, _, _, service, venture, order_id, _ = setup()
    unsafe = terms()
    unsafe["api_token"] = "do-not-store"
    with pytest.raises(ValueError, match="secret-bearing"):
        service.create(
            order_id, venture, unsafe, idempotency_key="unsafe")
    recurring = terms()
    recurring["auto_renew"] = True
    with pytest.raises(PermissionDenied, match="automatic renewal"):
        service.create(
            order_id, venture, recurring, idempotency_key="recurring")
    assert service.list(venture) == []


def test_provider_receipt_verification_and_retry_binding():
    _, orders, auth, service, venture, order_id, clock = setup()
    entitlement_id = service.create(
        order_id, venture, terms(), idempotency_key="ent-create")[
            "entitlement"]["entitlement_id"]
    authorization_id = issue(
        auth, venture, "granting_software_permissions",
        entitlement_id, order_id)
    service.authorize(
        entitlement_id, venture, authorization_id=authorization_id,
        idempotency_key="auth")
    orders.start_order(order_id, venture)
    service.begin_provisioning(
        entitlement_id, venture, idempotency_key="provision")
    kwargs = dict(
        outcome="granted", provider_reference_hash="a" * 64,
        artifact_hash="sha256:fixture", observed_at=clock(),
        license_reference_hash="b" * 64, idempotency_key="provider-1")
    with pytest.raises(PermissionDenied, match="verified provider"):
        service.record_provider_receipt(
            entitlement_id, venture,
            verification_status="reported_by_provider", **kwargs)
    first = service.record_provider_receipt(
        entitlement_id, venture,
        verification_status="verified_provider_receipt", **kwargs)
    second = service.record_provider_receipt(
        entitlement_id, venture,
        verification_status="verified_provider_receipt", **kwargs)
    assert first["replayed"] is False and second["replayed"] is True
    changed = dict(kwargs, artifact_hash="sha256:different")
    with pytest.raises(ValueError, match="idempotency"):
        service.record_provider_receipt(
            entitlement_id, venture,
            verification_status="verified_provider_receipt", **changed)


def test_suspend_reactivate_and_revoke_require_provider_receipts():
    _, _, auth, service, venture, order_id, entitlement_id, clock = activate()
    suspend_auth = issue(
        auth, venture, "suspending_software_permissions",
        entitlement_id, order_id)
    service.request_suspend(
        entitlement_id, venture, authorization_id=suspend_auth,
        reason="operator containment", idempotency_key="suspend")
    assert service.effective_access(entitlement_id, venture)["effective"] is False
    service.record_provider_receipt(
        entitlement_id, venture, outcome="suspended",
        provider_reference_hash="c" * 64, artifact_hash="sha256:suspend",
        observed_at=clock(), verification_status="verified_provider_receipt",
        idempotency_key="receipt-suspend")
    assert service.get(entitlement_id, venture)["status"] == "suspended"

    resume_auth = issue(
        auth, venture, "granting_software_permissions",
        entitlement_id, order_id)
    service.authorize(
        entitlement_id, venture, authorization_id=resume_auth,
        idempotency_key="resume")
    service.begin_provisioning(
        entitlement_id, venture, idempotency_key="resume-provision")
    service.record_provider_receipt(
        entitlement_id, venture, outcome="granted",
        provider_reference_hash="d" * 64, artifact_hash="sha256:resume",
        observed_at=clock(), verification_status="verified_provider_receipt",
        license_reference_hash="e" * 64, idempotency_key="receipt-resume")
    assert service.effective_access(entitlement_id, venture)["effective"] is True

    revoke_auth = issue(
        auth, venture, "revoking_software_permissions",
        entitlement_id, order_id)
    service.request_revoke(
        entitlement_id, venture, authorization_id=revoke_auth,
        reason="contract ended", idempotency_key="revoke")
    assert service.get(entitlement_id, venture)["status"] == "revocation_pending"
    service.record_provider_receipt(
        entitlement_id, venture, outcome="revoked",
        provider_reference_hash="f" * 64, artifact_hash="sha256:revoke",
        observed_at=clock(), verification_status="verified_provider_receipt",
        idempotency_key="receipt-revoke")
    assert service.get(entitlement_id, venture)["status"] == "revoked"
    assert service.effective_access(entitlement_id, venture)["effective"] is False


def test_subscription_renewal_is_manual_scoped_and_period_versioned():
    _, _, auth, service, venture, order_id, entitlement_id, clock = activate()
    clock.value = 1600.0
    due = service.mark_renewal_due(
        entitlement_id, venture, idempotency_key="renewal-due")
    assert due["automatic_renewal_executed"] is False
    period = {"starts_at": 2000.0, "ends_at": 3000.0,
              "renewal_at": 2500.0}
    period_hash = hashlib.sha256(json.dumps(
        period, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    renewal_auth = issue(
        auth, venture, "renewing_software_permissions",
        entitlement_id, order_id, period_hash=period_hash)
    service.authorize(
        entitlement_id, venture, authorization_id=renewal_auth,
        renewal_terms=period, idempotency_key="renew-authorize")
    service.begin_provisioning(
        entitlement_id, venture, idempotency_key="renew-provision")
    service.record_provider_receipt(
        entitlement_id, venture, outcome="granted",
        provider_reference_hash="1" * 64, artifact_hash="sha256:renew",
        observed_at=clock(), verification_status="verified_provider_receipt",
        license_reference_hash="2" * 64, idempotency_key="receipt-renew")
    clock.value = 2100.0
    current = service.get(entitlement_id, venture)
    assert current["starts_at"] == 2000.0 and current["ends_at"] == 3000.0
    assert current["subscription"]["auto_renew"] == 0
    assert service.effective_access(entitlement_id, venture)["effective"] is True
    clock.value = 3100.0
    service.expire(entitlement_id, venture, idempotency_key="expire")
    assert service.get(entitlement_id, venture)["status"] == "expired"


def test_order_cancellation_immediately_blocks_effective_access():
    _, orders, _, service, venture, order_id, entitlement_id, _ = activate()
    orders.cancel_order(
        order_id, venture, reason="customer withdrew",
        idempotency_key="cancel-order")
    access = service.effective_access(entitlement_id, venture)
    assert access["effective"] is False
    assert "order_status_cancelled" in access["reasons"]
