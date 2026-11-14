"""Validate AEAN's autonomous-economic-intelligence-v1 target contract."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/autonomous_economic_intelligence_v1.json"
PROTOCOL = "autonomous-economic-intelligence-v1"
SYSTEM_NAME = "Autonomous Economic Intelligence"
VENTURE_SCOPE = "any_economic_venture"
STAGE_IDS = ("discover", "create", "validate", "operate", "manage")
STAGE_FIELDS = {
    "id", "name", "responsibility", "required_functions",
    "existing_implementations", "system_of_record", "entry_gate",
    "exit_gate", "known_limits", "implementation_status",
    "real_world_evidence",
}
FIRST_BUSINESS_FIELDS = {
    "name", "definition", "design_documents", "machine_contracts",
    "implementation_paths", "current_stage",
    "stage_1_synthetic_exit_passed", "consenting_customer_obtained",
    "real_transactions_recorded", "first_real_outcome_accepted",
    "payment_execution_enabled", "commerce_authority_granted",
    "blocking_inputs",
}
FIRST_BUSINESS_FALSE_FLAGS = (
    "consenting_customer_obtained", "real_transactions_recorded",
    "first_real_outcome_accepted", "payment_execution_enabled",
    "commerce_authority_granted",
)
AUTHORITY_TRUE = (
    "kernel_independent", "cognition_proposes_kernel_disposes",
    "ai_cannot_approve_own_work", "autonomy_is_per_action_class",
    "external_actions_require_operator_approval",
    "ownership_checked_at_read_and_write",
    "consent_rechecked_at_execution", "permission_rechecked_at_execution",
    "budget_reserved_atomically_before_action",
    "side_effects_idempotent_and_receipted",
    "provenance_labels_never_upgraded_without_verification",
    "simulated_results_never_recorded_as_observed",
)
AUTHORITY_FALSE = (
    "model_can_grant_permission", "self_certified_reputation",
    "learning_can_change_financial_controls",
    "outside_content_can_change_authority", "worker_vote_establishes_truth",
    "global_autonomy_switch",
)
DECISION_FALSE = (
    "general_purpose_entrepreneurial_intelligence_proven",
    "real_venture_lifecycle_outcomes_proven",
    "marketplace_operating_with_real_transactions",
    "autonomous_external_actions_authorized", "new_spending_authorized",
    "production_multitenant_qualified", "scale_authorized",
    "first_business_revenue_proven",
)
EVIDENCE_TIERS = (0, 1, 2, 3, 4)


def _repo_path(root: Path, rel: Any) -> Path | None:
    if not isinstance(rel, str) or not rel:
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path if path.exists() else None


def _kernel_provenance(root: Path) -> tuple[str, ...] | None:
    source = root / "ops/kernel.py"
    if not source.exists():
        return None
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PROVENANCE"
                for t in node.targets):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, SyntaxError):
                return None
            if isinstance(value, (tuple, list)):
                return tuple(str(item) for item in value)
    return None


def validate_contract(data: Mapping[str, Any], *,
                      root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported Autonomous Economic Intelligence protocol")
    if data.get("system_name") != SYSTEM_NAME:
        errors.append("system_name must be 'Autonomous Economic Intelligence'")
    if data.get("venture_scope") != VENTURE_SCOPE:
        errors.append("venture_scope must cover any economic venture")
    for key in ("system_definition", "claim_boundary"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"{key} must be a non-empty string")
    if data.get("external_actions_authorized") is not False:
        errors.append("the contract cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")
    if data.get("customer_facing_autonomy_ceiling") != 1:
        errors.append("customer-facing autonomy ceiling must remain Level 1")

    stages = data.get("venture_lifecycle")
    if not isinstance(stages, list):
        errors.append("venture_lifecycle must be a list")
        stages = []
    stage_ids: list[str] = []
    impl_count = 0
    missing_paths: set[str] = set()
    for stage in stages:
        if not isinstance(stage, Mapping):
            errors.append("lifecycle stage must be an object")
            continue
        missing = STAGE_FIELDS - set(stage)
        if missing:
            errors.append(
                f"stage {stage.get('id')} missing: {sorted(missing)}")
            continue
        stage_id = stage["id"]
        stage_ids.append(stage_id)
        for field in ("name", "responsibility", "implementation_status",
                      "entry_gate", "exit_gate"):
            if not isinstance(stage[field], str) or not stage[field].strip():
                errors.append(f"stage {stage_id} requires non-empty {field}")
        for field in ("required_functions", "existing_implementations",
                      "system_of_record", "known_limits"):
            if not isinstance(stage[field], list) or not stage[field]:
                errors.append(f"stage {stage_id} requires non-empty {field}")
        if stage["real_world_evidence"] != "unmeasured":
            errors.append(
                f"stage {stage_id} cannot claim real-world evidence")
        impl_count += len(stage["existing_implementations"])
        for rel in stage["existing_implementations"]:
            if _repo_path(root, rel) is None:
                missing_paths.add(str(rel))
    if tuple(stage_ids) != STAGE_IDS:
        errors.append("venture lifecycle must exactly match the ordered "
                      "discover/create/validate/operate/manage stages")
    if len(stage_ids) != len(set(stage_ids)):
        errors.append("lifecycle stage ids must be unique")
    if missing_paths:
        errors.append("implementation paths missing: " +
                      ", ".join(sorted(missing_paths)))

    business = data.get("first_business")
    if not isinstance(business, Mapping):
        errors.append("first_business is missing")
        business = {}
    else:
        missing = FIRST_BUSINESS_FIELDS - set(business)
        if missing:
            errors.append("first_business missing: " +
                          ", ".join(sorted(missing)))
        for field in ("name", "definition", "current_stage"):
            if not isinstance(business.get(field), str) or \
                    not business[field].strip():
                errors.append(f"first_business requires non-empty {field}")
        for field in ("design_documents", "machine_contracts",
                      "implementation_paths", "blocking_inputs"):
            if not isinstance(business.get(field), list) or \
                    not business[field]:
                errors.append(f"first_business requires non-empty {field}")
        for flag in FIRST_BUSINESS_FALSE_FLAGS:
            if business.get(flag) is not False:
                errors.append(f"first_business cannot claim {flag}")
        if business.get("stage_1_synthetic_exit_passed") is not True:
            errors.append("stage_1_synthetic_exit_passed must remain true")
        business_missing: set[str] = set()
        for rel in business.get("implementation_paths", []):
            if _repo_path(root, rel) is None:
                business_missing.add(str(rel))
        for rel in business.get("design_documents", []) + \
                business.get("machine_contracts", []):
            if _repo_path(root, rel) is None:
                business_missing.add(str(rel))
        if business_missing:
            errors.append("first_business paths missing: " +
                          ", ".join(sorted(business_missing)))

    authority = data.get("authority_model")
    if not isinstance(authority, Mapping):
        errors.append("authority_model is missing")
        authority = {}
    for key in AUTHORITY_TRUE:
        if authority.get(key) is not True:
            errors.append(f"authority invariant missing: {key}")
    for key in AUTHORITY_FALSE:
        if authority.get(key) is not False:
            errors.append(f"authority prohibition missing: {key}")
    kernel_rel = authority.get("kernel_implementation")
    if not isinstance(kernel_rel, str) or \
            _repo_path(root, kernel_rel) is None:
        errors.append("independent kernel implementation is missing")

    evidence = data.get("evidence_contract")
    if not isinstance(evidence, Mapping):
        errors.append("evidence_contract is missing")
        evidence = {}
    kernel_source = evidence.get("kernel_provenance_source")
    if not isinstance(kernel_source, str) or \
            _repo_path(root, kernel_source) is None:
        errors.append("kernel provenance source is missing")
    kernel_labels = _kernel_provenance(root)
    contract_labels = evidence.get("provenance_labels")
    if kernel_labels is None:
        errors.append("kernel PROVENANCE tuple could not be read")
    elif not isinstance(contract_labels, list) or \
            tuple(contract_labels) != kernel_labels:
        errors.append("provenance_labels must exactly match the kernel "
                      "PROVENANCE tuple")
    for key in ("known_at_required", "corrections_are_new_claims",
                "history_append_only"):
        if evidence.get(key) is not True:
            errors.append(f"evidence contract requires {key}")
    tiers = evidence.get("evidence_tiers")
    if not isinstance(tiers, list) or \
            [t.get("tier") for t in tiers
             if isinstance(t, Mapping)] != list(EVIDENCE_TIERS):
        errors.append("evidence tiers must be exactly 0 through 4 in order")
    else:
        for tier in tiers:
            if not isinstance(tier, Mapping) or \
                    not {"tier", "name", "max_claim"} <= set(tier):
                errors.append("each evidence tier requires "
                              "tier/name/max_claim")
                break
            if not all(isinstance(tier[k], str) and tier[k].strip()
                       for k in ("name", "max_claim")):
                errors.append("evidence tier name/max_claim must be "
                              "non-empty strings")
                break

    qualification = data.get("capability_qualification")
    if not isinstance(qualification, Mapping):
        errors.append("capability_qualification is missing")
        qualification = {}
    missing = {"spec_document", "machine_contract", "capability_catalog",
               "domains_defined", "domains_qualified_for_real_ability",
               "real_outcomes_in_contract", "completed_human_baseline_domains",
               "general_entrepreneurial_intelligence_supported",
               "human_equivalence_supported", "autonomy_increase_supported",
               } - set(qualification)
    if missing:
        errors.append("capability_qualification missing: " +
                      ", ".join(sorted(missing)))
    for rel_key in ("spec_document", "machine_contract",
                    "capability_catalog"):
        rel = qualification.get(rel_key)
        if not isinstance(rel, str) or _repo_path(root, rel) is None:
            errors.append(f"capability_qualification {rel_key} path "
                          "missing")
    if qualification.get("domains_defined") != 20:
        errors.append("domains_defined must remain 20")
    if qualification.get("domains_qualified_for_real_ability") != 0:
        errors.append("no domain may claim real-ability qualification")
    if qualification.get("real_outcomes_in_contract") != 0:
        errors.append("real outcome count cannot be invented")
    if qualification.get("completed_human_baseline_domains") != 0:
        errors.append("human baseline domains cannot be invented")
    for flag in ("general_entrepreneurial_intelligence_supported",
                 "human_equivalence_supported",
                 "autonomy_increase_supported"):
        if qualification.get(flag) is not False:
            errors.append(f"capability_qualification cannot claim {flag}")

    bindings = data.get("existing_contract_bindings")
    if not isinstance(bindings, list) or not bindings:
        errors.append("existing_contract_bindings must be a non-empty list")
        bindings = []
    binding_ids: list[str] = []
    for binding in bindings:
        if not isinstance(binding, Mapping):
            errors.append("contract binding must be an object")
            continue
        if not {"id", "audit", "document"} <= set(binding):
            errors.append("contract binding requires id/audit/document")
            continue
        binding_ids.append(binding["id"])
        for rel_key in ("audit", "document"):
            rel = binding[rel_key]
            if not isinstance(rel, str) or _repo_path(root, rel) is None:
                errors.append(f"binding {binding['id']} {rel_key} "
                              "path missing")
                continue
            if rel_key == "audit":
                try:
                    bound = json.loads(
                        (root / rel).read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    errors.append(f"binding {binding['id']} audit is "
                                  "not readable JSON")
                    continue
                if bound.get("protocol_id") != binding["id"]:
                    errors.append(
                        f"binding {binding['id']} audit protocol_id "
                        "does not match")
    if len(binding_ids) != len(set(binding_ids)):
        errors.append("contract binding ids must be unique")

    gaps = data.get("integration_gaps")
    if not isinstance(gaps, list) or not gaps or not all(
            isinstance(gap, str) and gap.strip() for gap in gaps):
        errors.append("integration_gaps must be a non-empty string list")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current_decision is missing")
        decision = {}
    for flag in DECISION_FALSE:
        if decision.get(flag) is not False:
            errors.append(f"unsupported claim in current_decision: {flag}")

    impl_total = impl_count + len(
        business.get("implementation_paths", [])
        if isinstance(business, Mapping) else [])
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "system_name": data.get("system_name"),
        "stage_count": len(stages),
        "stage_ids": stage_ids,
        "implementation_path_count": impl_total,
        "contract_binding_count": len(bindings),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "external_actions_authorized": False,
        "new_spending_cap": "0",
        "customer_facing_autonomy_ceiling": 1,
        "general_purpose_entrepreneurial_intelligence_proven": False,
        "real_venture_lifecycle_outcomes_proven": False,
        "marketplace_operating_with_real_transactions": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
