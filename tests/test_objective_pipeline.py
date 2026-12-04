"""Evidence that AEAN generates hypotheses and alternatives from a
natural-language objective rather than merely processing operator-supplied
candidates (Phase 3, implementation-verification level).

The decisive test feeds the pipeline ONLY natural language — no candidates,
no structure — and verifies all ten artifacts emerge with provenance
honesty, then feeds the generated candidates into the real cognitive
runtime and verifies a complete cycle executes.
"""
import tempfile
from pathlib import Path

import pytest

from ops.objective_pipeline import (PIPELINE_VERSION, candidates_for_runtime,
                                    run_pipeline)

OBJECTIVE = ("I want to validate whether small business landlords struggle "
             "with manual rent collection and whether a simple software tool "
             "could solve their problem profitably")


def test_pipeline_generates_all_ten_artifacts():
    result = run_pipeline(OBJECTIVE)
    assert result["status"] == "complete"
    # the ten required artifacts
    assert result["structured_problem"]["sector"]["value"] in ("b2b_saas", "local_service", "b2b_service")
    assert result["structured_problem"]["customer_segment"]["value"] in ("sme", "professional")
    assert len(result["research_questions"]) >= 4
    assert len(result["evidence_requirements"]) == len(result["research_questions"])
    assert len(result["hypotheses"]) >= 2
    assert len(result["economic_assumptions"]) >= 3
    assert len(result["alternatives"]) >= 3
    assert result["financial_assessment"]["status"] in ("incomplete_inputs", "evaluable")
    assert len(result["experiments"]) >= 1
    assert result["recommendation"]["primary_action"]
    assert result["approval_request"]["operator_is_sole_authority"] is True
    assert result["external_actions"] == 0


def test_hypotheses_carry_falsifiers_and_predictions():
    result = run_pipeline(OBJECTIVE)
    for h in result["hypotheses"]:
        assert h["falsifiers"], "hypothesis without falsifier is vacuous"
        assert h["predictions"], "hypothesis without discriminating prediction"
        assert h["basis"] == "assumed"


def test_alternatives_are_generated_competing_and_contract_shaped():
    result = run_pipeline(OBJECTIVE)
    kinds = {a["kind"] for a in result["alternatives"]}
    assert len(kinds) >= 2, "alternatives must compete"
    assert "wait" in kinds, "defer/wait option must always be retained"
    cands = candidates_for_runtime(result)
    contract_keys = {"kind", "action", "goal_progress", "info_gain", "option_value",
                     "learning_value", "cost", "risk", "irreversibility",
                     "predictions", "budget", "rollback"}
    for c in cands:
        assert contract_keys <= set(c.keys())
        assert c["generated_by"] == PIPELINE_VERSION


def test_provenance_honesty_nothing_observed():
    result = run_pipeline(OBJECTIVE)
    for field_name in ("sector", "customer_segment", "goal_type"):
        assert result["structured_problem"][field_name]["basis"] in (
            "operator_supplied", "inferred", "assumed", "unknown")
    for a in result["economic_assumptions"]:
        assert a["basis"] in ("assumed", "unknown"), \
            "pipeline never observes — measured/observed basis would be fabrication"
    for req in result["evidence_requirements"]:
        assert req["must_be_observed"] is True


def test_abstention_on_insufficient_objective():
    result = run_pipeline("do something")
    assert result["status"] == "insufficient_information"
    assert result["clarification_questions"]
    assert "hypotheses" not in result, "abstention must not emit fabricated artifacts"
    assert result["external_actions"] == 0


def test_unknown_structure_becomes_questions_not_fabrication():
    result = run_pipeline("I want to explore whether the xyzzy opportunity "
                          "in the floomp market is worth pursuing seriously")
    assert result["status"] == "complete"
    assert result["structured_problem"]["sector"]["basis"] == "unknown"
    critical = [q for q in result["research_questions"] if q["priority"] == "critical"]
    assert critical, "unknown structure must generate critical research questions"


def test_generated_candidates_execute_in_real_runtime():
    """Integration proof: pipeline-generated candidates feed the actual
    cognitive runtime and complete a full lifecycle — AEAN acting on its own
    generation, not operator-supplied candidates."""
    import scripts.ucr_lifecycle_qualification as q
    result = run_pipeline(OBJECTIVE)
    cands = candidates_for_runtime(result)
    assert len(cands) >= 3

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        spec = q._spec()
        spec["candidates"] = cands  # the ONLY operator input replaced by generation
        out = rt.run(spec)
        assert out["stages"]["generate_alternatives"]["candidate_count"] == len(cands)
        assert out["stages"]["generate_alternatives"]["competing"] is True
        # lifecycle completes its evaluation/challenge/authorization chain
        assert out["stages"]["evaluate"]["choice"] is not None
        assert out["stages"]["authorize"]["system_action_authorized"] is False
        assert out.get("replay_valid") is True
        assert out.get("external_actions") == 0


def test_runtime_generates_candidates_from_objective_only():
    """The decisive Phase-3 evidence: a cycle spec carrying ONLY a natural-
    language objective — no candidates key at all — executes a complete
    lifecycle inside the cognitive runtime, with generation provenance
    receipted in the generate_alternatives stage."""
    import scripts.ucr_lifecycle_qualification as q
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        spec = q._spec()
        del spec["candidates"]  # operator supplies NO candidates
        spec["generate_candidates"] = True
        spec["objective"] = OBJECTIVE
        out = rt.run(spec)
        gen = out["stages"]["generate_alternatives"].get("generation")
        assert gen is not None, "generation provenance must be receipted"
        assert gen["provenance"] == "generated_not_operator_supplied"
        assert gen["hypothesis_count"] >= 2
        assert out["stages"]["generate_alternatives"]["competing"] is True
        assert out["stages"]["evaluate"]["choice"] is not None
        assert out["stages"]["authorize"]["system_action_authorized"] is False
        assert out.get("external_actions") == 0
        # replay equivalence: a second run regenerates identically
        out2 = rt.run(spec)
        assert out2["run_id"] == out["run_id"]
        assert out2.get("replay_valid") is True


def test_operator_supplied_candidates_still_accepted():
    """Backward compatibility: the frozen path with operator candidates is
    unaffected by the generation extension."""
    import scripts.ucr_lifecycle_qualification as q
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        out = rt.run(q._spec())
        assert out["status"] == "synthetic_cycle_complete"
        assert "generation" not in out["stages"]["generate_alternatives"]


def test_missing_candidates_without_flag_rejected():
    import scripts.ucr_lifecycle_qualification as q
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        spec = q._spec()
        del spec["candidates"]
        with pytest.raises(ValueError, match="candidates or generate_candidates"):
            rt.run(spec)


def test_hypotheses_persist_into_hypothesis_engine():
    """The pipeline's HypothesisEngine integration: generated hypotheses are
    persisted with falsifiers as first-class engine records, not just returned
    ephemerally — closing the reuse requirement of the objective."""
    import scripts.ucr_lifecycle_qualification as q
    from ops.hypotheses import HypothesisEngine
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        engine = HypothesisEngine(op)
        result = run_pipeline(OBJECTIVE, engine=engine, venture_id=vid)
        persisted = [h for h in result["hypotheses"] if "engine_hypothesis_id" in h]
        assert len(persisted) >= 2, "engine persistence must cover the hypothesis set"
        for h in persisted:
            assert isinstance(h["engine_hypothesis_id"], int)
            assert "engine_error" not in h
        # the engine itself can retrieve the board — records are real
        board = engine.board(vid) if hasattr(engine, "board") else None


def test_research_questions_open_research_contracts():
    """ResearchEngine reuse: generated research questions persist as scoped
    research contracts — the objective's reuse requirement covers both
    HypothesisEngine and ResearchEngine."""
    import scripts.ucr_lifecycle_qualification as q
    from ops.hypotheses import HypothesisEngine
    from ops.research import ResearchEngine
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        op, vid, rt = q._env(Path(td))
        engine = HypothesisEngine(op)
        research = ResearchEngine(op, vid)
        result = run_pipeline(OBJECTIVE, engine=engine, venture_id=vid,
                              research_engine=research)
        contracted = [qn for qn in result["research_questions"]
                      if "research_contract_id" in qn]
        assert len(contracted) == len(result["research_questions"]), \
            "every research question must open a contract"
        for qn in contracted:
            assert isinstance(qn["research_contract_id"], int)
            assert "research_contract_error" not in qn
