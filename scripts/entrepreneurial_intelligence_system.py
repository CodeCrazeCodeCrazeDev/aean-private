"""Validate AEAN's entrepreneurial-intelligence-system-v1 design contract."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/entrepreneurial_intelligence_system_v1.json"
PROTOCOL = "entrepreneurial-intelligence-system-v1"
SYSTEM_NAME = "Entrepreneurial Intelligence System"
LIFECYCLE_STAGES = ("discover", "create", "validate", "operate", "manage")
EXPERIENCE_LEVELS = (
    "simulated_synthetic", "shadow_real_evidence",
    "bounded_pilot", "transfer_replication",
)
EXPERIENCE_KINDS = ("simulation", "shadow", "pilot", "replication")
EXPERIENCE_TIERS = (1, 2, 3, 4)
EXPERIENCE_COUNTS = (False, True, True, True)
AUTONOMY_LADDER = (
    "L0_research_analysis", "L1_drafts_recommendations",
    "L2_sandboxed_execution", "L3_approved_bounded_operations",
    "L4_measured_broader_autonomy",
)
DECISION_UNIT_FIELDS = (
    "decision_id", "venture_id", "stage", "alternatives", "prediction",
    "budget_cap", "stop_rule", "authority_class", "reversibility",
    "evidence_dependencies",
)
PREDICTION_FIELDS = (
    "metric", "horizon", "baseline", "falsifier",
    "preregistered_before_action",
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
EVIDENCE_TIERS = (0, 1, 2, 3, 4)
DECISION_FALSE = (
    "general_purpose_entrepreneurial_intelligence_proven",
    "measurable_economic_decision_advantage_proven",
    "real_world_competence_acquired",
    "marketplace_operating_with_real_transactions",
    "autonomous_external_actions_authorized", "new_spending_authorized",
    "scale_authorized", "first_business_revenue_proven",
)
FIRST_BUSINESS_FALSE_FLAGS = (
    "consenting_customer_obtained", "real_transactions_recorded",
    "first_real_outcome_accepted", "payment_execution_enabled",
    "commerce_authority_granted",
)


def _repo_path(root: Path, rel: Any) -> Path | None:
    if not isinstance(rel, str) or not rel:
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path if path.exists() else None


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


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


def _non_empty_strings(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(
        isinstance(item, str) and item.strip() for item in value)


def validate_contract(data: Mapping[str, Any], *,
                      root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported Entrepreneurial Intelligence System protocol")
    if data.get("system_name") != SYSTEM_NAME:
        errors.append("system_name must be 'Entrepreneurial Intelligence System'")
    for key in ("system_definition", "claim_boundary"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"{key} must be a non-empty string")
    if data.get("external_actions_authorized") is not False:
        errors.append("the contract cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")
    if data.get("customer_facing_autonomy_ceiling") != 1:
        errors.append("customer-facing autonomy ceiling must remain Level 1")

    principles = data.get("design_principles")
    if not _non_empty_strings(principles) or len(principles) < 5:
        errors.append("design_principles must be at least five non-empty strings")

    venture = data.get("venture_model")
    if not isinstance(venture, Mapping):
        errors.append("venture_model is missing")
        venture = {}
    for key in ("unit_of_work", "unit_of_progress", "venture_scope"):
        if not isinstance(venture.get(key), str) or not venture[key].strip():
            errors.append(f"venture_model requires non-empty {key}")
    if venture.get("venture_scope") != "any_economic_venture":
        errors.append("venture_scope must cover any economic venture")

    binding = venture.get("lifecycle_contract")
    if not isinstance(binding, Mapping) or not {
            "protocol_id", "audit", "document"} <= set(binding):
        errors.append("venture_model requires a lifecycle_contract binding")
    else:
        if binding.get("protocol_id") != \
                "autonomous-economic-intelligence-v1":
            errors.append("lifecycle contract must be "
                          "autonomous-economic-intelligence-v1")
        for rel_key in ("audit", "document"):
            rel = binding[rel_key]
            if not isinstance(rel, str) or _repo_path(root, rel) is None:
                errors.append(f"lifecycle contract {rel_key} path missing")
        audit_path = _repo_path(root, binding.get("audit"))
        if audit_path is not None:
            bound = _read_json(audit_path)
            stages = (bound or {}).get("venture_lifecycle") \
                if isinstance(bound, dict) else None
            ids = [s.get("id") for s in stages
                   if isinstance(s, Mapping)] if isinstance(stages, list) \
                else []
            if tuple(ids) != LIFECYCLE_STAGES:
                errors.append("bound lifecycle contract must carry the "
                              "ordered discover/create/validate/operate/"
                              "manage stages")

    types = venture.get("venture_types")
    if not isinstance(types, list) or not types:
        errors.append("venture_model requires non-empty venture_types")
    else:
        seen: set[str] = set()
        for vtype in types:
            if not isinstance(vtype, Mapping) or not {
                    "id", "name", "role", "status"} <= set(vtype):
                errors.append("each venture type requires "
                              "id/name/role/status")
                continue
            if vtype["id"] in seen:
                errors.append("venture type ids must be unique")
            seen.add(vtype["id"])
            for field in ("name", "role", "status"):
                if not isinstance(vtype[field], str) or \
                        not vtype[field].strip():
                    errors.append(f"venture type {vtype['id']} requires "
                                  f"non-empty {field}")

    core = data.get("economic_decision_core")
    if not isinstance(core, Mapping):
        errors.append("economic_decision_core is missing")
        core = {}
    if tuple(core.get("decision_unit_fields") or ()) != DECISION_UNIT_FIELDS:
        errors.append("decision_unit_fields must match the declared "
                      "decision unit exactly and in order")
    if tuple(core.get("prediction_fields") or ()) != PREDICTION_FIELDS:
        errors.append("prediction_fields must match the declared "
                      "preregistered prediction exactly and in order")
    for key in ("required_pairing", "measurement_metrics"):
        if not _non_empty_strings(core.get(key)):
            errors.append(f"economic_decision_core requires non-empty {key}")
    if not isinstance(core.get("operating_policy"), str) or \
            not core["operating_policy"].strip():
        errors.append("economic_decision_core requires a non-empty "
                      "operating_policy")
    bar = core.get("promotion_bar")
    if not isinstance(bar, Mapping):
        errors.append("economic_decision_core requires a promotion_bar")
    else:
        if bar.get("paired_survival_delta_min") != 0.15:
            errors.append("promotion bar paired survival delta must remain "
                          "+0.15")
        if bar.get("holm_adjusted_p_max") != 0.05:
            errors.append("promotion bar Holm-adjusted p must remain <0.05")
        for key in ("no_significant_loss_in_any_table",
                    "real_world_claims_require_tier3_prospective_evidence"):
            if bar.get(key) is not True:
                errors.append(f"promotion bar requires {key}")
        src = _repo_path(root, bar.get("source_contract"))
        if src is None:
            errors.append("promotion bar source contract path missing")
        else:
            bench = _read_json(src)
            threshold = ((bench or {}).get("protocol_requirements") or {}) \
                .get("economic_significance_threshold") \
                if isinstance(bench, dict) else None
            if not isinstance(threshold, str) or "+0.15" not in threshold \
                    or "p<0.05" not in threshold:
                errors.append("promotion bar must match the aean-eb-v1 "
                              "economic significance threshold")
    vocabulary = core.get("fail_closed_vocabulary")
    if not isinstance(vocabulary, Mapping):
        errors.append("economic_decision_core requires a "
                      "fail_closed_vocabulary")
    else:
        for rel_key in ("implementation", "document", "contract"):
            rel = vocabulary.get(rel_key)
            if not isinstance(rel, str) or _repo_path(root, rel) is None:
                errors.append(f"fail_closed_vocabulary {rel_key} "
                              "path missing")

    ladder = data.get("experience_ladder")
    if not isinstance(ladder, list):
        errors.append("experience_ladder must be a list")
        ladder = []
    level_ids = [level.get("id") for level in ladder
                 if isinstance(level, Mapping)]
    if tuple(level_ids) != EXPERIENCE_LEVELS:
        errors.append("experience_ladder must exactly match the ordered "
                      "simulated/shadow/pilot/replication levels")
    for index, level in enumerate(ladder):
        if not isinstance(level, Mapping):
            errors.append("experience level must be an object")
            continue
        if {"id", "name", "experience_kind", "max_evidence_tier",
                "counts_toward_real_competence", "required_controls",
                "prohibited"} - set(level):
            errors.append(f"experience level {level.get('id')} is "
                          "missing required fields")
            continue
        if level["experience_kind"] != EXPERIENCE_KINDS[index]:
            errors.append(f"experience level {level['id']} kind drifted")
        if level["max_evidence_tier"] != EXPERIENCE_TIERS[index]:
            errors.append(f"experience level {level['id']} cannot claim "
                          "above its evidence tier cap")
        if level["counts_toward_real_competence"] is not \
                EXPERIENCE_COUNTS[index]:
            errors.append(f"experience level {level['id']} real-competence "
                          "flag drifted")
        for field in ("required_controls", "prohibited"):
            if not _non_empty_strings(level[field]):
                errors.append(f"experience level {level['id']} requires "
                              f"non-empty {field}")
    if not _non_empty_strings(data.get("experience_ladder_rules")):
        errors.append("experience_ladder_rules must be non-empty strings")

    ledger = data.get("competence_ledger")
    if not isinstance(ledger, Mapping):
        errors.append("competence_ledger is missing")
        ledger = {}
    for rel_key in ("qualification_contract", "spec_document",
                    "capability_catalog"):
        rel = ledger.get(rel_key)
        if not isinstance(rel, str) or _repo_path(root, rel) is None:
            errors.append(f"competence_ledger {rel_key} path missing")
    bench = ledger.get("benchmark_contract")
    if not isinstance(bench, Mapping) or not {
            "protocol_id", "audit", "document"} <= set(bench):
        errors.append("competence_ledger requires a benchmark_contract "
                      "binding")
    else:
        if bench.get("protocol_id") != "aean-eb-v1":
            errors.append("benchmark contract must be aean-eb-v1")
        for rel_key in ("audit", "document"):
            rel = bench[rel_key]
            if not isinstance(rel, str) or _repo_path(root, rel) is None:
                errors.append(f"benchmark contract {rel_key} path missing")
        audit_path = _repo_path(root, bench.get("audit"))
        if audit_path is not None:
            bound = _read_json(audit_path)
            if isinstance(bound, dict) and \
                    bound.get("protocol_id") != bench["protocol_id"]:
                errors.append("benchmark contract audit protocol_id "
                              "does not match")
    if ledger.get("domains_defined") != 20:
        errors.append("domains_defined must remain 20")
    if ledger.get("domains_qualified_for_real_ability") != 0:
        errors.append("no domain may claim real-ability qualification")
    if ledger.get("real_outcomes_in_contract") != 0:
        errors.append("real outcome count cannot be invented")
    if ledger.get("completed_human_baseline_domains") != 0:
        errors.append("human baseline domains cannot be invented")
    if ledger.get("promotion_unit") != "action_class":
        errors.append("competence promotion unit must remain action_class")
    if tuple(ledger.get("autonomy_ladder") or ()) != AUTONOMY_LADDER:
        errors.append("autonomy_ladder must match the declared L0-L4 "
                      "levels exactly and in order")
    if not _non_empty_strings(ledger.get("demotion_triggers")):
        errors.append("competence_ledger requires non-empty "
                      "demotion_triggers")
    for flag in ("general_entrepreneurial_intelligence_supported",
                 "human_equivalence_supported",
                 "autonomy_increase_supported"):
        if ledger.get(flag) is not False:
            errors.append(f"competence_ledger cannot claim {flag}")

    business = data.get("first_business")
    if not isinstance(business, Mapping):
        errors.append("first_business is missing")
        business = {}
    else:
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
        business_paths: set[str] = set()
        for rel in business.get("implementation_paths", []):
            if _repo_path(root, rel) is None:
                business_paths.add(str(rel))
        for rel in business.get("design_documents", []) + \
                business.get("machine_contracts", []):
            if _repo_path(root, rel) is None:
                business_paths.add(str(rel))
        if business_paths:
            errors.append("first_business paths missing: " +
                          ", ".join(sorted(business_paths)))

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
                bound = _read_json(root / rel)
                if not isinstance(bound, dict):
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

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "system_name": data.get("system_name"),
        "venture_type_count": len(types) if isinstance(types, list) else 0,
        "experience_level_count": len(ladder),
        "contract_binding_count": len(bindings),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "external_actions_authorized": False,
        "new_spending_cap": "0",
        "customer_facing_autonomy_ceiling": 1,
        "general_purpose_entrepreneurial_intelligence_proven": False,
        "measurable_economic_decision_advantage_proven": False,
        "real_world_competence_acquired": False,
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
