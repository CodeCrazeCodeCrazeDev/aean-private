"""Adversarial tenant checks for the sleep-cycle read/consolidation plane."""
from __future__ import annotations

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from scripts.sleep_cycle import (main as sleep_main, stage_attribute,
                                 stage_consolidate, stage_rebuild)

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("research:write", 1),
    ("data:research:read", 0),
)


def _world():
    op = Operator(":memory:")
    vid_a = op.create_venture("sc-a")
    vid_b = op.create_venture("sc-b")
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


def test_member_stages_allowed(tmp_path):
    op, _, vid_a, _ = _world()
    out = stage_attribute(op, vid_a, None, principal_id="member-a")
    assert out["basis"] == "reported_by_source"
    reb = stage_rebuild(op, vid_a, None, str(tmp_path / "ds"),
                        principal_id="member-a")
    assert isinstance(reb["rows"], list) or isinstance(reb, dict)
    cons = stage_consolidate(op, vid_a, principal_id="member-a")
    assert cons["fidelity_ok"] is True
    assert cons["new_consolidations"] == []


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_denied_on_owned_venture(tmp_path, principal):
    op, _, vid_a, _ = _world()
    with pytest.raises(PermissionDenied):
        stage_attribute(op, vid_a, None, principal_id=principal)
    with pytest.raises(PermissionDenied):
        stage_rebuild(op, vid_a, None, str(tmp_path / "ds"),
                      principal_id=principal)
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid_a, principal_id=principal)


def test_viewer_denied_consolidate_but_reads_ok(tmp_path):
    op, access, vid_a, _ = _world()
    out = stage_attribute(op, vid_a, None, principal_id="viewer-a")
    assert isinstance(out, dict)
    reb = stage_rebuild(op, vid_a, None, str(tmp_path / "ds"),
                        principal_id="viewer-a")
    assert isinstance(reb, dict)
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid_a, principal_id="viewer-a")


def test_cross_venture_isolation(tmp_path):
    """A member of org-a cannot run stages against org-b's venture."""
    op, _, _, vid_b = _world()
    with pytest.raises(PermissionDenied):
        stage_attribute(op, vid_b, None, principal_id="member-a")
    with pytest.raises(PermissionDenied):
        stage_rebuild(op, vid_b, None, str(tmp_path / "ds"),
                      principal_id="member-a")
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid_b, principal_id="member-a")


def test_revoked_member_denied(tmp_path):
    op, access, vid_a, _ = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    with pytest.raises(PermissionDenied):
        stage_attribute(op, vid_a, None, principal_id="member-a")
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid_a, principal_id="member-a")


def test_policy_revocation_denies_later_stage(tmp_path):
    op, access, vid_a, _ = _world()
    stage_attribute(op, vid_a, None, principal_id="member-a")
    access.set_policy("org-a", "data:research:read", 3,
                      data_class="operational",
                      idempotency_key="org-a-read-revoke")
    with pytest.raises(PermissionDenied):
        stage_attribute(op, vid_a, None, principal_id="member-a")


def test_global_vid_none_path_unchanged(tmp_path):
    """The operator-global (vid=None) read stages keep local behavior —
    no principal needed. Consolidation at vid=None was already denied by
    MemorySystem's own scoping rule on tenant layers, unchanged here."""
    op, _, _, _ = _world()
    out = stage_attribute(op, None, None)
    assert isinstance(out, dict)
    reb = stage_rebuild(op, None, None, str(tmp_path / "ds"))
    assert isinstance(reb, dict)
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, None)


def test_unowned_venture_optional_and_strict(tmp_path):
    op = Operator(":memory:")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    vid = op.create_venture("sc-unowned")
    # optional (default) mode: unowned venture keeps local behavior
    assert isinstance(
        stage_attribute(op, vid, None, principal_id=None), dict)
    assert stage_consolidate(op, vid, principal_id=None)[
        "fidelity_ok"] is True
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        stage_attribute(op, vid, None, principal_id=None)
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid, principal_id=None)


def test_main_threads_principal_flag(tmp_path, monkeypatch):
    """--principal reaches the stages via run(); missing it on an owned
    venture fails closed inside the stage layer."""
    op_path = str(tmp_path / "k.sqlite")
    op = Operator(op_path)
    vid = op.create_venture("sc-cli")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    for action, level in ACTIONS:
        access.set_policy(
            "org-a", action, level, data_class="operational",
            idempotency_key=f"org-a-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    op.db.close()
    with pytest.raises(PermissionDenied):
        sleep_main(["--db", op_path, "--venture-id", str(vid)])
    rc = sleep_main(["--db", op_path, "--venture-id", str(vid),
                     "--principal", "member-a",
                     "--out", str(tmp_path / "r.json")])
    assert rc == 0


def test_event_chain_valid_after_denials(tmp_path):
    op, _, vid_a, _ = _world()
    with pytest.raises(PermissionDenied):
        stage_consolidate(op, vid_a, principal_id="member-b")
    stage_consolidate(op, vid_a, principal_id="member-a")
    assert op.verify_event_chain()["ok"] is True
