"""Validate AEAN's D05 as-built cognitive architecture contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/cognitive_architecture_v1.json"
PROTOCOL = "cognitive-architecture-v1"
COMPONENT_IDS = (
    "perception_observation", "world_model", "self_model", "memory",
    "reasoning_hypotheses", "forecasting", "planning_decision",
    "experimentation", "metacognition",
)
CONTRACT_IDS = {
    "source-snapshot-v1", "observation-v1", "business-state-v1",
    "capability-measurement-v1", "hypothesis-set-v1", "forecast-v1",
    "decision-proposal-v1", "experiment-spec-v1", "outcome-record-v1",
    "challenge-finding-v1",
}
EVIDENCE_FIELDS = {
    "claim", "subject", "source", "event_time", "retrieval_time",
    "units", "ownership", "provenance", "verification_status",
    "uncertainty", "expiry", "dependent_conclusions",
}
COMPONENT_FIELDS = {
    "id", "name", "responsibility", "implementation_status",
    "current_implementations", "inputs", "outputs",
    "authoritative_records", "execution_authority", "failure_handling",
    "known_limits",
}
MANDATORY_EDGES = {
    ("outside_sources", "perception_observation"),
    ("perception_observation", "memory"),
    ("memory", "reasoning_hypotheses"),
    ("world_model", "forecasting"),
    ("forecasting", "planning_decision"),
    ("planning_decision", "experimentation"),
    ("experimentation", "kernel"),
    ("kernel", "experimentation"),
    ("experimentation", "memory"),
    ("experimentation", "self_model"),
    ("experimentation", "metacognition"),
    ("operator", "kernel"),
}
EXTERNAL_NODES = {"outside_sources", "kernel", "operator"}


def validate_architecture(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported cognitive architecture protocol")
    if data.get("external_actions_authorized") is not False:
        errors.append("architecture document cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("architecture must preserve zero new spending")
    evidence = data.get("evidence_contract")
    if not isinstance(evidence, Mapping):
        errors.append("evidence contract is missing")
    else:
        if set(evidence.get("fields", [])) != EVIDENCE_FIELDS:
            errors.append("evidence contract fields are incomplete or incompatible")
        for gate in ("provenance_separate_from_verification",
                     "repetition_does_not_verify", "citation_does_not_verify",
                     "worker_agreement_does_not_verify",
                     "simulation_does_not_verify", "unknown_distinct_from_zero",
                     "copied_evidence_distinct_from_independent_observation",
                     "corrections_invalidate_dependents"):
            if evidence.get(gate) is not True:
                errors.append(f"evidence invariant missing: {gate}")
    contracts = data.get("interface_contracts")
    found_contracts = set()
    if not isinstance(contracts, list):
        errors.append("interface contracts must be a list")
        contracts = []
    for contract in contracts:
        if not isinstance(contract, Mapping) or not isinstance(contract.get("id"), str):
            errors.append("invalid interface contract")
            continue
        if contract["id"] in found_contracts:
            errors.append("duplicate interface contract")
        found_contracts.add(contract["id"])
        if not isinstance(contract.get("fields"), list) or not contract["fields"]:
            errors.append(f"interface {contract['id']} requires fields")
        if not isinstance(contract.get("binding_status"), str) or not contract["binding_status"]:
            errors.append(f"interface {contract['id']} requires binding status")
    if found_contracts != CONTRACT_IDS:
        errors.append("interface contract set does not match D05")
    components = data.get("components")
    if not isinstance(components, list):
        errors.append("components must be a list")
        components = []
    ids = []
    missing_paths = []
    for component in components:
        if not isinstance(component, Mapping):
            errors.append("component must be an object")
            continue
        missing = COMPONENT_FIELDS - set(component)
        if missing:
            errors.append(f"component {component.get('id')} missing: {sorted(missing)}")
            continue
        ids.append(component["id"])
        if component["execution_authority"] != "none":
            errors.append(f"cognitive component {component['id']} self-grants authority")
        for field in ("current_implementations", "inputs", "outputs",
                      "authoritative_records", "failure_handling", "known_limits"):
            if not isinstance(component[field], list) or not component[field]:
                errors.append(f"component {component['id']} requires non-empty {field}")
        for rel in component["current_implementations"]:
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"component {component['id']} path escapes repository")
                continue
            if not path.exists():
                missing_paths.append(rel)
    if tuple(ids) != COMPONENT_IDS:
        errors.append("components must exactly match the ordered D05 architecture")
    if len(ids) != len(set(ids)):
        errors.append("component ids must be unique")
    if missing_paths:
        errors.append("implementation paths missing: " + ", ".join(sorted(missing_paths)))
    edges = data.get("edges")
    edge_pairs = set()
    valid_nodes = set(COMPONENT_IDS) | EXTERNAL_NODES
    if not isinstance(edges, list):
        errors.append("edges must be a list")
        edges = []
    for edge in edges:
        if not isinstance(edge, Mapping):
            errors.append("edge must be an object")
            continue
        source, target = edge.get("from"), edge.get("to")
        if source not in valid_nodes or target not in valid_nodes:
            errors.append(f"edge uses unknown node: {source}->{target}")
        if not all(isinstance(edge.get(k), str) and edge[k]
                   for k in ("artifact", "mode")):
            errors.append(f"edge {source}->{target} lacks artifact or mode")
        edge_pairs.add((source, target))
    missing_edges = MANDATORY_EDGES - edge_pairs
    if missing_edges:
        errors.append("mandatory cognitive flow edges missing: " +
                      ", ".join(f"{a}->{b}" for a, b in sorted(missing_edges)))
    kernel = data.get("kernel_boundary")
    if not isinstance(kernel, Mapping):
        errors.append("kernel boundary is missing")
    else:
        for gate in ("independent_from_cognitive_components",
                     "unknown_cost_fails_closed", "idempotent_execution_required",
                     "cancellation_required"):
            if kernel.get(gate) is not True:
                errors.append(f"kernel gate missing: {gate}")
        for gate in ("cognitive_components_can_grant_authority",
                     "learning_can_modify_policy_or_financial_permissions",
                     "outside_content_can_grant_authority"):
            if kernel.get(gate) is not False:
                errors.append(f"kernel prohibition missing: {gate}")
        implementation = kernel.get("implementation")
        if not isinstance(implementation, str) or not (root / implementation).exists():
            errors.append("kernel implementation path is missing")
        if not isinstance(kernel.get("protected_actions"), list) or \
                len(kernel["protected_actions"]) < 10:
            errors.append("protected action set is incomplete")
    simulation = data.get("simulation_boundary")
    if not isinstance(simulation, Mapping) or not all(
            value is True for value in simulation.values()):
        errors.append("simulation/observation boundary is incomplete")
    gaps = data.get("integration_gaps")
    if not isinstance(gaps, list) or not gaps:
        errors.append("integration gaps are missing")
    current = data.get("current_decision")
    if not isinstance(current, Mapping):
        errors.append("current architecture decision is missing")
    else:
        for unsupported in ("real_domain_world_model_calibrated",
                            "complete_cognitive_integration",
                            "general_intelligence_supported",
                            "scale_authorized"):
            if current.get(unsupported) is not False:
                errors.append(f"unsupported architecture claim: {unsupported}")
    return {
        "protocol_id": PROTOCOL, "valid": not errors, "errors": errors,
        "component_count": len(components),
        "interface_contract_count": len(contracts),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "all_cognitive_components_advisory": all(
            isinstance(row, Mapping) and row.get("execution_authority") == "none"
            for row in components),
        "kernel_independent": isinstance(kernel, Mapping) and
            kernel.get("independent_from_cognitive_components") is True,
        "real_domain_world_model_calibrated": False,
        "complete_cognitive_integration": False,
        "scale_authorized": False,
        "external_actions_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--architecture", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.architecture.read_text(encoding="utf-8"))
    result = validate_architecture(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
