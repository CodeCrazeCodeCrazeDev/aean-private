"""Task 5 — restricted release isolation: enforcement proofs, not claims.

Each test attempts the restricted capability in a controlled local harness
and verifies the system refuses. A restriction that cannot be demonstrated
to refuse is not a restriction."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_remote_inference_refused_without_both_gates(monkeypatch):
    """Remote inference requires BOTH opt-in and data-classification approval."""
    monkeypatch.delenv("AEAN_REMOTE_LLM", raising=False)
    monkeypatch.delenv("AEAN_LLM_DATA_APPROVED", raising=False)
    from ops.brain import BrainClient
    brain = BrainClient()
    r = brain.complete("draft", "hello", backend="remote")
    assert r.status == "refused"
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    r2 = brain.complete("draft", "hello", backend="remote")
    assert r2.status == "refused" and "data" in r2.detail.lower(), \
        "opt-in alone must not enable remote transmission"


def test_research_loop_offline_without_injected_retriever():
    """Live autonomous research: the loop performs no retrieval of its own —
    offline unless the operator injects a retriever."""
    from ops.objective_pipeline import run_pipeline
    from ops.research_loop import run_research_cycle
    result = run_research_cycle(run_pipeline(
        "Help small accounting firms reduce time chasing late documents",
        venture_id="v"), retriever=None)
    assert result["retrieval_mode"] == "offline"
    assert all(c["items_retrieved"] == 0 for c in result["cycles"])
    assert result["external_actions"] == 0


def test_adaptation_promotion_fail_closed(tmp_path):
    """Adaptation promotion cannot self-approve; synthetic outcomes ineligible."""
    from ops.adaptation_promotion import evaluate_adaptation
    verdict = evaluate_adaptation(
        {"candidate_id": "x", "baseline_id": "y"},
        {"improved": True, "synthetic_only": True},
        [{"value": 0.9, "basis": "simulated", "synthetic": True}])
    promoted = verdict.get("promote", verdict.get("decision") == "promote")
    assert not promoted


def test_neural_planning_suspended_in_router():
    """Neural providers are suspended in the registry — the router must never
    select them. Enforcement, not documentation."""
    from ops.intelligence_router import route
    verdict = route("planning")
    assert verdict.get("decision") != "neural_wm", \
        "suspended neural provider must not be selected"


def test_unauthorized_tool_execution_refused(tmp_path):
    """External execution without a grant is refused by the tool registry."""
    from ops.kernel import Operator
    from ops.tool_registry import TrustedToolRegistry
    op = Operator(str(tmp_path / "t.sqlite"))
    vid = op.create_venture("T")
    reg = TrustedToolRegistry(op)
    reg.register("dangerous_tool", lambda a: {"cost": 0}, irreversible=True,
                 requires_idempotency=True)
    import pytest
    with pytest.raises(Exception):
        reg.execute(1, vid, "ucr-runtime", "dangerous_tool", {},
                    est_cost=0.0, idempotency_key="k1")


def test_runtime_external_actions_zero(tmp_path):
    """The lifecycle itself reports zero external actions and no system
    authorization — the operating posture in every receipt."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_execution_binding import make_runtime, _spec_base
    rt = make_runtime(tmp_path)
    out = rt.run(_spec_base())
    assert out["external_actions"] == 0
    assert out["action_authorized"] is False
    assert out["stages"]["challenge"]["action_authorized"] is False
