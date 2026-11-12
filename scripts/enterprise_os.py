"""Validate AEAN's D06 Enterprise OS contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/enterprise_os_v1.json"
PROTOCOL = "enterprise-os-v1"
WORKFLOW_IDS = (
    "strategy", "research", "finance", "engineering_operations",
    "marketing", "sales", "customer_support", "procurement",
    "vendor_management", "legal_compliance", "project_management",
    "operational_monitoring_incident_response",
    "governance_human_approvals",
)
TOOL_IDS = (
    "local_read_compute", "public_web_read", "local_draft",
    "outbound_communication", "production_deployment",
    "spending_payment_refund", "sensitive_data_access",
    "third_party_code_execution",
)
PROTECTED_TOOLS = set(TOOL_IDS[3:]) | {"public_web_read"}
LIFECYCLE = (
    "proposed", "evidence_ready", "review_required", "authorized",
    "executing", "succeeded", "failed", "unknown_effect", "cancelled",
    "reopened",
)
WORKFLOW_FIELDS = {
    "id", "responsibility", "implementation_status",
    "current_implementations", "inputs", "outputs", "system_of_record",
    "protected_actions", "approval_required", "failure_handling",
    "known_limits",
}
TOOL_FIELDS = {
    "id", "risk_tier", "default_policy", "required_permission",
    "human_approval", "idempotency_required", "receipt_required",
    "cancellation_required", "unknown_effect_policy",
    "current_provider_status",
}


def validate_enterprise_os(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported Enterprise OS protocol")
    if data.get("architecture_style") != "modular_monolith":
        errors.append("D06 requires the selected modular-monolith architecture")
    if data.get("external_actions_authorized") is not False:
        errors.append("the Enterprise OS contract cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")
    if data.get("customer_facing_autonomy_ceiling") != 1:
        errors.append("customer-facing autonomy ceiling must remain Level 1")

    workflows = data.get("business_workflows")
    if not isinstance(workflows, list):
        errors.append("business workflows must be a list")
        workflows = []
    ids: list[str] = []
    missing_paths: set[str] = set()
    for workflow in workflows:
        if not isinstance(workflow, Mapping):
            errors.append("business workflow must be an object")
            continue
        missing = WORKFLOW_FIELDS - set(workflow)
        if missing:
            errors.append(
                f"workflow {workflow.get('id')} missing: {sorted(missing)}")
            continue
        workflow_id = workflow["id"]
        ids.append(workflow_id)
        for field in ("current_implementations", "inputs", "outputs",
                      "system_of_record", "failure_handling", "known_limits"):
            if not isinstance(workflow[field], list) or not workflow[field]:
                errors.append(f"workflow {workflow_id} requires non-empty {field}")
        protected = workflow["protected_actions"]
        if not isinstance(protected, list):
            errors.append(f"workflow {workflow_id} protected_actions must be a list")
            protected = []
        if protected and workflow["approval_required"] is not True:
            errors.append(f"workflow {workflow_id} has unapproved protected actions")
        for rel in workflow["current_implementations"]:
            if not isinstance(rel, str):
                errors.append(f"workflow {workflow_id} has an invalid path")
                continue
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"workflow {workflow_id} path escapes repository")
                continue
            if not path.exists():
                missing_paths.add(rel)
    if tuple(ids) != WORKFLOW_IDS:
        errors.append("business workflows must exactly match ordered D06 functions")
    if len(ids) != len(set(ids)):
        errors.append("business workflow ids must be unique")
    if missing_paths:
        errors.append("implementation paths missing: " +
                      ", ".join(sorted(missing_paths)))

    tools = data.get("tool_contracts")
    if not isinstance(tools, list):
        errors.append("tool contracts must be a list")
        tools = []
    tool_ids: list[str] = []
    for tool in tools:
        if not isinstance(tool, Mapping):
            errors.append("tool contract must be an object")
            continue
        missing = TOOL_FIELDS - set(tool)
        if missing:
            errors.append(f"tool {tool.get('id')} missing: {sorted(missing)}")
            continue
        tool_id = tool["id"]
        tool_ids.append(tool_id)
        if tool_id in PROTECTED_TOOLS:
            if tool["default_policy"] != "deny":
                errors.append(f"protected tool {tool_id} must default deny")
            if not isinstance(tool["required_permission"], str) or not tool["required_permission"]:
                errors.append(f"protected tool {tool_id} requires named permission")
            if tool["human_approval"] is not True:
                errors.append(f"protected tool {tool_id} requires human approval")
            if tool["receipt_required"] is not True:
                errors.append(f"protected tool {tool_id} requires execution receipt")
            if tool["unknown_effect_policy"] != "stop_reconcile_no_auto_retry":
                errors.append(f"protected tool {tool_id} must fail closed on unknown effect")
        if tool_id in {"outbound_communication", "production_deployment",
                        "spending_payment_refund", "third_party_code_execution"}:
            if tool["idempotency_required"] is not True:
                errors.append(f"side-effecting tool {tool_id} requires idempotency")
            if tool["cancellation_required"] is not True:
                errors.append(f"side-effecting tool {tool_id} requires cancellation")
    if tuple(tool_ids) != TOOL_IDS:
        errors.append("tool contracts must exactly match D06 tool boundary")
    if len(tool_ids) != len(set(tool_ids)):
        errors.append("tool contract ids must be unique")

    orchestration = data.get("workflow_orchestration")
    if not isinstance(orchestration, Mapping):
        errors.append("workflow orchestration is missing")
    else:
        if tuple(orchestration.get("lifecycle", [])) != LIFECYCLE:
            errors.append("workflow lifecycle is incomplete or reordered")
        if orchestration.get("unknown_effect_auto_retry") is not False:
            errors.append("unknown-effect work cannot be retried automatically")
        if orchestration.get("commands_are_idempotent") is not True:
            errors.append("workflow commands must be idempotent")
        if orchestration.get("cross_venture_reads_default_deny") is not True:
            errors.append("cross-venture reads must default deny")
        if orchestration.get("correction_reopens_dependents") is not True:
            errors.append("late corrections must reopen dependent decisions")

    governance = data.get("governance_model")
    if not isinstance(governance, Mapping):
        errors.append("governance model is missing")
        governance = {}
    required_true = (
        "kernel_independent", "ai_cannot_approve_own_work",
        "ownership_checked_at_read_and_write", "permission_rechecked_at_execution",
        "budget_reserved_atomically", "consent_rechecked_at_execution",
        "deletion_propagates_to_dependents", "all_side_effects_receipted",
        "finance_journal_separate_from_cognitive_memory",
    )
    for key in required_true:
        if governance.get(key) is not True:
            errors.append(f"governance invariant missing: {key}")
    for key in ("model_can_grant_permission", "worker_vote_establishes_truth",
                "outside_content_can_change_authority",
                "learning_can_change_financial_controls"):
        if governance.get(key) is not False:
            errors.append(f"governance prohibition missing: {key}")
    kernel_path = governance.get("kernel_implementation")
    if not isinstance(kernel_path, str) or not (root / kernel_path).exists():
        errors.append("independent kernel implementation is missing")

    gaps = data.get("integration_gaps")
    if not isinstance(gaps, list) or not gaps:
        errors.append("Enterprise OS integration gaps are missing")
    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current Enterprise OS decision is missing")
        decision = {}
    for unsupported in (
        "production_enterprise_os_qualified", "multi_organization_qualified",
        "payment_reconciliation_qualified", "disaster_recovery_qualified",
        "legal_compliance_qualified", "customer_benefit_proven",
        "scale_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported Enterprise OS claim: {unsupported}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "workflow_count": len(workflows),
        "tool_contract_count": len(tools),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "external_actions_authorized": False,
        "new_spending_cap": "0",
        "customer_facing_autonomy_ceiling": 1,
        "production_enterprise_os_qualified": False,
        "multi_organization_qualified": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_enterprise_os(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
