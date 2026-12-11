"""Tests for the research dependency graph validator."""
import copy

from scripts.research_dependency_graph import load_graph, summary, \
    validate_graph


def test_repository_graph_valid():
    assert validate_graph(load_graph()) == []


def test_unknown_edge_reference_fails():
    graph = load_graph()
    bad = copy.deepcopy(graph)
    bad["edges"].append({"from": "missing", "to": "missing2", "type": "x"})
    errors = validate_graph(bad)
    assert any("unknown from" in e for e in errors)
    assert any("unknown to" in e for e in errors)


def test_synthetic_diagnostic_cannot_claim_qualification():
    graph = load_graph()
    bad = copy.deepcopy(graph)
    target = next(h for h in bad["hypotheses"]
                  if h["research_class"] ==
                  "executable_using_small_synthetic_diagnostic_experiments")
    target["status"] = "qualified_for_real_economic_decisions"
    assert any("overclaims qualification" in e for e in validate_graph(bad))


def test_backlog_summary_reports_top_tasks():
    out = summary(load_graph())
    assert out["hypotheses"] >= 10
    assert out["top_backlog"][0] == "T-operator-license-access-clarification"
    assert out["unnecessary_serialization_found"] is True
