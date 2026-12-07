"""Adversarial tenant checks for approvals, authorizations and aggregates."""
from __future__ import annotations

import json
import time

import pytest

from cockpit.app import CockpitSettings, _marketplace_snapshot
from ops import Operator
from ops.approvals import Approvals
from ops.authorization import AuthorizationLedger
from ops.kernel import PermissionDenied
from ops.outcome_orders import OutcomeOrderService
from ops.software_selection import SoftwareSelectionService
from ops.tenant_access import TenantAccess


READ_ACTIONS = (
    "data:approval:read",
    "data:authorization:read",
    "data:marketplace_aggregate:read",
)
MUTATION_ACTIONS = (
    ("approval:request", 0),
    ("approval:decide", 2),
    ("approval:execute", 2),
    ("authorization:issue", 3),
    ("authorization:revoke", 3),
)


def _tenant_world(path=":memory:"):
    op = Operator(path)
    venture_a = op.create_venture("control-a")
    venture_b = op.create_venture("control-b")
    access = TenantAccess(op)
    # The local human operator owns A. Bob owns B, so the local operator must
    # not be able to approve or revoke B's control-plane records.
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "alice", "viewer", expires_at=None,
        idempotency_key="alice")
    for org in ("org-a", "org-b"):
        for action in READ_ACTIONS:
            access.set_policy(
                org, action, 0, data_class="sensitive",
                idempotency_key=f"{org}-{action}")
        for action, level in MUTATION_ACTIONS:
            access.set_policy(
                org, action, level, data_class="control",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="operator")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    approvals = Approvals(op)
    item_a = approvals.request(
        venture_a, "email_send", {"marker": "a"}, "alice")
    item_b = approvals.request(
        venture_b, "email_send", {"marker": "b"}, "bob")
    authorizations = AuthorizationLedger(op)
    receipt_a = authorizations.issue(
        venture_a, "work_order.execute", {"marker": "a"})
    now = time.time()
    cur = op.db.execute(
        "INSERT INTO authorization_receipts(venture_id,action_class,"
        "scope_json,granted_by,granted_at,status,note) "
        "VALUES(?,?,?,?,?,'active','seeded foreign tenant fixture')",
        (venture_b, "work_order.execute", json.dumps({"marker": "b"}),
         "bob", now))
    receipt_b = cur.lastrowid
    op.db.commit()
    return {
        "op": op, "access": access,
        "venture_a": venture_a, "venture_b": venture_b,
        "approvals": approvals, "authorizations": authorizations,
        "item_a": item_a, "item_b": item_b,
        "receipt_a": receipt_a["id"], "receipt_b": receipt_b,
    }


def test_control_plane_aggregate_reads_are_tenant_scoped():
    world = _tenant_world()
    approvals = world["approvals"]
    auth = world["authorizations"]

    assert [row["id"] for row in approvals.pending(
        principal_id="alice")] == [world["item_a"]]
    assert [row["id"] for row in approvals.pending(
        principal_id="bob")] == [world["item_b"]]
    assert approvals.pending(principal_id=None) == []
    assert [row["id"] for row in auth.list(
        principal_id="alice")] == [world["receipt_a"]]
    assert [row["id"] for row in auth.list(
        principal_id="bob")] == [world["receipt_b"]]
    assert auth.list(principal_id="unknown") == []


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_direct_control_plane_reads_do_not_disclose_foreign_rows(principal):
    world = _tenant_world()
    approvals = world["approvals"]
    auth = world["authorizations"]
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        approvals.history(
            world["venture_a"], principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        auth.get(world["receipt_a"], principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        auth.verify(world["receipt_a"], principal_id=principal)


def test_revocation_and_foreign_control_mutations_fail_closed():
    world = _tenant_world()
    access = world["access"]
    approvals = world["approvals"]
    auth = world["authorizations"]

    with pytest.raises(PermissionDenied, match="principal_not_member"):
        approvals.request(
            world["venture_a"], "email_send", {"foreign": True}, "bob")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        approvals.decide(world["item_b"], True, decided_by="operator")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        auth.revoke(world["receipt_b"], by="operator")

    access.revoke_member(
        "org-a", "alice", idempotency_key="revoke-alice")
    assert approvals.pending(principal_id="alice") == []
    assert auth.list(principal_id="alice") == []
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        approvals.pending(
            world["venture_a"], principal_id="alice")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        auth.get(world["receipt_a"], principal_id="alice")


def _seed_marketplace_rows(op, venture_a, venture_b):
    OutcomeOrderService(op)
    SoftwareSelectionService(op)
    now = time.time()
    for suffix, venture in (("a", venture_a), ("b", venture_b)):
        op.db.execute(
            "INSERT INTO outcome_orders(order_id,venture_id,package_id,"
            "package_version,customer_id,contract_json,contract_hash,"
            "evidence_snapshot_hash,evidence_ids_json,consent_ref,"
            "consent_status,budget_cap,currency,idempotency_key,task_id,"
            "status,created_at,updated_at,consent_expires_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"order-{suffix}", venture, f"package-{suffix}", 1,
             f"customer-{suffix}", "{}", f"contract-{suffix}",
             f"evidence-{suffix}", "[]", f"consent-{suffix}", "active",
             0.0, "KES", f"order-key-{suffix}", None, "authorized",
             now, now, now + 3600))
        op.db.execute(
            "INSERT INTO software_selection_cases(case_id,venture_id,"
            "customer_alias,requirements_json,consent_ref,consent_status,"
            "consent_expires_at,budget_minor,currency,billing_period,"
            "idempotency_key,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"case-{suffix}", venture, f"customer-{suffix}", "{}",
             f"case-consent-{suffix}", "active", now + 3600, 0, "KES",
             "month", f"case-key-{suffix}", "intake", now, now))
    op.db.commit()


def test_marketplace_snapshot_filters_customer_rows_by_tenant(tmp_path):
    db_path = str(tmp_path / "kernel.sqlite")
    world = _tenant_world(db_path)
    _seed_marketplace_rows(
        world["op"], world["venture_a"], world["venture_b"])
    world["op"].db.close()
    settings = CockpitSettings(
        private_dir=str(tmp_path / "private"), kernel_db=db_path,
        marketplace_dir=str(tmp_path / "marketplace"))

    alice = _marketplace_snapshot(settings, principal_id="alice")
    bob = _marketplace_snapshot(settings, principal_id="bob")
    missing = _marketplace_snapshot(settings, principal_id=None)
    assert [row["order_id"] for row in alice["outcome_orders"]] == [
        "order-a"]
    assert [row["case_id"] for row in alice[
        "software_selection_cases"]] == ["case-a"]
    assert [row["order_id"] for row in bob["outcome_orders"]] == [
        "order-b"]
    assert [row["case_id"] for row in bob[
        "software_selection_cases"]] == ["case-b"]
    assert missing["outcome_orders"] == []
    assert missing["software_selection_cases"] == []
    assert not alice["errors"] and not bob["errors"] and not missing["errors"]

