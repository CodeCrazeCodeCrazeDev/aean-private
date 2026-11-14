"""Verify AEAN's honest D01-D15 master-mandate completion record."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping

from ops.economic_model import evaluate_document
from scripts.ai_research_strategy import validate_strategy
from scripts.business_strategy import validate_business_strategy
from scripts.cognitive_architecture import validate_architecture
from scripts.continuous_improvement import validate_improvement
from scripts.enterprise_os import validate_enterprise_os
from scripts.entrepreneurial_qualification import validate_contract
from scripts.gate_a_participant_pack import validate_pack as validate_gate_a_pack
from scripts.gate_a_operator_intake import validate_intake as validate_gate_a_intake
from scripts.gate_a_review_inputs import validate_bundle as validate_gate_a_review_inputs
from scripts.gate_a_status import validate_status as validate_gate_a_status
from scripts.gate_a_technical_evidence import validate_receipt as validate_gate_a_technical
from scripts.goal_directives import validate_audit as validate_goal_directives
from scripts.mandate_adversarial_audit import verify_review
from scripts.mandate_roadmap import validate_roadmap
from scripts.market_opportunity import validate_market_opportunity
from scripts.marketplace_architecture import validate_marketplace
from scripts.minimum_viable_implementation import validate_mvi
from scripts.security_governance_compliance import validate_security


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/master_mandate_completion_v1.json"
PROTOCOL = "master-mandate-completion-v1"
DELIVERABLE_IDS = [f"D{number:02d}" for number in range(1, 16)]
ARTIFACT_STATUSES = {"specified", "bounded_implemented", "partial"}
VALIDATION_STATUSES = {"unvalidated", "synthetic_only", "internally_reviewed_only"}

Validator = Callable[[Mapping[str, Any]], dict[str, Any]]
VALIDATORS: dict[str, tuple[str, Validator]] = {
    "market-opportunity-v1": ("audit/market_opportunity_v1.json", validate_market_opportunity),
    "business-strategy-v1": ("audit/business_strategy_v1.json", validate_business_strategy),
    "entrepreneurial-qualification-v1": ("audit/entrepreneurial_qualification_v1.json", validate_contract),
    "cognitive-architecture-v1": ("audit/cognitive_architecture_v1.json", validate_architecture),
    "enterprise-os-v1": ("audit/enterprise_os_v1.json", validate_enterprise_os),
    "marketplace-architecture-v1": ("audit/marketplace_architecture_v1.json", validate_marketplace),
    "ai-research-strategy-v1": ("audit/ai_research_strategy_v1.json", validate_strategy),
    "continuous-improvement-v1": ("audit/continuous_improvement_v1.json", validate_improvement),
    "security-governance-compliance-v1": ("audit/security_governance_compliance_v1.json", validate_security),
    "mandate-roadmap-v1": ("audit/mandate_roadmap_v1.json", validate_roadmap),
    "minimum-viable-implementation-v1": ("audit/minimum_viable_implementation_v1.json", validate_mvi),
    "mandate-adversarial-review-v1": ("audit/mandate_adversarial_findings_v1.json", verify_review),
    "gate-a-technical-evidence-v1": ("audit/gate_a_technical_evidence_v1.json", validate_gate_a_technical),
    "gate-a-participant-pack-v1": ("templates/gate_a_participant_pack_v1.json", validate_gate_a_pack),
    "gate-a-operator-intake-v1": ("templates/gate_a_operator_intake_v1.json", validate_gate_a_intake),
    "gate-a-review-inputs-v1": ("templates/gate_a_review_inputs_v1.json", validate_gate_a_review_inputs),
    "gate-a-status-v1": ("audit/gate_a_status_v1.json", validate_gate_a_status),
    "goal-directives-v1": ("audit/goal_directives_v1.json", validate_goal_directives),
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_path(relative: str, errors: list[str], context: str) -> Path | None:
    candidate = (ROOT / relative).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError:
        errors.append(f"{context} path escapes repository: {relative}")
        return None
    if not candidate.is_file():
        errors.append(f"{context} path missing: {relative}")
        return None
    return candidate


def validate_completion(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("mandate_end_state_complete") is not False:
        errors.append("mandate end state cannot be marked complete")
    if data.get("zero_new_spending") is not True:
        errors.append("zero-new-spending boundary is missing")
    if data.get("external_actions_authorized") is not False:
        errors.append("completion audit cannot authorize external actions")

    rows = data.get("deliverables")
    if not isinstance(rows, list):
        rows = []
        errors.append("deliverables must be a list")
    ids = [row.get("id") for row in rows if isinstance(row, Mapping)]
    if ids != DELIVERABLE_IDS:
        errors.append("deliverables must contain ordered D01-D15 exactly once")

    validator_results: dict[str, Any] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            errors.append("deliverable row must be an object")
            continue
        deliverable = str(row.get("id", "unknown"))
        if not isinstance(row.get("title"), str) or not row["title"].strip():
            errors.append(f"{deliverable} title is missing")
        if row.get("artifact_status") not in ARTIFACT_STATUSES:
            errors.append(f"{deliverable} has invalid artifact status")
        if row.get("validation_status") not in VALIDATION_STATUSES:
            errors.append(f"{deliverable} has invalid validation status")
        if row.get("complete") is not False:
            errors.append(f"{deliverable} cannot be marked complete without missing proof")
        artifacts = row.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            errors.append(f"{deliverable} requires artifacts")
        else:
            for artifact in artifacts:
                if not isinstance(artifact, str) or not artifact:
                    errors.append(f"{deliverable} has invalid artifact path")
                else:
                    _safe_path(artifact, errors, deliverable)
        proof = row.get("missing_proof")
        if not isinstance(proof, list) or not proof or any(
                not isinstance(item, str) or not item.strip() for item in proof):
            errors.append(f"{deliverable} must retain explicit missing proof")
        declared_verifiers = []
        verifier = row.get("verifier")
        if verifier is not None:
            declared_verifiers.append(verifier)
        extra_verifiers = row.get("verifiers", [])
        if not isinstance(extra_verifiers, list) or any(
                not isinstance(item, str) or not item
                for item in extra_verifiers):
            errors.append(f"{deliverable} has invalid verifiers")
            extra_verifiers = []
        declared_verifiers.extend(extra_verifiers)
        if len(declared_verifiers) != len(set(declared_verifiers)):
            errors.append(f"{deliverable} has duplicate verifiers")
        for verifier in declared_verifiers:
            if verifier not in VALIDATORS:
                errors.append(f"{deliverable} has unknown verifier: {verifier}")
            elif verifier in validator_results:
                errors.append(f"duplicate verifier: {verifier}")
            else:
                path, function = VALIDATORS[verifier]
                source = _safe_path(path, errors, f"{deliverable} verifier")
                if source is not None:
                    result = function(_load(source))
                    validator_results[verifier] = result
                    if result.get("valid") is not True:
                        errors.append(f"{deliverable} source verifier failed")

    expected_validators = set(VALIDATORS)
    if set(validator_results) != expected_validators:
        missing = sorted(expected_validators - set(validator_results))
        if missing:
            errors.append("missing source verifiers: " + ",".join(missing))

    economic_input = _safe_path(
        "data/economics/software_selection_economic_model_v1.json", errors, "D08")
    economic_receipt = _safe_path(
        "evaluation/economic_model_v1/receipt.json", errors, "D08")
    economic_replay_valid = False
    if economic_input and economic_receipt:
        replay = evaluate_document(_load(economic_input))
        receipt = _load(economic_receipt)
        economic_replay_valid = replay == receipt
        if not economic_replay_valid:
            errors.append("D08 economic receipt does not replay")

    claims = data.get("program_claims")
    required_false = {
        "genuine_entrepreneurial_intelligence_proven",
        "universal_marketplace_launched",
        "enterprise_os_production_qualified",
        "learning_engine_production_qualified",
        "level_5_autonomy_qualified",
        "entry_segment_selected",
        "external_independent_review_completed",
        "gate_a_actual_evidence_complete",
        "paid_commerce_enabled",
        "scale_authorized",
    }
    required_zero = {
        "paying_customer_count", "real_outcome_count", "verified_offer_count",
        "qualified_phase_count", "consenting_owner_count",
    }
    if not isinstance(claims, Mapping):
        claims = {}
        errors.append("program_claims must be an object")
    for name in sorted(required_false):
        if claims.get(name) is not False:
            errors.append(f"unsupported program claim: {name}")
    for name in sorted(required_zero):
        if claims.get(name) != 0 or isinstance(claims.get(name), bool):
            errors.append(f"unsupported nonzero program count: {name}")

    decision = data.get("decision")
    expected_decision = {
        "program_status": "continue_bounded_research",
        "commercial_stage_ceiling": "research_pilot",
        "autonomy_ceiling": "level_1_decision_advisor",
        "next_gate": "one_consenting_customer_shadow_pilot_after_gate_a",
    }
    if not isinstance(decision, Mapping):
        errors.append("decision must be an object")
    else:
        for name, value in expected_decision.items():
            if decision.get(name) != value:
                errors.append(f"decision mismatch: {name}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "deliverable_count": len(rows),
        "complete_deliverable_count": sum(
            1 for row in rows if isinstance(row, Mapping) and row.get("complete") is True),
        "source_verifier_count": len(validator_results),
        "source_verifiers_valid": bool(validator_results) and all(
            result.get("valid") is True for result in validator_results.values()),
        "economic_replay_valid": economic_replay_valid,
        "mandate_end_state_complete": False,
        "scale_authorized": False,
        "next_gate": expected_decision["next_gate"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "show"), nargs="?", default="verify")
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = _load(args.contract)
    result = data if args.command == "show" else validate_completion(data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
