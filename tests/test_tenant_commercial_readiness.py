"""Adversarial tenant checks for the commercial-readiness list command.

`scripts/commercial_readiness.run`'s `list`/`--history` path reads a
bound venture's `commercial_readiness_records` rows directly — now
gated by `data:commercial:read` attributed to `--actor`, matching the
`compliance:*` write gates the four service commands already carry.
"""
from __future__ import annotations

import argparse

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from ops.commercial_readiness import CommercialReadinessService
from scripts.commercial_readiness import run

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("data:commercial:read", 0),
)


def _world(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("cr-a")
    CommercialReadinessService(op)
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
    return kdb, vid


def _args(kdb, vid, actor):
    return argparse.Namespace(
        db=kdb, venture=vid, actor=actor, command="list",
        control=None, history=False)


def test_member_and_viewer_list(tmp_path):
    kdb, vid = _world(tmp_path)
    for principal in ("member-a", "viewer-a"):
        assert run(_args(kdb, vid, principal)) == []


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_list_denied_principals(tmp_path, principal):
    kdb, vid = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        run(_args(kdb, vid, principal))


def test_list_history_denied_foreign(tmp_path):
    kdb, vid = _world(tmp_path)
    args = _args(kdb, vid, "member-b")
    args.history = True
    with pytest.raises(PermissionDenied):
        run(args)


def test_list_unowned_optional_and_strict(tmp_path):
    kdb, _ = _world(tmp_path)
    op = Operator(kdb)
    vid_x = op.create_venture("cr-x")
    access = TenantAccess(op)
    assert run(_args(kdb, vid_x, None)) == []
    access.set_enforcement_mode("strict")
    op.db.commit()
    op.db.close()
    with pytest.raises(PermissionDenied):
        run(_args(kdb, vid_x, None))


def test_event_chain_valid_after_denial(tmp_path):
    kdb, vid = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        run(_args(kdb, vid, "member-b"))
    run(_args(kdb, vid, "member-a"))
    op = Operator(kdb)
    assert op.verify_event_chain()["ok"] is True
    op.db.close()
