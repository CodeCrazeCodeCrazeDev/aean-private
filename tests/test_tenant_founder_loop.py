"""Adversarial tenant checks for the founder-loop read gates.

Sub-agents act under their own agent ids — on a tenant-owned venture
they must be registered members; the caller's `principal` gates the
queued-task read and the synthesize spawn.
"""
from __future__ import annotations

import pytest

from ops.agents import VerifierAgent
from ops.founder import FounderLoop
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("task:spawn", 1),
    ("research:write", 1),
    ("data:task:read", 0),
    ("data:research:read", 0),
)

AGENTS = ("retriever-1", "verifier-1", "analyst-1")


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("fl-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    for pid in ("member-a", "viewer-a", *AGENTS):
        role = "viewer" if pid == "viewer-a" else "member"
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
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    return op, access, vid_a


def test_member_and_viewer_step():
    op, _, vid = _world()
    out = FounderLoop(op).step(vid, principal="member-a")
    assert out["retrieved"] == [] and out["verified"] == []
    # viewer reads the queue; the sub-agents act as their own members
    out = FounderLoop(op).step(vid, principal="viewer-a")
    assert isinstance(out, dict)


def test_member_sweep_verifies_draft():
    op, _, vid = _world()
    rid = op.submit_report(
        vid, "member-a", "fictional draft claim",
        provenance="reported_by_source")
    out = FounderLoop(op).step(vid, principal="member-a")
    assert rid in out["verified"] + out["rejected"]


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_step_denied_principals(principal):
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        FounderLoop(op).step(vid, principal=principal)


@pytest.mark.parametrize("principal", ["member-b", "ghost"])
def test_sweep_denied_principals(principal):
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        VerifierAgent(op, principal).sweep(vid)
    # None is rejected at agent construction, before the sweep gate
    with pytest.raises(ValueError):
        VerifierAgent(op, None)


def test_sweep_uses_agent_principal_not_caller():
    """The sweep gate is attributed to the verifier agent's own
    membership — an unregistered agent id fails closed even though the
    venture is bound."""
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        VerifierAgent(op, "unregistered-agent").sweep(vid)


def test_revoked_member_denied():
    op, access, vid = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    with pytest.raises(PermissionDenied):
        FounderLoop(op).step(vid, principal="member-a")
    access.revoke_member("org-a", "verifier-1",
                         idempotency_key="revoke-verifier")
    with pytest.raises(PermissionDenied):
        FounderLoop(op).step(vid, principal="viewer-a")


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    vid = op.create_venture("fl-unowned")
    out = FounderLoop(op).step(vid)
    assert isinstance(out, dict)
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        FounderLoop(op).step(vid)


def test_event_chain_valid_after_denials():
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        FounderLoop(op).step(vid, principal="member-b")
    FounderLoop(op).step(vid, principal="member-a")
    assert op.verify_event_chain()["ok"] is True
