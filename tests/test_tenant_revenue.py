"""Adversarial tenant checks for the label-keyed RevenueGraph emit."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.revenue import RevenueGraph
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("revenue:emit", 1),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("rev-a")
    vid_b = op.create_venture("rev-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    access.add_member(
        "org-a", "viewer-a", "viewer", expires_at=None,
        idempotency_key="add-viewer-a")
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    access.bind_venture("org-b", vid_b, idempotency_key="bind-b",
                        by="bob")
    return op, access, vid_a, vid_b


def test_member_emit_bound_label():
    op, _, _, _ = _world()
    rev = RevenueGraph(op, principal_id="member-a")
    oid = rev.emit("signal", {"text": "fictional signal"},
                   venture="rev-a")
    assert isinstance(oid, int)


@pytest.mark.parametrize("principal", ["member-b", "ghost", "viewer-a",
                                       None])
def test_emit_denied_on_bound_label(principal):
    op, _, _, _ = _world()
    rev = RevenueGraph(op, principal_id=principal)
    with pytest.raises(PermissionDenied):
        rev.emit("signal", {"text": "x"}, venture="rev-a")


def test_emit_cross_venture_denied():
    op, _, _, _ = _world()
    rev = RevenueGraph(op, principal_id="member-a")
    with pytest.raises(PermissionDenied):
        rev.emit("signal", {"text": "x"}, venture="rev-b")


def test_free_form_and_empty_labels_stay_local():
    op, _, _, _ = _world()
    rev = RevenueGraph(op)  # no principal
    a = rev.emit("signal", {"text": "x"}, venture="no-such-venture")
    b = rev.emit("signal", {"text": "y"}, venture="")
    c = rev.emit("signal", {"text": "z"})
    assert all(isinstance(i, int) for i in (a, b, c))


def test_revoked_member_denied():
    op, access, _, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    rev = RevenueGraph(op, principal_id="member-a")
    with pytest.raises(PermissionDenied):
        rev.emit("signal", {"text": "x"}, venture="rev-a")


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    vid = op.create_venture("rev-unowned")
    rev = RevenueGraph(op)
    assert isinstance(rev.emit("signal", {"t": 1},
                             venture="rev-unowned"), int)
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        RevenueGraph(op).emit("signal", {"t": 1},
                              venture="rev-unowned")


def test_event_chain_valid_after_denial():
    op, _, _, _ = _world()
    foreign = RevenueGraph(op, principal_id="member-b")
    with pytest.raises(PermissionDenied):
        foreign.emit("signal", {"t": 1}, venture="rev-a")
    RevenueGraph(op, principal_id="member-a").emit(
        "signal", {"t": 1}, venture="rev-a")
    assert op.verify_event_chain()["ok"] is True
