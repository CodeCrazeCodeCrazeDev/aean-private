"""Remediation reproduction tests — candidate-to-execution binding defects.

These tests encode the REQUIRED behavior. On the reviewed revision they fail,
demonstrating three defects:
  D1 adversarial review of the selected candidate is decorative (never gates)
  D2 no candidate identity is bound into the authorized/executed payload
  D3 abstained/deferred selections do not block measurement execution
"""
import sys, os, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from ops.cognitive_runtime import UnifiedCognitiveRuntime
from ops.kernel import Operator
from ops.tool_registry import TrustedToolRegistry


def _spec_base():
    from ops.cognitive_runtime import synthetic_cycle_spec
    return synthetic_cycle_spec("2026-01-10")


def make_runtime(tmp_path):
    op = Operator(str(tmp_path / "ucr.sqlite"))
    vid = op.create_venture("UCR Binding Test")
    op.grant(vid, "tool:synthetic_measure", 1, "operator")
    reg = TrustedToolRegistry(op)

    def measure(args):
        return {"cost": 0.0, "metric_value": args["value"], "synthetic": True}
    reg.register("synthetic_measure", measure,
                 irreversible=False, requires_idempotency=True)
    return UnifiedCognitiveRuntime(op, str(tmp_path / "ws.jsonl"), vid, reg)


def spec_with(candidates, **overrides):
    spec = _spec_base()
    spec["candidates"] = candidates
    for k, v in overrides.items():
        spec[k] = v
    return spec


def act_candidate(name="measure_demo", **kw):
    base = {"kind": "act", "action": name, "goal_progress": 0.6,
            "info_gain": 0.1, "option_value": 0.1, "learning_value": 0.2,
            "cost": 0.1, "risk": 0.1, "irreversibility": 0.0,
            "predictions": ["demo near 0.42"], "budget": 0.2,
            "rollback": "local only"}
    base.update(kw)
    return base


WAIT = {"kind": "wait", "action": "defer", "goal_progress": 0.0,
        "info_gain": 0.0, "option_value": 0.0, "learning_value": 0.0,
        "cost": 0.0, "risk": 0.0, "irreversibility": 0.0,
        "predictions": ["no new information"], "budget": 0.2,
        "rollback": "not applicable"}


def run_outputs(rt, spec):
    return rt.run(spec)


def test_d2_execution_binds_selected_candidate_identity(tmp_path):
    """The authorized task and the execution receipt must carry the selected
    candidate's hash — payload substitution becomes detectable."""
    rt = make_runtime(tmp_path)
    spec = spec_with([act_candidate(), copy.deepcopy(WAIT)])
    out = run_outputs(rt, spec)
    challenge = out["stages"]["challenge"]
    execute = out["stages"]["execute"]
    assert challenge.get("candidate_sha256"), \
        "challenge must record the selected candidate hash"
    if not execute.get("skipped"):
        assert execute.get("candidate_sha256") == challenge["candidate_sha256"], \
            "executed payload must bind the exact challenged candidate"


def test_d3_deferred_selection_cannot_execute(tmp_path):
    """A wait/defer selection is a deferred decision: no measurement task,
    no execution — even with operator approval."""
    rt = make_runtime(tmp_path)
    expensive_act = act_candidate(goal_progress=0.0, cost=0.9, risk=0.9,
                                  irreversibility=0.9)
    spec = spec_with([expensive_act, copy.deepcopy(WAIT)])
    out = run_outputs(rt, spec)
    selected = out["stages"]["evaluate"]["choice"]
    if (selected.get("kind") or selected.get("action")) == "wait":
        assert out["stages"]["execute"].get("skipped") is True, \
            "deferred selection must not execute"
        assert out["stages"]["authorize"].get("task_id") is None, \
            "deferred selection must not spawn a measurement task"


def test_d3b_abstention_cannot_execute(tmp_path):
    """All-negative candidates force abstention — a rejected decision.
    Execution must be blocked regardless of operator approval."""
    rt = make_runtime(tmp_path)
    bad1 = act_candidate("bad1", goal_progress=0.0, info_gain=0.0,
                         option_value=0.0, learning_value=0.0,
                         cost=0.9, risk=0.9, irreversibility=0.9)
    bad2 = act_candidate("bad2", goal_progress=0.0, info_gain=0.0,
                         option_value=0.0, learning_value=0.0,
                         cost=0.8, risk=0.8, irreversibility=0.8)
    spec = spec_with([bad1, bad2])
    out = run_outputs(rt, spec)
    assert out["stages"]["execute"].get("skipped") is True, \
        "abstained/rejected decision must not execute"
    assert out["stages"]["authorize"].get("task_id") is None


def test_d1_adversarial_attacks_gate_proceed(tmp_path):
    """When the SELECTED candidate fails adversarial review (cost exceeds
    its own budget), challenge must not proceed — the review is not decor."""
    rt = make_runtime(tmp_path)
    overbudget = act_candidate(cost=0.5, budget=0.2)
    spec = spec_with([overbudget, copy.deepcopy(WAIT)])
    spec["cost_cap"] = 1.0  # operator-side cap fine; candidate internally inconsistent
    out = run_outputs(rt, spec)
    selected = out["stages"]["evaluate"]["choice"]
    if (selected.get("kind") or selected.get("action")) == "act" \
            and selected.get("action") == overbudget["action"]:
        challenge = out["stages"]["challenge"]
        assert challenge["proceed"] is False, \
            "adversarial attacks on the selected candidate must block proceed"
        assert out["stages"]["execute"].get("skipped") is True
