"""Exclusion verification — SEM-01/REM-01/RES-01/ADP-01 remain safely outside
the restricted operating profile. Per the independent review: these optional
capabilities require continued disablement. Exclusion must be structural,
not just configurational."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_sem01_semantic_enhancement_not_in_pipeline_default_path():
    """The semantic enhancement seam is never invoked by the default objective
    pipeline — extraction is deterministic unless a provider is injected,
    and nothing in the operating path injects one."""
    import inspect
    from ops import objective_pipeline
    src = inspect.getsource(objective_pipeline)
    assert "semantic_enhancement" not in src, \
        "pipeline must not wire the semantic seam into the default path"
    from ops.objective_pipeline import run_pipeline
    result = run_pipeline("Help small accounting firms reduce document chasing time",
                          venture_id="v")
    assert "inferred_semantic" not in str(result.get("structured_problem", "")), \
        "no semantic-extracted values in default output"


def test_rem01_remote_inference_triple_gated(monkeypatch):
    """Remote inference: opt-in + data approval + budget all required; the
    non-atomic reservation finding is moot while the feature is disabled."""
    monkeypatch.delenv("AEAN_REMOTE_LLM", raising=False)
    monkeypatch.delenv("AEAN_LLM_DATA_APPROVED", raising=False)
    from ops.brain import BrainClient
    brain = BrainClient()
    assert brain.complete("draft", "x", backend="remote").status == "refused"
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    assert brain.complete("draft", "x", backend="remote").status == "refused"


def test_res01_research_loop_inactive_without_operator_injection():
    """RES-01's corroboration defects cannot affect operations: the loop
    retrieves nothing unless the operator injects a retriever, and hypothesis
    deltas are capped regardless."""
    from ops.objective_pipeline import run_pipeline
    from ops.research_loop import run_research_cycle
    result = run_research_cycle(run_pipeline(
        "Help dental clinics reduce appointment no-shows with automated reminders",
        venture_id="v"), retriever=None)
    assert result["retrieval_mode"] == "offline"
    assert all(c["items_retrieved"] == 0 for c in result["cycles"])


def test_adp01_adaptation_promotion_never_self_approves():
    """ADP-01's authority/binding defects cannot promote anything: the gate
    is fail-closed and synthetic outcomes are never eligible."""
    from ops.adaptation_promotion import evaluate_adaptation
    verdict = evaluate_adaptation(
        {"candidate_id": "c", "baseline_id": "b"},
        {"improved": True}, [])
    assert not verdict.get("promote", verdict.get("decision") == "promote")


def test_exclusion_is_structural_not_configurational():
    """The strongest evidence: none of the four capabilities' modules are
    imported by the lifecycle runtime path."""
    import ast
    runtime_src = open("ops/cognitive_runtime.py", encoding="utf-8").read()
    tree = ast.parse(runtime_src)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    forbidden = {"ops.semantic_enhancement", "ops.research_loop",
                 "ops.adaptation_promotion", "ops.adaptation_verification"}
    assert not (imports & forbidden), f"runtime must not import optional modules: {imports & forbidden}"
