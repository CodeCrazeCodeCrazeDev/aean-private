"""WS4 bounded research loop verification — synthetic retriever, offline discipline."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ops.objective_pipeline import run_pipeline
from ops.research_loop import (run_research_cycle, identify_gaps, compare_sources,
                               assess_quality, LOOP_VERSION)

OBJECTIVE = "Help small accounting firms reduce the time they spend chasing late client documents"


def pipeline():
    return run_pipeline(OBJECTIVE, venture_id="v-test")


def fake_retriever(query, limit):
    return [
        {"title": "Document collection survey", "url": "https://example.com/survey",
         "text": "Accounting firms report 30 percent of staff time is spent on document collection. 40 percent of clients submit late.",
         "source_class": "public_docs", "retrieved_at": 1700000000.0},
        {"title": "Workflow automation study", "url": "https://example.com/study",
         "text": "Automated reminders reduce collection time by 30 percent in small firms.",
         "source_class": "academic_preprints", "retrieved_at": 1700000000.0},
    ]


def test_offline_cycle_is_honest_about_no_evidence():
    result = run_research_cycle(pipeline(), retriever=None)
    assert result["status"] == "complete"
    assert result["retrieval_mode"] == "offline"
    for cycle in result["cycles"]:
        assert cycle["items_retrieved"] == 0
        assert "No evidence retrieved" in cycle["report"]
        assert cycle["quality"] == 0.0


def test_gaps_identified_and_classified():
    gaps = identify_gaps(pipeline())
    assert len(gaps) >= 3
    assert all("researchable_publicly" in g for g in gaps)
    # interview/observation requirements must NOT be marked publicly researchable
    non_public = [g for g in gaps if not g["researchable_publicly"]]
    assert len(non_public) >= 1  # customer observation is operator-only


def test_injected_retrieval_produces_cited_report():
    result = run_research_cycle(pipeline(), retriever=fake_retriever)
    assert result["retrieval_mode"] == "injected"
    cycle = result["cycles"][0]
    assert cycle["items_retrieved"] == 2
    assert "content sha256" in cycle["report"]
    assert "example.com/survey" in cycle["report"]
    assert cycle["quality"] > 0.0
    assert cycle["comparison"]["independent_sources"] == 2


def test_no_fabrication_path_empty_items_dropped():
    def empty_retriever(query, limit):
        return [{"title": "empty", "url": "", "text": ""},
                {"title": "blank", "url": "https://x.com", "text": "  "}]
    result = run_research_cycle(pipeline(), retriever=empty_retriever)
    for cycle in result["cycles"]:
        assert cycle["items_retrieved"] == 0


def test_contradiction_comparison_structure():
    items = [{"url": "a", "text_excerpt": "firms spend 30 percent of time",
              "content_sha256": "x", "title": "t", "source_class": "public_docs"},
             {"url": "b", "text_excerpt": "also 30 percent reported",
              "content_sha256": "y", "title": "t2", "source_class": "public_docs"}]
    comp = compare_sources(items)
    assert comp["independent_sources"] == 2
    assert comp["corroborated_by_multiple_sources"] >= 1
    assert "structural" in comp["note"]  # honest shallowness


def test_hypothesis_updates_bounded():
    class FakeEngine:
        def __init__(self):
            self.calls = []
        def update_evidence(self, hid, delta, **kw):
            self.calls.append((hid, delta, kw.get("kind")))
            return 0.55
    engine = FakeEngine()
    result = run_research_cycle(pipeline(), retriever=fake_retriever,
                                hypothesis_engine=engine, hypothesis_ids=[1])
    assert engine.calls
    for hid, delta, kind in engine.calls:
        assert abs(delta) <= 0.08  # desk research never dominates
        assert kind == "desk_research"


def test_next_action_policy_floors():
    result = run_research_cycle(pipeline(), retriever=None)
    for cycle in result["cycles"]:
        assert cycle["next_action"]["action"] in (
            "operator_assisted_retrieval", "deepen_retrieval",
            "hand_to_operator", "proceed_to_experiment_design")


def test_external_actions_zero_and_abstention():
    result = run_research_cycle(pipeline(), retriever=fake_retriever)
    assert result["external_actions"] == 0
    bad = run_research_cycle({"status": "abstained"})
    assert bad["status"] == "abstained"
    assert result["loop_version"] == LOOP_VERSION
