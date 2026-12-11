"""Validate and summarize the AEAN research dependency graph.

The graph is a coordination artifact: it distinguishes exploratory
work from formal architecture qualification and prevents one blocker
from being propagated more broadly than the evidence warrants.

    PYTHONPATH=. python scripts/research_dependency_graph.py validate
    PYTHONPATH=. python scripts/research_dependency_graph.py summary
"""
import argparse
import json
import os
import sys

GRAPH = os.path.join("NEURAL_ARCHITECTURE_RESEARCH",
                     "RESEARCH_DEPENDENCY_GRAPH.json")
CLASSES = {
    "immediately_executable",
    "executable_with_legitimate_public_data",
    "executable_using_small_synthetic_diagnostic_experiments",
    "dependent_on_real_world_decision_outcome_evidence",
    "dependent_on_external_reviewers",
    "dependent_on_additional_compute",
    "dependent_on_operator_authorization",
}
REQUIRED_TOP = [
    "graph_id", "baseline_commit", "program_qualification_status",
    "qualification_boundary", "blockers", "hypotheses", "dependencies",
    "edges", "serialization_review", "ranked_backlog",
]


def load_graph(path=GRAPH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate_graph(graph):
    errors = []
    for key in REQUIRED_TOP:
        if key not in graph:
            errors.append(f"missing top-level key {key}")
    if graph.get("graph_id") != "research-dependency-graph-v1":
        errors.append("unexpected graph_id")
    if graph.get("program_qualification_status") != \
            "NO_QUALIFIED_ARCHITECTURE":
        errors.append("qualification status drifted from recovered state")
    qb = graph.get("qualification_boundary", {})
    if qb.get("exploratory_experiments_are_not_qualification") is not True:
        errors.append("exploratory/qualification boundary missing")
    if qb.get("synthetic_success_is_not_real_world_economic_intelligence") \
            is not True:
        errors.append("synthetic/real boundary missing")

    blockers = graph.get("blockers", [])
    bids = [b.get("blocker_id") for b in blockers]
    if len(bids) != len(set(bids)):
        errors.append("duplicate blocker_id")
    bidset = set(bids)

    hypotheses = graph.get("hypotheses", [])
    hids = [h.get("hypothesis_id") for h in hypotheses]
    if len(hids) != len(set(hids)):
        errors.append("duplicate hypothesis_id")
    hidset = set(hids)
    for h in hypotheses:
        hid = h.get("hypothesis_id", "<missing>")
        if h.get("research_class") not in CLASSES:
            errors.append(f"{hid} invalid research_class")
        for bid in h.get("blockers", []):
            if bid not in bidset:
                errors.append(f"{hid} references unknown blocker {bid}")
        status_text = h.get("status", "")
        if ("qualification" in status_text or "qualified" in status_text) and \
                h.get("research_class") == \
                "executable_using_small_synthetic_diagnostic_experiments":
            errors.append(f"{hid} synthetic diagnostic overclaims qualification")

    deps = graph.get("dependencies", [])
    dids = [d.get("dependency_id") for d in deps]
    if len(dids) != len(set(dids)):
        errors.append("duplicate dependency_id")
    didset = set(dids)
    for h in hypotheses:
        for did in h.get("dependencies", []):
            if did not in didset:
                errors.append(
                    f"{h.get('hypothesis_id')} references unknown dependency {did}")

    ids = bidset | hidset | didset
    for e in graph.get("edges", []):
        for key in ("from", "to", "type"):
            if key not in e:
                errors.append(f"edge missing {key}: {e}")
        if e.get("from") not in ids:
            errors.append(f"edge unknown from {e.get('from')}")
        if e.get("to") not in ids:
            errors.append(f"edge unknown to {e.get('to')}")

    backlog = graph.get("ranked_backlog", [])
    ranks = [x.get("rank") for x in backlog]
    if sorted(ranks) != ranks or len(ranks) != len(set(ranks)):
        errors.append("ranked_backlog ranks are not unique ascending order")
    for item in backlog:
        if item.get("hypothesis_id") not in hidset:
            errors.append(
                f"backlog item references unknown hypothesis {item.get('hypothesis_id')}")
        if item.get("class") not in CLASSES:
            errors.append(f"backlog item {item.get('task_id')} invalid class")
    if not graph.get("serialization_review", {}).get("findings"):
        errors.append("serialization review has no findings")
    return errors


def summary(graph):
    by_class = {}
    for h in graph.get("hypotheses", []):
        key = h.get("research_class", "unknown")
        by_class[key] = by_class.get(key, 0) + 1
    return {
        "graph_id": graph.get("graph_id"),
        "program_qualification_status": graph.get(
            "program_qualification_status"),
        "hypotheses": len(graph.get("hypotheses", [])),
        "blockers": len(graph.get("blockers", [])),
        "research_classes": by_class,
        "top_backlog": [x.get("task_id")
                        for x in graph.get("ranked_backlog", [])[:3]],
        "unnecessary_serialization_found": graph.get(
            "serialization_review", {}).get("unnecessary_serialization_found"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["validate", "summary"])
    ap.add_argument("--graph", default=GRAPH)
    args = ap.parse_args(argv)
    graph = load_graph(args.graph)
    if args.command == "summary":
        print(json.dumps(summary(graph), indent=2))
        return 0
    errors = validate_graph(graph)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"valid": True, "errors": []}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
