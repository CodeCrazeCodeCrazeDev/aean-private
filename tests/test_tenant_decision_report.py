"""Adversarial tenant checks for the venture-decision-report kernel read.

`_pending_marketplace` resolves a ledger venture name to a kernel
venture and reads its `pending_items` queue — now requiring
`data:process:read` attributed to the executing principal.
`marketplace_lines` catches the denial as a fail-visible error line
rather than crashing, matching the report-builder contract.
"""
from __future__ import annotations

import pytest

from ops.approvals import Approvals
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from scripts.venture_decision_report import (_pending_marketplace,
                                             marketplace_lines)

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("data:process:read", 0),
)


def _world(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    Approvals(op)
    vid = op.create_venture("dr-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for pid, role in (("member-a", "member"), ("viewer-a", "viewer")):
        access.add_member(
            "org-a", pid, role, expires_at=None,
            idempotency_key=f"add-{pid}")
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    op.db.close()
    return kdb


def test_member_and_viewer_pending(tmp_path):
    kdb = _world(tmp_path)
    for principal in ("member-a", "viewer-a"):
        assert _pending_marketplace(
            kdb, "dr-a", principal_id=principal) == []


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_pending_denied_principals(tmp_path, principal):
    kdb = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        _pending_marketplace(kdb, "dr-a", principal_id=principal)


def test_pending_unbound_name_stays_local(tmp_path):
    kdb = _world(tmp_path)
    assert _pending_marketplace(kdb, "no-such", principal_id=None) == []


def test_pending_unowned_optional_and_strict(tmp_path):
    kdb = _world(tmp_path)
    op = Operator(kdb)
    Approvals(op)
    op.create_venture("dr-x")
    access = TenantAccess(op)
    assert _pending_marketplace(kdb, "dr-x", principal_id=None) == []
    access.set_enforcement_mode("strict")
    op.db.commit()
    op.db.close()
    with pytest.raises(PermissionDenied):
        _pending_marketplace(kdb, "dr-x", principal_id=None)


def test_marketplace_lines_fail_visible_not_crashed(tmp_path):
    """A denial renders as an error line in the report section — the
    report keeps the queue unreadable failure visible, never silent."""
    kdb = _world(tmp_path)
    lines = marketplace_lines(str(tmp_path / "no-mkt"), kdb, "dr-a",
                              principal_id="member-b")
    assert any("pending" in line.lower() or "denied" in line.lower()
               for line in lines)


def test_event_chain_valid_after_denial(tmp_path):
    kdb = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        _pending_marketplace(kdb, "dr-a", principal_id="member-b")
    _pending_marketplace(kdb, "dr-a", principal_id="member-a")
    op = Operator(kdb)
    assert op.verify_event_chain()["ok"] is True
    op.db.close()
