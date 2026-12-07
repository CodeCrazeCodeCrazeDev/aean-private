"""Adversarial tenant checks for the operator-minute evidence feed."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.operator_time import record, totals
from ops.tenant_access import TenantAccess


READ_ACTION = "data:economic:read"
WRITE_ACTION = "operator_time:record"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("minutes-a")
    venture_b = op.create_venture("minutes-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for principal, role in (
            ("admin-a", "admin"), ("member-a", "member"),
            ("viewer-a", "viewer")):
        access.add_member(
            "org-a", principal, role, expires_at=None,
            idempotency_key=f"add-{principal}")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, READ_ACTION, 0, data_class="economic",
            idempotency_key=f"{org}-read")
        access.set_policy(
            org, WRITE_ACTION, 1, data_class="economic",
            idempotency_key=f"{org}-write")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="alice")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")
    return op, access, venture_a, venture_b


def _row_count(op) -> int:
    exists = op.db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND "
        "name='operator_time'").fetchone()
    if not exists:
        return 0
    return op.db.execute("SELECT COUNT(*) FROM operator_time").fetchone()[0]


def test_same_organization_member_records_and_viewer_reads():
    op, _, venture_a, _ = _world()
    row_id = record(
        op, venture_a, "acquisition", 30, recorded_by="member-a")
    assert isinstance(row_id, int)
    out = totals(op, venture_a, principal_id="viewer-a")
    assert out["total_minutes"] == 30
    assert out["by_activity"]["acquisition"] == {
        "minutes": 30.0, "entries": 1}
    row = op.db.execute(
        "SELECT recorded_by FROM operator_time WHERE id=?",
        (row_id,)).fetchone()
    assert row["recorded_by"] == "member-a"
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize(
    "actor", [None, "bob", "unknown", "viewer-a"])
def test_record_denies_foreign_missing_unknown_and_viewer(actor):
    op, _, venture_a, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        record(op, venture_a, "delivery", 10, recorded_by=actor)
    assert _row_count(op) == 0
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and WRITE_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_scoped_totals_deny_foreign_missing_and_unknown(principal):
    op, _, venture_a, _ = _world()
    record(op, venture_a, "support", 20, recorded_by="alice")
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        totals(op, venture_a, principal_id=principal)
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and READ_ACTION in denied["data"]
    assert op.verify_event_chain()["ok"] is True


def test_aggregate_totals_are_scoped_to_readable_owned_ventures():
    op, _, venture_a, venture_b = _world()
    record(op, venture_a, "acquisition", 30, recorded_by="alice")
    record(op, venture_b, "delivery", 40, recorded_by="bob")
    unowned = op.create_venture("minutes-unowned")
    record(op, unowned, "operations", 50, recorded_by="operator")

    alice_view = totals(op, principal_id="viewer-a")
    bob_view = totals(op, principal_id="bob")
    anonymous = totals(op, principal_id=None)
    assert alice_view["total_minutes"] == 30
    assert bob_view["total_minutes"] == 40
    assert anonymous["total_minutes"] == 0
    assert "delivery" not in alice_view["by_activity"]
    assert "acquisition" not in bob_view["by_activity"]
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_record_and_read_immediately():
    op, access, venture_a, _ = _world()
    access.revoke_member("org-a", "member-a", idempotency_key="rev-member")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        record(op, venture_a, "review", 15, recorded_by="member-a")
    access.revoke_member("org-a", "viewer-a", idempotency_key="rev-viewer")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        totals(op, venture_a, principal_id="viewer-a")
    assert _row_count(op) == 0
    assert op.verify_event_chain()["ok"] is True


def test_unattributed_time_is_denied_once_tenants_exist():
    op, _, _, _ = _world()
    with pytest.raises(PermissionDenied,
                       match="venture_attribution_required"):
        record(op, None, "operations", 10, recorded_by="alice")
    assert _row_count(op) == 0
    denied = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_access_denied' "
        "ORDER BY id DESC LIMIT 1").fetchone()
    assert denied and WRITE_ACTION in denied["data"]
    assert "note" not in denied["data"].lower()
    assert op.verify_event_chain()["ok"] is True


def test_unowned_venture_fallback_and_strict_mode():
    op, access, _, _ = _world()
    unowned = op.create_venture("minutes-legacy")
    row_id = record(
        op, unowned, "operations", 10, recorded_by="operator")
    assert isinstance(row_id, int)
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        record(op, unowned, "operations", 5, recorded_by="operator")
    with pytest.raises(PermissionDenied, match="strict_mode_unowned"):
        totals(op, unowned, principal_id="operator")
    assert op.verify_event_chain()["ok"] is True


def test_unknown_venture_rejected_on_tenant_database():
    op, _, _, _ = _world()
    with pytest.raises(ValueError, match="unknown venture"):
        record(op, 9999, "acquisition", 10, recorded_by="alice")
    with pytest.raises(ValueError, match="unknown venture"):
        totals(op, 9999, principal_id="alice")
    assert _row_count(op) == 0
    assert op.verify_event_chain()["ok"] is True
