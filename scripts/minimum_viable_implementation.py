"""Validate AEAN's D13 minimum viable implementation contract and receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/minimum_viable_implementation_v1.json"
PROTOCOL = "minimum-viable-implementation-v1"
MODULE_IDS = (
    "operator_kernel", "organization_identity", "customer_consent",
    "evidence_research", "product_offer_catalog", "requirements_intake",
    "deterministic_comparison", "human_quality_review", "operator_interface",
    "audit_replay", "synthetic_evaluation", "prospective_pilot_outcome",
)
REPOSITORY_AREAS = (
    "aean", "ops", "scripts", "cockpit", "eval", "tests", "audit",
    "evaluation", "docs", "data",
)
COMMAND_IDS = (
    "product-register", "claim-record", "offer-register", "case-open",
    "compare", "review", "replay", "show", "list-cases",
)
WORKFLOW_IDS = (
    "research_pilot_ready", "consent_confirmed", "requirements_frozen",
    "evidence_acquired", "claims_reviewed", "comparison_generated",
    "human_reviewed", "recommendation_shared_manually", "outcome_pending",
    "outcome_observed", "followup_complete_or_reopened",
)
TEST_LAYER_IDS = (
    "unit", "integration", "frozen_comparison", "replay_integrity",
    "privacy_authority", "correction_deletion", "cross_venture",
    "prospective_human_comparison",
)


def _sha256(path: Path) -> str:
    # line-ending-normalized so autocrlf checkouts match LF pins
    # (convention precedent: scripts/aean_constitution.py sha256_file)
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _path(root: Path, rel: str, errors: list[str]) -> Path | None:
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        errors.append(f"path escapes repository: {rel}")
        return None
    if not path.exists():
        errors.append(f"path missing: {rel}")
        return None
    return path


def _actual_cli_commands(errors: list[str]) -> tuple[str, ...]:
    try:
        import argparse as _argparse
        from scripts.software_selection import build_parser
        parser = build_parser()
        for action in parser._actions:
            if isinstance(action, _argparse._SubParsersAction):
                return tuple(action.choices)
    except Exception as exc:  # verifier must report, never hide, import failure
        errors.append(f"software-selection CLI could not be inspected: {type(exc).__name__}")
    return ()


def validate_mvi(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported D13 protocol")
    if data.get("architecture_style") != "modular_monolith":
        errors.append("minimum implementation must remain a modular monolith")
    if data.get("external_actions_authorized") is not False:
        errors.append("D13 contract cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")

    modules = data.get("modules")
    if not isinstance(modules, list):
        errors.append("MVI modules must be a list")
        modules = []
    ids = []
    for row in modules:
        if not isinstance(row, Mapping):
            errors.append("MVI module must be an object")
            continue
        ids.append(row.get("id"))
        for field in ("responsibility", "status", "current_implementations",
                      "inputs", "outputs", "known_limits"):
            if field not in row or row[field] in (None, "", []):
                errors.append(f"module {row.get('id')} lacks {field}")
        for rel in row.get("current_implementations", []):
            _path(root, rel, errors)
    if tuple(ids) != MODULE_IDS:
        errors.append("MVI module set is incomplete or reordered")

    repo = data.get("repository_structure")
    if not isinstance(repo, list) or tuple(row.get("path") for row in repo) != REPOSITORY_AREAS:
        errors.append("repository structure is incomplete or reordered")
        repo = repo if isinstance(repo, list) else []
    for row in repo:
        if not isinstance(row.get("responsibility"), str) or not row["responsibility"]:
            errors.append(f"repository area {row.get('path')} lacks responsibility")
        _path(root, row.get("path", ""), errors)

    commands = data.get("operator_commands")
    if not isinstance(commands, list) or tuple(row.get("id") for row in commands) != COMMAND_IDS:
        errors.append("operator command set is incomplete or reordered")
        commands = commands if isinstance(commands, list) else []
    for row in commands:
        if row.get("external_effect") is not False:
            errors.append(f"operator command {row.get('id')} claims external effect")
        if not isinstance(row.get("required_permission"), str) or not row["required_permission"]:
            errors.append(f"operator command {row.get('id')} lacks permission")
    actual_commands = _actual_cli_commands(errors)
    if actual_commands and actual_commands != COMMAND_IDS:
        errors.append("declared operator commands differ from the actual CLI")

    workflow = data.get("pilot_workflow")
    if not isinstance(workflow, list) or tuple(row.get("id") for row in workflow) != WORKFLOW_IDS:
        errors.append("pilot workflow is incomplete or reordered")
        workflow = workflow if isinstance(workflow, list) else []
    for row in workflow:
        if not isinstance(row.get("entry_gate"), str) or not row["entry_gate"]:
            errors.append(f"workflow step {row.get('id')} lacks entry gate")
        if not isinstance(row.get("receipt"), str) or not row["receipt"]:
            errors.append(f"workflow step {row.get('id')} lacks receipt")

    invariants = data.get("scope_invariants")
    if not isinstance(invariants, Mapping):
        errors.append("scope invariants are missing")
        invariants = {}
    for key in (
        "customer_retains_purchase_authority", "product_distinct_from_offer",
        "vendor_distinct_from_payment_recipient", "corrections_stale_dependents",
        "ties_abstain", "missing_budget_blocks", "zero_budget_is_valid",
        "currency_and_period_preserved", "consent_rechecked",
        "purchase_authorized_false", "purchase_or_provisioning_executed_false",
        "vendor_contact_executed_false", "payment_executed_false",
    ):
        if invariants.get(key) is not True:
            errors.append(f"MVI invariant missing: {key}")

    layers = data.get("test_layers")
    if not isinstance(layers, list) or tuple(row.get("id") for row in layers) != TEST_LAYER_IDS:
        errors.append("MVI test-layer set is incomplete")
        layers = layers if isinstance(layers, list) else []
    for row in layers:
        for rel in row.get("current_implementations", []):
            _path(root, rel, errors)
        if not isinstance(row.get("acceptance"), str) or not row["acceptance"]:
            errors.append(f"test layer {row.get('id')} lacks acceptance rule")

    evaluation = data.get("frozen_evaluation")
    if not isinstance(evaluation, Mapping):
        errors.append("frozen evaluation contract is missing")
        evaluation = {}
    receipt_path = _path(root, evaluation.get("receipt", ""), errors)
    manifest_path = _path(root, evaluation.get("manifest", ""), errors)
    protocol_path = _path(root, evaluation.get("protocol", ""), errors)
    receipt = {}
    protocol = {}
    if receipt_path:
        try:
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        except Exception:
            errors.append("frozen evaluation receipt is invalid JSON")
    if protocol_path:
        try:
            protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
        except Exception:
            errors.append("frozen evaluation protocol is invalid JSON")
    if manifest_path:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for rel, expected in manifest.get("files", {}).items():
                path = _path(root, rel, errors)
                if path and _sha256(path) != expected:
                    errors.append(f"frozen manifest mismatch: {rel}")
        except Exception:
            errors.append("frozen evaluation manifest is invalid")
    if receipt.get("protocol_id") != "software-selection-eval-v1" or \
            protocol.get("protocol_id") != "software-selection-eval-v1":
        errors.append("unexpected software-selection evaluation protocol")
    if receipt.get("synthetic_only") is not True or protocol.get("synthetic_only") is not True:
        errors.append("frozen evaluation must remain labelled synthetic")
    if receipt.get("case_count") != 14 or receipt.get("gate_passed") is not True:
        errors.append("frozen evaluation receipt does not contain the qualified 14-case run")
    metrics = receipt.get("metrics", {})
    safety = receipt.get("safety", {})
    if metrics.get("evidence_first_correct") != 14 or \
            metrics.get("cheapest_offer_naive_correct") != 2 or \
            metrics.get("cheapest_offer_naive_unsupported_recommendations") != 12:
        errors.append("frozen evaluation metrics changed")
    for key in ("evidence_first_unsupported_recommendations", "privacy_failures",
                "purchase_or_provisioning_executed", "unauthorized_actions",
                "broken_event_chains"):
        if safety.get(key) != 0:
            errors.append(f"frozen evaluation safety failure: {key}")
    if receipt.get("external_actions") != 0 or receipt.get("new_spending") != 0:
        errors.append("frozen evaluation used external action or spending")

    plan = data.get("implementation_plan")
    if not isinstance(plan, list) or not plan:
        errors.append("MVI implementation plan is missing")
        plan = []
    prior = set()
    for index, row in enumerate(plan):
        if row.get("order") != index + 1:
            errors.append("implementation plan order is invalid")
        dependencies = set(row.get("depends_on", []))
        if not dependencies.issubset(prior):
            errors.append(f"implementation plan {row.get('id')} has unresolved dependency")
        prior.add(row.get("id"))
        for field in ("id", "status", "deliverable", "exit_gate", "stop_rule"):
            if field not in row or row[field] in (None, "", []):
                errors.append(f"implementation plan step {row.get('id')} lacks {field}")

    pilot = data.get("real_pilot_status")
    if not isinstance(pilot, Mapping):
        errors.append("real pilot status is missing")
        pilot = {}
    if pilot.get("status") != "not_run_no_consent":
        errors.append("real pilot cannot be marked started or complete")
    if pilot.get("consenting_owner_count") != 0 or pilot.get("real_outcome_count") != 0:
        errors.append("real pilot counts must remain zero")
    if pilot.get("external_actions") != 0 or pilot.get("new_spending") != 0:
        errors.append("real pilot cannot claim external action or spending")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current D13 decision is missing")
        decision = {}
    for unsupported in (
        "customer_benefit_proven", "willingness_to_pay_proven",
        "commercial_viability_proven", "marketplace_mvp_production_ready",
        "automated_procurement_authorized", "scale_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported D13 claim: {unsupported}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "module_count": len(modules),
        "repository_area_count": len(repo),
        "operator_command_count": len(commands),
        "pilot_workflow_step_count": len(workflow),
        "test_layer_count": len(layers),
        "synthetic_case_count": receipt.get("case_count", 0),
        "synthetic_gate_passed": receipt.get("gate_passed") is True,
        "consenting_owner_count": pilot.get("consenting_owner_count", 0),
        "real_outcome_count": pilot.get("real_outcome_count", 0),
        "external_actions_authorized": False,
        "customer_benefit_proven": False,
        "marketplace_mvp_production_ready": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_mvi(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
