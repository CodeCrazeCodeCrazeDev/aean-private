"""Validate the bottleneck-driven architecture research registry."""
from __future__ import annotations

import argparse
import json
import os
import sys

REGISTRY = os.path.join("NEURAL_ARCHITECTURE_RESEARCH",
                        "BOTTLENECK_ARCHITECTURE_REGISTRY.json")
REQUIRED_CAPABILITIES = {
    "economic_state_representation", "uncertainty_estimation",
    "temporal_dynamics", "long_horizon_planning", "causal_inference",
    "counterfactual_reasoning", "memory_knowledge_retention",
    "continual_learning", "multi_agent_coordination",
    "stakeholder_aware_optimization",
}
REQUIRED_FAMILIES = {
    "structured_statistical_world_model", "recurrent_latent_state_model",
    "neuro_symbolic_economic_reasoning",
    "compact_pretrained_economic_representation",
    "probabilistic_neural_state_transition", "causal_representation_learning",
    "hierarchical_economic_decision_model",
    "memory_augmented_economic_reasoning", "adaptive_computation_architecture",
}
CLASSES = {
    "immediately_executable", "executable_with_legitimate_public_data",
    "executable_using_small_synthetic_diagnostic_experiments",
    "dependent_on_real_world_decision_outcome_evidence",
    "dependent_on_external_reviewers", "dependent_on_additional_compute",
    "dependent_on_operator_authorization",
}
EVIDENCE_LABELS = {"MEASURED", "REPO", "USER", "EST", "NOT RUN"}


def load_registry(path=REGISTRY):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate_registry(reg: dict) -> list[str]:
    errors = []
    if reg.get("registry_id") != "bottleneck-architecture-registry-v1":
        errors.append("unexpected registry_id")
    if reg.get("program_qualification_status") != "NO_QUALIFIED_ARCHITECTURE":
        errors.append("qualification status drifted")
    boundary = reg.get("qualification_boundary", {})
    if boundary.get("entries_are_hypotheses_not_approved_implementation_targets") is not True:
        errors.append("hypothesis/implementation boundary missing")
    if boundary.get("simple_or_deterministic_solution_must_be_rejected_before_neural_complexity") is not True:
        errors.append("simple-mechanism-first rule missing")

    caps = reg.get("capability_bottlenecks", [])
    cap_ids = [c.get("capability_id") for c in caps]
    if set(cap_ids) != REQUIRED_CAPABILITIES:
        errors.append("capability coverage mismatch")
    if len(cap_ids) != len(set(cap_ids)):
        errors.append("duplicate capability_id")
    for cap in caps:
        cid = cap.get("capability_id", "<missing>")
        if cap.get("permitted_research_class") not in CLASSES:
            errors.append(f"{cid} invalid research class")
        if not cap.get("simple_or_data_resolution"):
            errors.append(f"{cid} missing simple/data resolution")
        if not cap.get("next_validated_step"):
            errors.append(f"{cid} missing next validated step")
        for ev in cap.get("measured_evidence", []):
            if ev.get("label") not in EVIDENCE_LABELS:
                errors.append(f"{cid} invalid evidence label {ev.get('label')}")

    fams = reg.get("candidate_families", [])
    fam_ids = [f.get("family_id") for f in fams]
    if set(fam_ids) != REQUIRED_FAMILIES:
        errors.append("candidate family coverage mismatch")
    if len(fam_ids) != len(set(fam_ids)):
        errors.append("duplicate family_id")
    priorities = [f.get("priority") for f in fams]
    if len(priorities) != len(set(priorities)) or \
            any(not isinstance(p, int) for p in priorities):
        errors.append("candidate priorities are not unique integers")
    capset = set(cap_ids)
    for fam in fams:
        fid = fam.get("family_id", "<missing>")
        if fam.get("permitted_research_class") not in CLASSES:
            errors.append(f"{fid} invalid research class")
        if fam.get("formal_neural_candidate") is True and \
                "approved" in str(fam.get("status", "")).lower():
            errors.append(f"{fid} appears approved rather than hypothetical")
        for cid in fam.get("targeted_bottlenecks", []):
            if cid not in capset:
                errors.append(f"{fid} targets unknown bottleneck {cid}")
        if not fam.get("next_falsifiable_hypothesis"):
            errors.append(f"{fid} missing falsifiable hypothesis")
    if not reg.get("selection_rules"):
        errors.append("selection rules missing")
    if not reg.get("do_not_do"):
        errors.append("do_not_do guardrails missing")
    return errors


def summary(reg: dict) -> dict:
    return {
        "registry_id": reg.get("registry_id"),
        "capabilities": len(reg.get("capability_bottlenecks", [])),
        "candidate_families": len(reg.get("candidate_families", [])),
        "highest_value_unblocked": reg.get("highest_value_unblocked_research_direction", {}).get("task"),
        "top_candidate": reg.get("candidate_families", [{}])[0].get("family_id"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["validate", "summary"])
    ap.add_argument("--registry", default=REGISTRY)
    args = ap.parse_args(argv)
    reg = load_registry(args.registry)
    if args.command == "summary":
        print(json.dumps(summary(reg), indent=2, sort_keys=True))
        return 0
    errors = validate_registry(reg)
    print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
