"""UCR-1 audit-finding reproduction and mitigation tests.

These tests use isolated synthetic fixtures only. They qualify advisory and
integration boundaries; they do not authorize or execute external actions.
"""
import json
import math
import time

import pytest

from ops import Operator
from ops.agent_loop import AgentLoop
from ops.executive import ExecutiveCore


@pytest.fixture
def op():
    o = Operator(":memory:")
    o.vid = o.create_venture("ucr-a")
    o.register_agent("analyst-1", "worker")
    o.register_agent("verifier-1", "verifier")
    return o


def test_audit_executive_abstention_is_fail_closed(op):
    """Audit claim: abstain may crash Executive.tick. Current source uses
    .get() and returns the abstain kind instead; this pins that behavior."""
    ec = ExecutiveCore(op, op.vid)
    out = ec.tick({"candidates": [
        {"kind": "act", "goal_progress": 0.0, "cost": 1.0,
         "risk": 1.0, "irreversibility": 1.0}]})
    assert out["verdict"] == "abstain"
    assert out["action_authorized"] is False


def test_audit_unknown_hard_constraint_fails_closed(op):
    ec = ExecutiveCore(op, op.vid)
    ec.add_constraint("security", "never cause harm", hard=True)
    checked = ec.check_constraints({"action": "investigate", "payload": {}})
    assert checked["allowed"] is False
    assert checked["hard_violations"]
    assert "unsupported" in checked["hard_violations"][0]["why"]


def test_audit_unknown_soft_constraint_is_visible_not_silent(op):
    ec = ExecutiveCore(op, op.vid)
    ec.add_constraint("soft", "prefer reversible actions", hard=False)
    checked = ec.check_constraints({"action": "investigate", "payload": {}})
    assert checked["allowed"] is True
    assert checked["soft_notes"]
    assert "unsupported" in checked["soft_notes"][0]["why"]


def test_audit_severe_single_factor_escalates_compute(op):
    shallow = ExecutiveCore.compute_budget({
        "risk": 0.95, "uncertainty": 0.0,
        "irreversibility": 0.0, "impact": 0.1})
    assert shallow["depth"] == "deep"
    assert shallow["escalated_by"] == "risk"


def test_audit_agent_memory_is_venture_scoped(op):
    other = op.create_venture("ucr-b")
    op.spawn_task(op.vid, "a-only-kind")
    op.spawn_task(other, "b-only-kind")
    mem = AgentLoop(op, op.vid).memory()
    episodic = json.dumps(mem["episodic"], sort_keys=True)
    assert "a-only-kind" in episodic
    assert "b-only-kind" not in episodic


def test_audit_observe_result_is_scoped_and_rejects_nonfinite(op):
    other = op.create_venture("ucr-b")
    a = AgentLoop(op, op.vid)
    b = AgentLoop(op, other)
    foreign = b.predict("ops", "foreign", 0.5, "analyst-1")
    assert a.observe_result(foreign, "done")["resolved"] is False

    pid = a.predict("ops", "local", 0.5, "analyst-1")
    with pytest.raises(ValueError):
        a.observe_result(pid, "done", realized_value=math.nan,
                         expected_value=0.5)
    with pytest.raises(ValueError):
        a.observe_result(pid, "done", realized_value=0.5,
                         expected_value=math.inf)


def test_action_contract_rejects_missing_and_nonfinite_estimates():
    from ops.action_contract import validate_action_candidate

    with pytest.raises(ValueError, match="missing"):
        validate_action_candidate({"kind": "act", "goal_progress": 0.2})
    with pytest.raises(ValueError, match="finite"):
        validate_action_candidate({
            "kind": "act", "goal_progress": 0.2, "info_gain": 0.0,
            "option_value": 0.0, "learning_value": 0.0, "cost": 0.1,
            "risk": math.nan, "irreversibility": 0.0})
    ok = validate_action_candidate({
        "kind": "investigate", "goal_progress": 0.0, "info_gain": 0.4,
        "option_value": 0.0, "learning_value": 0.2, "cost": 0.1,
        "risk": 0.1, "irreversibility": 0.0})
    assert ok["kind"] == "investigate"


def test_audit_selected_candidate_gets_adversarial_review(op):
    ec = ExecutiveCore(op, op.vid)
    out = ec.tick({"candidates": [{
        "kind": "act", "goal_progress": 0.9, "info_gain": 0.0,
        "option_value": 0.0, "learning_value": 0.0, "cost": 0.0,
        "risk": 0.0, "irreversibility": 0.0, "irreversible": True}]})
    names = [s["stage"] for s in out["stages"]]
    assert "selected_adversarial" in names
    selected = out["stages"][names.index("selected_adversarial")]
    assert selected["attacks"]
    assert out["action_authorized"] is False


def test_trusted_tool_registry_binds_identity_and_policies(op):
    from ops.tool_registry import TrustedToolRegistry

    calls = []

    def draft(args):
        calls.append(args)
        return {"cost": 0.0, "draft": args["text"]}

    registry = TrustedToolRegistry(op)
    registry.register("draft_note", draft, irreversible=False,
                      requires_idempotency=True,
                      requires_evidence_binding=True)
    artifact = op.store_artifact(
        op.vid, "synthetic-source", content="synthetic source text",
        observed_at=time.time(), agent_id="analyst-1")
    report = op.submit_report(
        op.vid, "analyst-1", "synthetic evidence claim",
        "reported_by_source", evidence=[artifact], known_at=time.time())
    op.verify_report(report, "verifier-1", "supported")
    tid = op.spawn_task(op.vid, "draft", budget_cap=1.0)
    op.bind_task_evidence(
        tid, op.vid, report_ids=[report], expires_at=time.time() + 60,
        principal_id="analyst-1")
    op.grant(op.vid, "tool:draft_note", 1, "operator")

    with pytest.raises(ValueError, match="idempotency"):
        registry.execute(tid, op.vid, "analyst-1", "draft_note",
                         {"text": "hello"}, est_cost=0.0)

    out = registry.execute(tid, op.vid, "analyst-1", "draft_note",
                           {"text": "hello"}, est_cost=0.0,
                           idempotency_key="draft-1")
    assert out["draft"] == "hello" and calls == [{"text": "hello"}]

    def impostor(args):
        raise AssertionError("swapped callable must not run")

    with pytest.raises(PermissionError):
        registry.execute(tid, op.vid, "analyst-1", "draft_note",
                         {"text": "hello"}, est_cost=0.0,
                         idempotency_key="draft-1", fn=impostor)


def test_trusted_tool_registry_requires_irreversible_idempotency(op):
    from ops.tool_registry import TrustedToolRegistry

    registry = TrustedToolRegistry(op)
    registry.register("protected_send", lambda args: {"cost": 0.0},
                      irreversible=True)
    tid = op.spawn_task(op.vid, "protected", budget_cap=1.0)
    op.grant(op.vid, "tool:protected_send", 1, "operator")
    with pytest.raises(ValueError, match="irreversible"):
        registry.execute(tid, op.vid, "analyst-1", "protected_send", {},
                         est_cost=0.0)


def test_promotion_guard_requires_noninferiority_power():
    from eval.promotion_guard import evaluate_promotion_guard

    deltas = {
        "candidate": {
            "in_distribution": {"delta_mean": 0.20, "ci95": (0.15, 0.25),
                                 "n_paired": 4, "underpowered": True,
                                 "significant_win": True,
                                 "significant_loss": False},
            "shifted_tom": {"delta_mean": -0.08, "ci95": (-0.20, 0.04),
                            "n_paired": 4, "underpowered": True,
                            "significant_win": False,
                            "significant_loss": False},
        }
    }
    guard = evaluate_promotion_guard(
        deltas, ["in_distribution", "shifted_tom"],
        noninferiority_margin=-0.05, min_paired=8)
    assert guard["promotion_guard_passed"] is False
    assert "underpowered" in guard["reasons"][0]
    assert any("non-inferiority" in r for r in guard["reasons"])


def test_audit_unmeasured_result_does_not_read_as_zero_error(op):
    al = AgentLoop(op, op.vid)
    pid = al.predict("ops", "text-only outcome", 0.5, "analyst-1")
    assert al.observe_result(pid, "done")["resolved"] is True
    assert al._uncertainty_penalty("ops") == pytest.approx(0.2)
