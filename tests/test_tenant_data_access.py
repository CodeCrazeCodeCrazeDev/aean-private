"""Adversarial cross-organization checks for sensitive marketplace reads."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from ops import Operator
from ops.authorization import AuthorizationLedger
from ops.entitlements import EntitlementService
from ops.financial_journal import FinancialJournal
from ops.kernel import PermissionDenied
from ops.outcome_orders import OutcomeOrderService
from ops.software_selection import SoftwareSelectionService
from ops.tenant_access import TenantAccess
from ops.tenant_surface import report


ROOT = Path(__file__).resolve().parents[1]
READ_ACTIONS = (
    "data:entitlement:read",
    "data:financial:read",
    "data:order:read",
    "data:selection:read",
)


def protected_world():
    op = Operator(":memory:")
    venture_a = op.create_venture("tenant-a")
    venture_b = op.create_venture("tenant-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for org in ("org-a", "org-b"):
        for action in READ_ACTIONS:
            access.set_policy(
                org, action, 0, data_class="sensitive",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    orders = OutcomeOrderService(op)
    selections = SoftwareSelectionService(op)
    auth = AuthorizationLedger(op)
    entitlements = EntitlementService(op, auth)
    finance = FinancialJournal(op, auth)
    now = time.time()
    for suffix, venture, customer in (
            ("a", venture_a, "customer-a"),
            ("b", venture_b, "customer-b")):
        op.db.execute(
            "INSERT INTO outcome_orders(order_id,venture_id,package_id,"
            "package_version,customer_id,contract_json,contract_hash,"
            "evidence_snapshot_hash,evidence_ids_json,consent_ref,"
            "consent_status,budget_cap,currency,idempotency_key,task_id,"
            "status,created_at,updated_at,consent_expires_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"order-{suffix}", venture, f"package-{suffix}", 1, customer,
             json.dumps({"marker": suffix}), f"contract-{suffix}",
             f"evidence-{suffix}", "[]", f"consent-{suffix}", "active",
             0.0, "KES", f"order-key-{suffix}", None, "authorized",
             now, now, now + 3600))
        op.db.execute(
            "INSERT INTO marketplace_entitlements(entitlement_id,venture_id,"
            "order_id,package_id,package_version,customer_id,organization_id,"
            "product_type,provider_id,status,terms_json,terms_hash,starts_at,"
            "ends_at,renewal_at,seats,authorization_id,authorization_action,"
            "idempotency_key,request_hash,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"ent-{suffix}", venture, f"order-{suffix}",
             f"package-{suffix}", 1, customer, f"org-{suffix}", "saas",
             f"provider-{suffix}", "pending_authorization", "{}",
             f"terms-{suffix}", now, now + 3600, None, 1, None, None,
             f"ent-key-{suffix}", f"request-{suffix}", now, now))
        op.db.execute(
            "INSERT INTO financial_accounts(account_id,venture_id,code,name,"
            "account_type,currency,minimum_balance_minor,authorization_id,"
            "idempotency_key,request_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (f"account-{suffix}", venture, f"cash_{suffix}",
             f"Cash {suffix.upper()}", "asset", "KES", 0, 1,
             f"account-key-{suffix}", f"account-request-{suffix}", now))
        op.db.execute(
            "INSERT INTO software_selection_cases(case_id,venture_id,"
            "customer_alias,requirements_json,consent_ref,consent_status,"
            "consent_expires_at,budget_minor,currency,billing_period,"
            "idempotency_key,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"case-{suffix}", venture, customer, "{}",
             f"selection-consent-{suffix}", "active", now + 3600, 0,
             "KES", "month", f"case-key-{suffix}", "compared", now, now))
        op.db.execute(
            "INSERT INTO software_selection_results(result_id,case_id,"
            "venture_id,idempotency_key,request_hash,decision,comparison_json,"
            "dependency_hash,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (f"result-{suffix}", f"case-{suffix}", venture,
             f"result-key-{suffix}", f"result-request-{suffix}", "abstain",
             json.dumps({"marker": suffix, "candidates": []}),
             f"dependency-{suffix}", "pending_review", now))
    op.db.commit()
    return (op, access, venture_a, venture_b, entitlements, finance,
            orders, selections)


def test_sensitive_reads_are_isolated_and_audited_by_organization():
    (op, _, venture_a, venture_b, entitlements, finance,
     orders, selections) = protected_world()

    assert [row["entitlement_id"] for row in entitlements.list(
        venture_a, principal_id="alice")] == ["ent-a"]
    assert [row["entitlement_id"] for row in entitlements.list(
        venture_b, principal_id="bob")] == ["ent-b"]
    assert [row["code"] for row in finance.trial_balance(
        venture_a, "KES", principal_id="alice")["accounts"]] == ["cash_a"]
    assert orders.replay_order(
        "order-a", venture_a, principal_id="alice")["contract"]["marker"] == "a"
    assert selections.replay(
        "result-a", "case-a", venture_a,
        principal_id="alice")["comparison"]["marker"] == "a"

    allowed = op.db.execute(
        "SELECT agent_id,data FROM events WHERE kind='tenant_read_authorized'"
    ).fetchall()
    assert len(allowed) >= 5
    for row in allowed:
        payload = json.loads(row["data"])
        assert set(payload) == {"action_class", "org_id", "role"}
        assert "customer" not in row["data"]
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_foreign_missing_and_unknown_principals_cannot_read_tenant_a(principal):
    (_, _, venture_a, _, entitlements, finance,
     orders, selections) = protected_world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        entitlements.list(venture_a, principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        finance.trial_balance(venture_a, "KES", principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        orders.replay_order("order-a", venture_a, principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        selections.replay(
            "result-a", "case-a", venture_a, principal_id=principal)


def test_membership_revocation_blocks_all_sensitive_reads_immediately():
    (op, access, venture_a, _, entitlements, finance,
     orders, selections) = protected_world()
    access.add_member(
        "org-a", "reader", "viewer", expires_at=None,
        idempotency_key="reader-add")
    assert entitlements.list(venture_a, principal_id="reader")
    access.revoke_member(
        "org-a", "reader", idempotency_key="reader-revoke")
    readers = (
        lambda: entitlements.list(venture_a, principal_id="reader"),
        lambda: finance.trial_balance(
            venture_a, "KES", principal_id="reader"),
        lambda: orders.replay_order(
            "order-a", venture_a, principal_id="reader"),
        lambda: selections.replay(
            "result-a", "case-a", venture_a, principal_id="reader"),
    )
    for read in readers:
        with pytest.raises(PermissionDenied, match="membership_revoked"):
            read()
    assert op.verify_event_chain()["ok"] is True


def test_static_inventory_pins_migrated_reads_and_exposes_remaining_work():
    result = report(ROOT)
    assert result["valid"] is True, result["errors"]
    assert all(row["directly_guarded"]
               for row in result["required_guarded_reads"])
    assert all(row["present"] and row["target_guarded"]
               for row in result["required_delegated_reads"])
    assert result["surface_count"] > len(result["required_guarded_reads"])
    assert result["unmigrated_surface_count"] > 0
    assert result["static_inventory_is_security_proof"] is False
    assert result["complete_query_coverage"] is False
    assert result["production_isolation_qualified"] is False
