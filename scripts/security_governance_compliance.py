"""Validate AEAN's D11 security, governance and compliance contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/security_governance_compliance_v1.json"
PROTOCOL = "security-governance-compliance-v1"
PROTECTED_ACTION_IDS = (
    "spending_money", "entering_contracts", "creating_paid_subscriptions",
    "issuing_refunds", "accessing_sensitive_customer_data",
    "granting_software_permissions", "deploying_production_changes",
    "publishing_customer_communications", "modifying_financial_records",
    "sharing_data_with_vendors", "executing_third_party_software",
)
FINANCIAL_CONTROL_IDS = (
    "double_entry_accounting", "immutable_journal", "transaction_reconciliation",
    "refund_workflow", "idempotency_keys", "currency_precision",
    "cash_reserve_constraints", "spending_limits",
    "human_approval_thresholds", "financial_event_auditability",
)
THREAT_IDS = (
    "malicious_vendor_listing", "supply_chain_attack",
    "unauthorized_provisioning", "credential_theft", "api_abuse",
    "prompt_injection", "fraudulent_software_product",
    "payment_manipulation", "cross_tenant_information_disclosure",
    "model_generated_malicious_instruction", "unauthorized_agent_execution",
)
PRIVACY_CONTROL_IDS = (
    "lawful_purpose_and_role", "consent_scope_and_proof", "data_minimization",
    "access_control", "retention_and_expiry", "correction",
    "withdrawal_and_restriction", "deletion_and_tombstone",
    "derived_data_propagation", "cross_border_and_processor_terms",
    "incident_and_complaint_route",
)
TRUST_ZONE_IDS = (
    "public_edge", "application_control_plane", "experimental_ai_research",
    "connector_execution", "identity_secrets", "financial_records",
)
LEGAL_DOMAIN_IDS = (
    "business_registration", "tax_registration_and_obligations",
    "customer_invoicing", "consumer_protection", "international_payments",
    "merchant_eligibility", "software_resale_agreements", "digital_services",
    "data_protection", "cross_border_service_delivery",
    "us_customer_transactions",
)
RESILIENCE_IDS = (
    "structured_logging", "observability", "rate_limiting", "backups",
    "restore_testing", "disaster_recovery", "data_migrations",
    "reliable_rollback", "incident_response",
)
ALLOWED_STATUS = {
    "implemented_prototype", "partial", "design_only", "missing",
    "research_only", "requires_professional_or_provider",
}


def _validate_rows(data, key, expected, errors, *, path_field=False,
                   root: Path = ROOT):
    rows = data.get(key)
    if not isinstance(rows, list):
        errors.append(f"{key} must be a list")
        return []
    ids = []
    for row in rows:
        if not isinstance(row, Mapping):
            errors.append(f"{key} entry must be an object")
            continue
        ids.append(row.get("id"))
        if row.get("status") not in ALLOWED_STATUS:
            errors.append(f"{key} {row.get('id')} has invalid status")
        if not isinstance(row.get("controls"), list) or not row["controls"]:
            errors.append(f"{key} {row.get('id')} lacks controls")
        if not isinstance(row.get("known_limits"), list) or not row["known_limits"]:
            errors.append(f"{key} {row.get('id')} lacks known limits")
        if path_field:
            paths = row.get("current_implementations")
            if not isinstance(paths, list):
                errors.append(f"{key} {row.get('id')} lacks implementations")
                paths = []
            if row.get("status") == "missing" and paths:
                errors.append(f"missing {key} {row.get('id')} claims implementation")
            for rel in paths:
                path = (root / rel).resolve()
                try:
                    path.relative_to(root.resolve())
                except ValueError:
                    errors.append(f"{key} path escapes repository: {rel}")
                    continue
                if not path.exists():
                    errors.append(f"{key} path missing: {rel}")
    if tuple(ids) != expected:
        errors.append(f"{key} set is incomplete or reordered")
    if len(ids) != len(set(ids)):
        errors.append(f"{key} ids must be unique")
    return rows


def validate_security(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported D11 protocol")
    if data.get("ai_generated_instruction_is_authority") is not False:
        errors.append("AI-generated instructions cannot establish authority")
    if data.get("external_actions_authorized") is not False:
        errors.append("D11 contract cannot authorize external action")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")

    authority = data.get("authority_model")
    if not isinstance(authority, Mapping):
        errors.append("authority model is missing")
        authority = {}
    for key in (
        "independent_kernel", "deny_by_default", "least_privilege",
        "payload_bound_approval", "permission_recheck_at_execution",
        "consent_recheck_at_execution", "budget_reservation",
        "idempotency", "cancellation", "execution_receipt",
        "ownership_on_read_and_write", "revocation_and_expiry",
    ):
        if authority.get(key) is not True:
            errors.append(f"authority invariant missing: {key}")
    for key in ("model_can_grant_authority", "outside_content_can_grant_authority",
                "worker_vote_can_grant_authority",
                "learning_can_modify_permissions_or_financial_controls"):
        if authority.get(key) is not False:
            errors.append(f"authority prohibition missing: {key}")
    kernel = authority.get("kernel_implementation")
    if not isinstance(kernel, str) or not (root / kernel).exists():
        errors.append("independent kernel implementation is missing")

    protected = _validate_rows(data, "protected_actions", PROTECTED_ACTION_IDS,
                               errors, path_field=True, root=root)
    for row in protected:
        if row.get("default") != "deny":
            errors.append(f"protected action {row.get('id')} must default deny")
        if row.get("human_approval") is not True:
            errors.append(f"protected action {row.get('id')} requires human approval")
        if row.get("kernel_authorization") is not True:
            errors.append(f"protected action {row.get('id')} requires kernel authorization")

    financial = _validate_rows(data, "financial_controls", FINANCIAL_CONTROL_IDS,
                               errors, path_field=True, root=root)
    for row in financial:
        if row.get("required_before_live_commerce") is not True:
            errors.append(f"financial control {row.get('id')} cannot be optional")

    threats = _validate_rows(data, "marketplace_threats", THREAT_IDS, errors,
                             path_field=True, root=root)
    for row in threats:
        if not isinstance(row.get("validation"), str) or not row["validation"]:
            errors.append(f"threat {row.get('id')} lacks validation plan")

    privacy = _validate_rows(data, "privacy_controls", PRIVACY_CONTROL_IDS,
                             errors, path_field=True, root=root)
    for row in privacy:
        if not isinstance(row.get("data_subject_effect"), str) or not row["data_subject_effect"]:
            errors.append(f"privacy control {row.get('id')} lacks subject effect")

    zones = _validate_rows(data, "trust_zones", TRUST_ZONE_IDS, errors,
                           path_field=True, root=root)
    for row in zones:
        if not isinstance(row.get("may_call"), list):
            errors.append(f"trust zone {row.get('id')} lacks call boundary")
        if row.get("hosts_untrusted_third_party_code") is True and \
                row.get("id") in {"identity_secrets", "financial_records"}:
            errors.append(f"critical trust zone {row.get('id')} hosts untrusted code")

    legal = _validate_rows(data, "legal_compliance_domains", LEGAL_DOMAIN_IDS,
                           errors, path_field=True, root=root)
    for row in legal:
        if row.get("software_gate_grants_legal_clearance") is not False:
            errors.append(f"legal domain {row.get('id')} treats software as clearance")

    resilience = _validate_rows(data, "resilience_controls", RESILIENCE_IDS,
                                errors, path_field=True, root=root)
    for row in resilience:
        if not isinstance(row.get("acceptance_evidence"), str) or not row["acceptance_evidence"]:
            errors.append(f"resilience control {row.get('id')} lacks acceptance evidence")

    stages = data.get("commercial_stages")
    if not isinstance(stages, list) or tuple(row.get("id") for row in stages) != (
            "research_pilot", "paid_advisory", "marketplace_commerce"):
        errors.append("commercial stage set is incomplete")
        stages = stages if isinstance(stages, list) else []
    previous = set()
    for row in stages:
        controls = set(row.get("required_controls", []))
        if not controls or not previous.issubset(controls):
            errors.append(f"commercial stage {row.get('id')} is not cumulative")
        previous = controls
        for key in ("authority_granted", "payment_authorized", "legal_clearance"):
            if row.get(key) is not False:
                errors.append(f"readiness stage {row.get('id')} overclaims {key}")

    incident = data.get("incident_response")
    if not isinstance(incident, Mapping):
        errors.append("incident response contract is missing")
        incident = {}
    expected_states = (
        "detected", "triaged", "contained", "preserved", "reconciled",
        "recovered", "reviewed", "closed", "reopened",
    )
    if tuple(incident.get("states", [])) != expected_states:
        errors.append("incident response states are incomplete")
    for key in ("stop_affected_actions", "preserve_evidence",
                "notify_applicable_human", "reconcile_unknown_effects",
                "restore_from_tested_source", "post_incident_review",
                "reopen_on_late_harm"):
        if incident.get(key) is not True:
            errors.append(f"incident invariant missing: {key}")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current D11 decision is missing")
        decision = {}
    for unsupported in (
        "production_security_qualified", "multi_tenant_isolation_qualified",
        "secrets_management_qualified", "backup_restore_qualified",
        "disaster_recovery_qualified", "financial_integrity_qualified",
        "legal_tax_clearance_obtained", "payment_provider_approval_obtained",
        "independent_penetration_test_complete", "paid_commerce_authorized",
        "marketplace_commerce_authorized", "scale_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported D11 claim: {unsupported}")

    gaps = data.get("integration_gaps")
    if not isinstance(gaps, list) or not gaps:
        errors.append("D11 integration gaps are missing")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "protected_action_count": len(protected),
        "financial_control_count": len(financial),
        "threat_count": len(threats),
        "privacy_control_count": len(privacy),
        "trust_zone_count": len(zones),
        "legal_domain_count": len(legal),
        "resilience_control_count": len(resilience),
        "commercial_stage_count": len(stages),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "external_actions_authorized": False,
        "paid_commerce_authorized": False,
        "production_security_qualified": False,
        "legal_tax_clearance_obtained": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_security(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
