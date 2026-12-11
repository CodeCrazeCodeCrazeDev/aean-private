"""Adversarial tenant checks for selection-closeout customer outcomes."""
from __future__ import annotations

import json
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.selection_closeout import (closeout_report, followups_due,
                                    record_outcome)
from ops.software_selection import SoftwareSelectionService
from ops.tenant_access import TenantAccess


READ_ACTION = "data:selection:read"
WRITE_ACTION = "software:selection"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("tenant-closeout-a")
    venture_b = op.create_venture("tenant-closeout-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "alice", "viewer", expires_at=None,
        idempotency_key="alice")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, READ_ACTION, 0, data_class="sensitive",
            idempotency_key=f"{org}-{READ_ACTION}")
        access.set_policy(
            org, WRITE_ACTION, 1, data_class="control",
            idempotency_key=f"{org}-{WRITE_ACTION}")
        access.set_policy(
            org, "permission:grant", 3, data_class="control",
            idempotency_key=f"{org}-permission:grant")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="operator")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    SoftwareSelectionService(op)
    now = time.time()
    reviewed_at = now - 31 * 86400
    for suffix, venture, customer in (
            ("a", venture_a, "customer-a"),
            ("b", venture_b, "customer-b")):
        op.db.execute(
            "INSERT INTO software_selection_cases(case_id,venture_id,"
            "customer_alias,requirements_json,consent_ref,consent_status,"
            "consent_expires_at,budget_minor,currency,billing_period,"
            "idempotency_key,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"case-{suffix}", venture, customer, "{}",
             f"consent-{suffix}", "active", now + 3600, 0, "KES",
             "month", f"case-key-{suffix}", "reviewed", now, now))
        op.db.execute(
            "INSERT INTO software_selection_results(result_id,case_id,"
            "venture_id,idempotency_key,request_hash,decision,"
            "comparison_json,dependency_hash,status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (f"result-{suffix}", f"case-{suffix}", venture,
             f"result-key-{suffix}", f"result-request-{suffix}",
             "recommend", json.dumps({"marker": suffix}),
             f"dependency-{suffix}", "reviewed", reviewed_at))
        op.db.execute(
            "INSERT INTO software_selection_reviews(review_id,result_id,"
            "case_id,venture_id,reviewer,decision,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (f"review-{suffix}", f"result-{suffix}", f"case-{suffix}",
             venture, "operator", "approve", "seeded", reviewed_at))
    op.db.commit()
    op.grant(venture_a, WRITE_ACTION, 1, "operator")
    return op, access, venture_a, venture_b


def test_closeout_reads_are_tenant_scoped_and_audited():
    op, _, venture_a, venture_b = _world()

    due_a = followups_due(op, venture_a, principal_id="alice")
    due_b = followups_due(op, venture_b, principal_id="bob")
    assert [row["case_id"] for row in due_a] == ["case-a"]
    assert [row["case_id"] for row in due_b] == ["case-b"]
    assert {c["day"] for c in due_a[0]["due_checkpoints"]} == {14, 30}
    assert closeout_report(
        op, venture_a, "case-a", principal_id="alice")["case_id"] == "case-a"
    assert closeout_report(
        op, venture_b, "case-b", principal_id="bob")["case_id"] == "case-b"

    allowed = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_read_authorized'"
    ).fetchall()
    assert len(allowed) >= 4
    for row in allowed:
        payload = json.loads(row["data"])
        assert set(payload) == {"action_class", "org_id", "role"}
        assert "customer" not in row["data"]
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_foreign_missing_and_unknown_principals_cannot_read_closeout(principal):
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        followups_due(op, venture_a, principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        closeout_report(
            op, venture_a, "case-a", principal_id=principal)
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        record_outcome(
            op, venture_a, "case-a", result_id="result-a",
            customer_response="accepted_recommendation", actor=principal)


def test_membership_revocation_blocks_closeout_access_immediately():
    op, access, venture_a, _ = _world()
    access.add_member(
        "org-a", "writer", "member", expires_at=None,
        idempotency_key="writer-add")

    out = record_outcome(
        op, venture_a, "case-a", result_id="result-a",
        customer_response="accepted_recommendation", actor="writer")
    assert out["recorded"] is True
    assert closeout_report(
        op, venture_a, "case-a", principal_id="alice")[
            "outcome_event_count"] == 1

    access.revoke_member("org-a", "writer", idempotency_key="writer-revoke")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        record_outcome(
            op, venture_a, "case-a", result_id="result-a",
            customer_response="no_response", actor="writer")

    access.revoke_member("org-a", "alice", idempotency_key="alice-revoke")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        followups_due(op, venture_a, principal_id="alice")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        closeout_report(op, venture_a, "case-a", principal_id="alice")
    assert op.verify_event_chain()["ok"] is True
