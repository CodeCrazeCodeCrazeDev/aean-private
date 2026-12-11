"""Adversarial tenant checks for outcome claims and consent withdrawal."""
from __future__ import annotations

import json
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.outcome_orders import OutcomeOrderService
from ops.tenant_access import TenantAccess


READ_ACTION = "data:research:read"
WRITE_ACTION = "research:write"
WITHDRAW_ACTION = "order:consent:withdraw"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("orders-a")
    venture_b = op.create_venture("orders-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (
            ("collector", "member"), ("verifier", "member"),
            ("writer", "member"), ("viewer", "viewer"),
            ("member-a", "member")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    for org in ("org-a", "org-b"):
        for action, level in (
                (READ_ACTION, 0), (WRITE_ACTION, 1),
                (WITHDRAW_ACTION, 1)):
            access.set_policy(
                org, action, level, data_class="order_evidence",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="operator")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    op.register_agent("collector", "worker")
    op.register_agent("verifier", "verifier")
    service = OutcomeOrderService(op)
    return op, access, service, venture_a, venture_b


def _prepared_claim(op, venture_id, claim_id):
    now = time.time()
    artifact_id = op.store_artifact(
        venture_id, f"source-{claim_id}", content=json.dumps(
            {"claim_id": claim_id}, sort_keys=True),
        excerpt=f"capacity={claim_id}", observed_at=now - 1,
        agent_id="collector")
    report_id = op.submit_report(
        venture_id, "collector", f"capacity={claim_id}",
        "reported_by_source", evidence=[artifact_id], known_at=now)
    op.verify_report(report_id, "verifier", "supported")
    op.commit_report(report_id)
    return {
        "claim_id": claim_id, "subject": "delivery capacity",
        "value": 2, "units": "units", "currency": None,
        "period": None, "source_id": f"source-{claim_id}",
        "source_owner": "customer-a", "event_time": now - 1,
        "retrieval_time": now, "report_id": report_id,
        "provenance": "reported_by_source",
        "verification_status": "verified", "uncertainty": 0,
        "valid_until": now + 3600, "supersedes": []}


def _order_fixture(op, venture_id, order_id="order-a"):
    now = time.time()
    task_id = op.db.execute(
        "INSERT INTO tasks(venture_id,kind,status,payload,depends_on,"
        "budget_cap,cost_incurred,budget_reserved,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (venture_id, "outcome_order", "queued", "{}", "[]", 0.0,
         0.0, 0.0, now, now)).lastrowid
    op.db.execute(
        "INSERT INTO outcome_orders(order_id,venture_id,package_id,"
        "package_version,customer_id,contract_json,contract_hash,"
        "evidence_snapshot_hash,evidence_ids_json,consent_ref,"
        "consent_status,budget_cap,currency,idempotency_key,task_id,"
        "status,created_at,updated_at,consent_expires_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (order_id, venture_id, "package-a", 1, "customer-a", "{}",
         "contract-a", "evidence-a", "[]", "consent-a", "active",
         0.0, "KES", f"key-{order_id}", task_id, "authorized",
         now, now, now + 3600))
    op.db.commit()
    return task_id


def test_record_claim_requires_same_organization_research_write():
    op, _, service, venture_a, _ = _world()
    claim = _prepared_claim(op, venture_a, "claim-a")
    result = service.record_claim(venture_a, claim, actor="writer")
    assert result["claim_id"] == "claim-a"
    assert op.db.execute(
        "SELECT status FROM outcome_claims WHERE claim_id='claim-a'"
    ).fetchone()[0] == "active"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("actor", [None, "bob", "unknown", "viewer"])
def test_record_claim_denies_foreign_missing_unknown_and_viewer(actor):
    op, _, service, venture_a, _ = _world()
    claim = _prepared_claim(op, venture_a, "claim-denied")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        service.record_claim(venture_a, claim, actor=actor)
    assert not op.db.execute(
        "SELECT 1 FROM outcome_claims WHERE claim_id='claim-denied'"
    ).fetchone()
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and "customer-a" not in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_claim_writes_immediately():
    op, access, service, venture_a, _ = _world()
    service.record_claim(
        venture_a, _prepared_claim(op, venture_a, "claim-before"),
        actor="writer")
    access.revoke_member(
        "org-a", "writer", idempotency_key="writer-revoke")
    claim = _prepared_claim(op, venture_a, "claim-after")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        service.record_claim(venture_a, claim, actor="writer")
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("actor", [None, "bob", "unknown", "viewer"])
def test_operator_consent_withdrawal_requires_tenant_action(actor):
    op, _, service, venture_a, _ = _world()
    task_id = _order_fixture(op, venture_a)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        service.withdraw_consent(
            "order-a", venture_a, consent_ref="consent-a", actor=actor)
    assert op.db.execute(
        "SELECT status FROM outcome_orders WHERE order_id='order-a'"
    ).fetchone()[0] == "authorized"
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (task_id,)
    ).fetchone()[0] == "queued"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("actor", ["operator", "member-a"])
def test_authorized_principal_can_record_customer_withdrawal(actor):
    op, _, service, venture_a, _ = _world()
    task_id = _order_fixture(op, venture_a)
    result = service.withdraw_consent(
        "order-a", venture_a, consent_ref="consent-a", actor=actor)
    assert result["status"] == "cancelled"
    row = op.db.execute(
        "SELECT consent_status,status FROM outcome_orders WHERE order_id='order-a'"
    ).fetchone()
    assert row["consent_status"] == "withdrawn"
    assert row["status"] == "cancelled"
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (task_id,)
    ).fetchone()[0] == "cancelled"
    assert op.db.execute(
        "SELECT reason FROM outcome_order_transitions WHERE order_id='order-a' "
        "ORDER BY id DESC LIMIT 1").fetchone()[0] == \
        "customer_consent_withdrawn"
    assert op.verify_event_chain()["ok"] is True


def test_customer_withdrawal_still_requires_matching_order_and_consent_ref():
    op, _, service, venture_a, _ = _world()
    _order_fixture(op, venture_a)
    with pytest.raises(PermissionDenied, match="consent reference"):
        service.withdraw_consent(
            "order-a", venture_a, consent_ref="wrong", actor="customer-a")
    result = service.withdraw_consent(
        "order-a", venture_a, consent_ref="consent-a", actor="customer-a")
    assert result["status"] == "cancelled"
    assert op.verify_event_chain()["ok"] is True
