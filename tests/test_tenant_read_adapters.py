"""Adversarial tenant checks for the kernel-resident read/intake adapters.

`file_intake` files measured capability gaps and drafts improvement
candidates — member-level `improve:intake` on a bound venture, composing
with SelfImproveLoop's own `improve:sense`/`improve:propose` gates.
`sync_send_evidence` and `make_analytics_snapshot` are pure reads gated at
`data:process:read` / `data:venture:read`. Unknown venture names resolve
to nothing and keep the local/unbound path.
"""
from __future__ import annotations

import pytest

from aean.memory import VentureWorkspace
from ops.adapters import make_analytics_snapshot
from ops.capability_map import PROTOCOL, file_intake
from ops.kernel import Operator, PermissionDenied
from ops.metrics import sync_send_evidence
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("improve:intake", 1),
    ("improve:sense", 1),
    ("improve:propose", 1),
    ("data:process:read", 0),
    ("data:venture:read", 0),
)

DOC = {"protocol_id": PROTOCOL, "capabilities": [
    {"capability": "intake-test", "level": 0, "gap_score": 1.0,
     "implementation": "a human-run path", "has_review": False,
     "has_outcome": False}]}


def _world():
    op = Operator(":memory:")
    from ops.approvals import Approvals
    Approvals(op)  # pending_items/tool_receipts schema for the sync read
    vid_a = op.create_venture("fl-a")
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
    access.bind_venture("org-a", vid_a, idempotency_key="bind-a",
                        by="alice")
    return op, access, vid_a


# --- file_intake: member-level write --------------------------------------

def test_member_intake_files_gap_and_candidate():
    op, _, vid = _world()
    out = file_intake(op, DOC, vid=vid, principal_id="member-a")
    assert out["gaps_filed"] == ["intake-test"]
    assert len(out["candidates_drafted"]) == 1


@pytest.mark.parametrize("principal", ["viewer-a", "member-b", "ghost", None])
def test_intake_denied_principals(principal):
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        file_intake(op, DOC, vid=vid, principal_id=principal)


# --- sync_send_evidence: data:process:read ---------------------------------

def _ws(tmp_path, name):
    return VentureWorkspace(str(tmp_path / "w.jsonl"), venture_id=name,
                            business_type="svc")


def test_member_and_viewer_send_evidence(tmp_path):
    op, _, _ = _world()
    for principal in ("member-a", "viewer-a"):
        ws = _ws(tmp_path, "fl-a")
        assert sync_send_evidence(ws, op, principal_id=principal) == 0


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_send_evidence_denied_principals(tmp_path, principal):
    op, _, _ = _world()
    ws = _ws(tmp_path, "fl-a")
    with pytest.raises(PermissionDenied):
        sync_send_evidence(ws, op, principal_id=principal)


def test_send_evidence_unbound_name_stays_local(tmp_path):
    """A workspace label that resolves to no venture has no tenant
    owner to gate on — the function returns before any kernel read."""
    op, _, _ = _world()
    ws = _ws(tmp_path, "no-such-venture")
    assert sync_send_evidence(ws, op, principal_id=None) == 0


# --- make_analytics_snapshot: data:venture:read ----------------------------

def test_member_and_viewer_snapshot():
    op, _, vid = _world()
    for principal in ("member-a", "viewer-a"):
        snap = make_analytics_snapshot(
            op, venture_id=vid, principal_id=principal)
        out = snap({})
        assert out["venture_id"] == vid
        assert "reports" in out and "tasks_by_status" in out


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_snapshot_denied_principals(principal):
    op, _, vid = _world()
    snap = make_analytics_snapshot(op, venture_id=vid,
                                   principal_id=principal)
    with pytest.raises(PermissionDenied):
        snap({})


def test_snapshot_tool_arg_principal_overrides_factory():
    """The executing principal comes from tool args when present — a
    member factory cannot launder a foreign caller through defaults."""
    op, _, vid = _world()
    snap = make_analytics_snapshot(op, venture_id=vid,
                                   principal_id="member-a")
    with pytest.raises(PermissionDenied):
        snap({"principal_id": "member-b"})
    assert snap({"principal_id": "member-a"})["venture_id"] == vid
    unbound_principal = make_analytics_snapshot(op, venture_id=vid)
    assert unbound_principal(
        {"principal_id": "member-a"})["venture_id"] == vid


def test_snapshot_venture_scope_check_before_gate():
    """A binding to venture A cannot read B even for an org-A member —
    the scope refusal fires before the tenant gate."""
    op, _, vid_a = _world()
    vid_b = op.create_venture("fl-b")
    snap = make_analytics_snapshot(op, venture_id=vid_a,
                                   principal_id="member-a")
    with pytest.raises(PermissionError):
        snap({"venture_id": vid_b})


# --- shared behaviors -------------------------------------------------------

def test_unowned_venture_optional_and_strict(tmp_path):
    op = Operator(":memory:")
    from ops.approvals import Approvals
    Approvals(op)
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    for action, level in ACTIONS:
        access.set_policy(
            "org-a", action, level, data_class="operational",
            idempotency_key=f"org-a-{action}")
    vid = op.create_venture("fl-x")
    # optional mode: unowned ventures keep the local path
    out = file_intake(op, DOC, vid=vid, principal_id=None)
    assert out["gaps_filed"] == ["intake-test"]
    snap = make_analytics_snapshot(op, venture_id=vid)
    assert snap({})["venture_id"] == vid
    ws = _ws(tmp_path, "fl-x")
    assert sync_send_evidence(ws, op, principal_id=None) == 0
    # strict mode: unowned ventures fail closed on gated surfaces
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        file_intake(op, DOC, vid=vid, principal_id=None)
    with pytest.raises(PermissionDenied):
        snap({})
    with pytest.raises(PermissionDenied):
        sync_send_evidence(ws, op, principal_id=None)


def test_revoked_member_denied(tmp_path):
    op, access, vid = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    with pytest.raises(PermissionDenied):
        file_intake(op, DOC, vid=vid, principal_id="member-a")
    ws = _ws(tmp_path, "fl-a")
    with pytest.raises(PermissionDenied):
        sync_send_evidence(ws, op, principal_id="member-a")
    snap = make_analytics_snapshot(op, venture_id=vid,
                                   principal_id="member-a")
    with pytest.raises(PermissionDenied):
        snap({})


def test_policy_change_denies_former_member(tmp_path):
    op, access, vid = _world()
    snap = make_analytics_snapshot(op, venture_id=vid,
                                   principal_id="member-a")
    assert snap({})["venture_id"] == vid
    access.set_policy("org-a", "data:venture:read", 3,
                      data_class="operational",
                      idempotency_key="tighten-read")
    with pytest.raises(PermissionDenied):
        snap({})


def test_event_chain_valid_after_denials(tmp_path):
    op, _, vid = _world()
    with pytest.raises(PermissionDenied):
        file_intake(op, DOC, vid=vid, principal_id="member-b")
    file_intake(op, DOC, vid=vid, principal_id="member-a")
    ws = _ws(tmp_path, "fl-a")
    with pytest.raises(PermissionDenied):
        sync_send_evidence(ws, op, principal_id=None)
    sync_send_evidence(ws, op, principal_id="member-a")
    assert op.verify_event_chain()["ok"] is True
