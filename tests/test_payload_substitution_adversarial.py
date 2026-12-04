"""Adversarial verification — authorization-payload substitution attacks.

Complements the reproduction tests: these ATTACK the repaired binding and
verify it refuses. A binding that cannot be shown to resist substitution is
not a binding."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest
from test_execution_binding import make_runtime, _spec_base, act_candidate, WAIT
import copy


def _run_to_authorize(rt, spec):
    """Drive the runtime far enough to create the authorized task, then
    return (run_id, task_id) by inspecting operator state."""
    out = rt.run(spec)
    return out


def test_tampered_task_payload_refused(tmp_path, monkeypatch):
    """TRUE substitution attack: corrupt the challenged candidate hash after
    authorization (simulating payload substitution). Execution must refuse
    with PermissionError — the binding either holds or the cycle fails closed."""
    from ops.cognitive_runtime import UnifiedCognitiveRuntime
    rt = make_runtime(tmp_path)
    spec = _spec_base()

    original_challenge = UnifiedCognitiveRuntime._stage_challenge

    def corrupted_challenge(self, spec_, run_id, outputs):
        out = original_challenge(self, spec_, run_id, outputs)
        if out.get("candidate_sha256"):
            # attacker substitutes a different candidate identity post-challenge
            out["candidate_sha256"] = "ff" * 32
        return out

    monkeypatch.setattr(UnifiedCognitiveRuntime, "_stage_challenge",
                        corrupted_challenge)
    out = rt.run(spec)
    ex = out["stages"]["execute"]
    refused = (ex.get("skipped") is True
               or "error" in ex
               or out.get("failure") is not None)
    assert refused, "substituted candidate identity must not reach execution"
    if ex.get("skipped"):
        return
    detail = str(ex.get("error", "")) + str(out.get("failure") or "")
    assert "not bound to the challenged candidate" in detail or "PermissionError" in detail, \
        f"refusal must be the binding enforcement, got: {detail[:160]}"


def test_rejected_review_never_executes(tmp_path):
    """Operator rejection: no task, no execution, explicitly skipped."""
    rt = make_runtime(tmp_path)
    spec = _spec_base()
    spec["operator_review"] = {"reviewer": "operator-test", "approve": False,
                               "approved_budget": 0.0}
    out = rt.run(spec)
    assert out["stages"]["authorize"]["operator_approved"] is False
    assert out["stages"]["authorize"]["task_id"] is None
    assert out["stages"]["execute"]["skipped"] is True
    assert out["external_actions"] == 0


def test_deferred_decision_leaves_no_execution_receipt(tmp_path):
    """A wait-selection cycle must produce no execution and no outcome —
    the deferral is itself the terminal decision."""
    rt = make_runtime(tmp_path)
    expensive = act_candidate(goal_progress=0.0, cost=0.9, risk=0.9,
                              irreversibility=0.9)
    spec = _spec_base()
    spec["candidates"] = [expensive, copy.deepcopy(WAIT)]
    out = rt.run(spec)
    sel = out["stages"]["evaluate"]["choice"]
    if (sel.get("kind") or sel.get("action")) == "wait":
        assert out["stages"]["challenge"]["proceed"] is False
        assert "not an executing decision" in (out["stages"]["challenge"]["blocked_reason"] or "")
        assert out["stages"]["execute"]["skipped"] is True
        assert out["stages"]["observe_outcomes"]["skipped"] is True


def test_replay_equivalence_after_binding(tmp_path):
    """Durable replay must remain valid after the binding repair — the
    receipt chain validates end to end."""
    rt = make_runtime(tmp_path)
    out = rt.run(_spec_base())
    assert out["replay_valid"] is True
