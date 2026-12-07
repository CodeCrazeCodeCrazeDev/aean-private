"""Adversarial tenant checks for script entry-point principal threading.

`founder_tick.main` now threads `--principal` into `Approvals.pending`,
`TenantContactBridge.scoped_or_legacy` and `followups_due` instead of the
literal `'operator'` — which failed closed on every owned venture.
`long_horizon_agent.main` threads `--principal` into the `AgentLoop` it
constructs so `self_model`/`predict`/`observe` run under the caller's
identity.
"""
from __future__ import annotations

import json
import os

import pytest

from ops.approvals import Approvals
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess
from scripts import founder_tick, long_horizon_agent

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("data:approval:read", 0),
    ("data:selection:read", 0),
    ("data:contact:read", 0),
    ("data:process:read", 0),
    ("data:research:read", 0),
    ("loop:predict", 1),
)


def _world(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    Approvals(op)
    vid = op.create_venture("ft-a")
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


def _ledger(tmp_path):
    """Minimal valid venture ledger for founder_tick's load_venture."""
    d = tmp_path / "ledgers"
    d.mkdir()
    (d / "ft-a.jsonl").write_text(
        json.dumps({"kind": "genesis", "venture_id": "ft-a",
                    "created_at": "2026-01-01T00:00:00Z"}) + "\n",
        encoding="utf-8")
    return str(d)


def test_founder_tick_member(tmp_path, capsys):
    kdb = _world(tmp_path)
    rc = founder_tick.main([
        "--venture", "ft-a", "--ventures-dir", _ledger(tmp_path),
        "--db", kdb, "--private", str(tmp_path / "private"),
        "--marketplace", str(tmp_path / "mkt"),
        "--principal", "member-a"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert isinstance(out, dict)


@pytest.mark.parametrize("principal", ["member-b", "ghost"])
def test_founder_tick_denied_principals(tmp_path, capsys, principal):
    kdb = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        founder_tick.main([
            "--venture", "ft-a", "--ventures-dir", _ledger(tmp_path),
            "--db", kdb, "--private", str(tmp_path / "private"),
            "--marketplace", str(tmp_path / "mkt"),
            "--principal", principal])
    capsys.readouterr()


def test_founder_tick_default_operator_denied_owned(tmp_path, capsys):
    """Literal-'operator' posture preserved: the default fails closed
    on an owned venture — the operator must pass a real member."""
    kdb = _world(tmp_path)
    with pytest.raises(PermissionDenied):
        founder_tick.main([
            "--venture", "ft-a", "--ventures-dir", _ledger(tmp_path),
            "--db", kdb, "--private", str(tmp_path / "private"),
            "--marketplace", str(tmp_path / "mkt")])
    capsys.readouterr()


def test_founder_tick_unowned_keeps_operator_default(tmp_path, capsys):
    """Unowned ventures keep the legacy unattributed 'operator' path."""
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    Approvals(op)
    op.create_venture("ft-x")
    op.db.close()
    rc = founder_tick.main([
        "--venture", "ft-x", "--ventures-dir", _ledger(tmp_path),
        "--db", kdb, "--private", str(tmp_path / "private"),
        "--marketplace", str(tmp_path / "mkt")])
    assert rc == 0
    capsys.readouterr()


def _lh_args(kdb, principal, tmp_path):
    argv = ["--venture", "ft-a", "--db", kdb, "--steps", "1",
            "--journal", str(tmp_path / "lh.jsonl")]
    return argv + (["--principal", principal] if principal else [])


def test_long_horizon_member_principal(tmp_path):
    kdb = _world(tmp_path)
    rc = long_horizon_agent.main(_lh_args(kdb, "member-a", tmp_path))
    assert rc == 0


def _health(kdb, principal, tmp_path):
    from ops.agent_loop import AgentLoop
    from ops.long_horizon import (HorizonConfig,
                                  LongHorizonAgentRunner)
    op = Operator(kdb)
    try:
        loop = AgentLoop(op, _vid(op), principal_id=principal)
        cfg = HorizonConfig(max_steps=1,
                            journal_path=str(tmp_path / "h.jsonl"))
        return LongHorizonAgentRunner(cfg)._prediction_health(loop)
    finally:
        op.db.close()


def _vid(op):
    return op.db.execute(
        "SELECT id FROM ventures WHERE name='ft-a'").fetchone()["id"]


def test_prediction_health_member_readable(tmp_path):
    kdb = _world(tmp_path)
    health = _health(kdb, "member-a", tmp_path)
    assert health["available"] is True
    assert "unresolved" in health


@pytest.mark.parametrize("principal", ["member-b", "ghost", None])
def test_prediction_health_denied_withholds_data(tmp_path, principal):
    """A denied principal degrades to unavailable — counts are
    withheld, never silently zeroed or leaked."""
    kdb = _world(tmp_path)
    health = _health(kdb, principal, tmp_path)
    assert health["available"] is False
    assert "PermissionDenied" in health["reason"]
    assert "unresolved" not in health and "total" not in health


def test_prediction_health_unowned_optional_and_strict(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("ft-x")
    access = TenantAccess(op)
    from ops.agent_loop import AgentLoop
    from ops.long_horizon import (HorizonConfig,
                                  LongHorizonAgentRunner)
    cfg = HorizonConfig(max_steps=1,
                        journal_path=str(tmp_path / "h.jsonl"))
    runner = LongHorizonAgentRunner(cfg)
    health = runner._prediction_health(AgentLoop(op, vid))
    assert health["available"] is True
    access.set_enforcement_mode("strict")
    op.db.commit()
    health = runner._prediction_health(AgentLoop(op, vid))
    assert health["available"] is False
    op.db.close()


def test_event_chain_valid_after_denials(tmp_path):
    kdb = _world(tmp_path)
    for bad in ("member-b", "ghost", None):
        health = _health(kdb, bad, tmp_path)
        assert health["available"] is False
    _health(kdb, "member-a", tmp_path)
    op = Operator(kdb)
    assert op.verify_event_chain()["ok"] is True
    op.db.close()
