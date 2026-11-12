"""Validate AEAN's D07 universal marketplace architecture contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/marketplace_architecture_v1.json"
PROTOCOL = "marketplace-architecture-v1"
MODULE_IDS = (
    "identity_access_management", "buyer_organization_management",
    "developer_vendor_registration", "vendor_verification",
    "product_catalog", "product_classification",
    "software_capability_registry", "pricing_offer_registry",
    "compatibility_engine", "search_discovery", "product_comparison",
    "evidence_recommendation", "order_management", "payment_orchestration",
    "financial_ledger", "subscription_management",
    "licensing_entitlements", "provisioning_fulfillment",
    "connector_management", "reviews_reputation", "dispute_management",
    "audit_compliance", "monitoring_observability",
    "analytics_reporting", "customer_support",
)
ENTITY_IDS = (
    "Organization", "User", "Membership", "Vendor", "VerificationRecord",
    "Product", "ProductVersion", "ProductCategory", "Capability", "Offer",
    "Price", "Currency", "CommercialAgreement", "Subscription",
    "PurchaseOrder", "PaymentReference", "Refund", "Entitlement", "License",
    "Integration", "Connector", "FulfillmentEvent", "AuditEvent",
    "FinancialJournal", "CustomerRequirement", "Recommendation",
    "EvidenceRecord",
)
CATEGORY_IDS = (
    "saas", "desktop_software", "mobile_software", "developer_tools",
    "apis", "ai_applications", "ai_agents", "workflow_automations",
    "cloud_infrastructure", "data_products", "enterprise_software",
    "cybersecurity_services", "business_productivity_software",
    "specialized_digital_services",
)
TYPE_IDS = ("saas", "api", "downloadable_application", "ai_agent")
API_IDS = (
    "catalog_read", "requirements_create", "search", "compare",
    "recommendation_review", "quote_issue", "order_authorize",
    "delivery_record", "acceptance_review", "dispute_open",
    "settlement_candidate", "order_replay",
)
THREAT_IDS = (
    "malicious_vendor_listing", "supply_chain_attack",
    "unauthorized_provisioning", "credential_theft", "api_abuse",
    "prompt_injection", "fraudulent_product", "payment_manipulation",
    "cross_tenant_disclosure", "model_generated_malicious_instruction",
    "unauthorized_agent_execution",
)
MODULE_FIELDS = {
    "id", "responsibility", "implementation_status",
    "current_implementations", "inputs", "outputs", "authoritative_records",
    "protected_actions", "known_limits",
}


def validate_marketplace(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported marketplace architecture protocol")
    if data.get("architecture_style") != "brain_independent_modular_monolith":
        errors.append("marketplace must be a Brain-independent modular monolith")
    if data.get("external_actions_authorized") is not False:
        errors.append("architecture contract cannot authorize external action")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("new spending cap must remain zero")

    modules = data.get("modules")
    if not isinstance(modules, list):
        errors.append("modules must be a list")
        modules = []
    module_ids: list[str] = []
    missing_paths: set[str] = set()
    allowed_status = {"implemented_prototype", "partial", "record_only",
                      "candidate_only", "missing"}
    for module in modules:
        if not isinstance(module, Mapping):
            errors.append("module must be an object")
            continue
        missing = MODULE_FIELDS - set(module)
        if missing:
            errors.append(f"module {module.get('id')} missing: {sorted(missing)}")
            continue
        module_id = module["id"]
        module_ids.append(module_id)
        status = module["implementation_status"]
        if status not in allowed_status:
            errors.append(f"module {module_id} has invalid implementation status")
        paths = module["current_implementations"]
        if not isinstance(paths, list):
            errors.append(f"module {module_id} implementations must be a list")
            paths = []
        if status == "missing" and paths:
            errors.append(f"missing module {module_id} cannot claim implementation")
        if status != "missing" and not paths:
            errors.append(f"module {module_id} requires implementation evidence")
        for field in ("inputs", "outputs", "authoritative_records", "known_limits"):
            if not isinstance(module[field], list) or not module[field]:
                errors.append(f"module {module_id} requires non-empty {field}")
        if not isinstance(module["protected_actions"], list):
            errors.append(f"module {module_id} protected_actions must be a list")
        for rel in paths:
            path = (root / rel).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"module {module_id} path escapes repository")
                continue
            if not path.exists():
                missing_paths.add(rel)
    if tuple(module_ids) != MODULE_IDS:
        errors.append("module set must exactly match the 25 D07 modules")
    if len(module_ids) != len(set(module_ids)):
        errors.append("module ids must be unique")
    if missing_paths:
        errors.append("implementation paths missing: " +
                      ", ".join(sorted(missing_paths)))

    entities = data.get("commerce_entities")
    if not isinstance(entities, list):
        errors.append("commerce entities must be a list")
        entities = []
    entity_ids: list[str] = []
    for entity in entities:
        if not isinstance(entity, Mapping):
            errors.append("commerce entity must be an object")
            continue
        entity_ids.append(entity.get("id"))
        for field in ("id", "purpose", "owner_scope", "authoritative_store",
                      "current_status"):
            if not isinstance(entity.get(field), str) or not entity[field]:
                errors.append(f"commerce entity {entity.get('id')} lacks {field}")
    if tuple(entity_ids) != ENTITY_IDS:
        errors.append("commerce entity set must exactly match D07")
    if len(entity_ids) != len(set(entity_ids)):
        errors.append("commerce entity ids must be unique")

    categories = data.get("supported_product_categories")
    if tuple(categories or []) != CATEGORY_IDS:
        errors.append("supported product category set is incomplete")
    launch = data.get("initial_launch_categories")
    if not isinstance(launch, list) or not launch or len(launch) >= len(CATEGORY_IDS):
        errors.append("initial launch must be a non-empty narrow category subset")
    elif not set(launch).issubset(CATEGORY_IDS):
        errors.append("initial launch contains unsupported category")

    type_contracts = data.get("product_type_contracts")
    if not isinstance(type_contracts, list):
        errors.append("product type contracts must be a list")
        type_contracts = []
    type_ids = []
    for contract in type_contracts:
        if not isinstance(contract, Mapping):
            errors.append("product type contract must be an object")
            continue
        type_ids.append(contract.get("id"))
        for field in ("required_fields", "fulfillment_boundary",
                      "security_review", "current_status"):
            if field not in contract or not contract[field]:
                errors.append(f"product type {contract.get('id')} lacks {field}")
    if tuple(type_ids) != TYPE_IDS:
        errors.append("type-specific contracts must cover SaaS, API, download and agent")

    interfaces = data.get("command_query_interfaces")
    if not isinstance(interfaces, list):
        errors.append("command/query interfaces must be a list")
        interfaces = []
    api_ids = []
    for interface in interfaces:
        if not isinstance(interface, Mapping):
            errors.append("interface must be an object")
            continue
        api_ids.append(interface.get("id"))
        for field in ("mode", "request_contract", "response_contract",
                      "authority_boundary", "idempotency"):
            if field not in interface:
                errors.append(f"interface {interface.get('id')} lacks {field}")
    if tuple(api_ids) != API_IDS:
        errors.append("marketplace interface set is incomplete")

    invariants = data.get("commerce_invariants")
    if not isinstance(invariants, Mapping):
        errors.append("commerce invariants are missing")
        invariants = {}
    for key in (
        "products_distinct_from_offers", "vendors_distinct_from_payment_recipients",
        "price_history_preserved", "effective_dates_preserved",
        "listing_does_not_grant_resale_rights", "quote_does_not_charge",
        "recommendation_does_not_purchase", "settlement_candidate_does_not_pay",
        "refund_candidate_does_not_refund", "provider_receipt_not_customer_outcome",
    ):
        if invariants.get(key) is not True:
            errors.append(f"commerce invariant missing: {key}")

    billing = data.get("billing_boundary")
    if not isinstance(billing, Mapping):
        errors.append("billing boundary is missing")
        billing = {}
    for false_key in (
        "live_payment_execution_enabled", "live_refund_execution_enabled",
        "direct_multi_vendor_settlement_enabled",
        "subscription_billing_enabled", "tax_calculation_qualified",
    ):
        if billing.get(false_key) is not False:
            errors.append(f"unsupported billing capability: {false_key}")
    for true_key in ("currency_minor_units_required", "idempotency_required",
                     "provider_reconciliation_required",
                     "double_entry_journal_required_before_launch"):
        if billing.get(true_key) is not True:
            errors.append(f"billing gate missing: {true_key}")

    independence = data.get("brain_independence")
    if not isinstance(independence, Mapping):
        errors.append("Brain-independence contract is missing")
        independence = {}
    for key in (
        "authentication_available_without_brain",
        "order_history_available_without_brain",
        "customer_data_access_available_without_brain",
        "payment_records_available_without_brain",
        "existing_subscriptions_available_without_brain",
        "entitlements_available_without_brain",
        "core_marketplace_available_without_brain",
    ):
        if independence.get(key) is not True:
            errors.append(f"Brain-independence invariant missing: {key}")
    for key in ("brain_can_authorize_purchase", "brain_can_post_financial_journal",
                "brain_can_grant_entitlement"):
        if independence.get(key) is not False:
            errors.append(f"Brain authority prohibition missing: {key}")

    security = data.get("security_controls")
    if not isinstance(security, list):
        errors.append("security controls must be a list")
        security = []
    threat_ids = []
    for row in security:
        if not isinstance(row, Mapping):
            errors.append("security control must be an object")
            continue
        threat_ids.append(row.get("threat"))
        if not isinstance(row.get("controls"), list) or not row["controls"]:
            errors.append(f"threat {row.get('threat')} lacks controls")
        if row.get("current_status") not in ("partial", "missing", "design_only"):
            errors.append(f"threat {row.get('threat')} has invalid status")
    if tuple(threat_ids) != THREAT_IDS:
        errors.append("marketplace threat/control set is incomplete")

    gaps = data.get("integration_gaps")
    if not isinstance(gaps, list) or not gaps:
        errors.append("marketplace integration gaps are missing")
    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current marketplace decision is missing")
        decision = {}
    for unsupported in (
        "universal_marketplace_implemented", "multi_vendor_commerce_authorized",
        "payment_system_qualified", "subscription_entitlement_qualified",
        "production_security_qualified", "customer_demand_verified",
        "scale_authorized",
    ):
        if decision.get(unsupported) is not False:
            errors.append(f"unsupported marketplace claim: {unsupported}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "module_count": len(modules),
        "entity_count": len(entities),
        "category_count": len(categories) if isinstance(categories, list) else 0,
        "type_contract_count": len(type_contracts),
        "interface_count": len(interfaces),
        "security_threat_count": len(security),
        "integration_gap_count": len(gaps) if isinstance(gaps, list) else 0,
        "external_actions_authorized": False,
        "multi_vendor_commerce_authorized": False,
        "universal_marketplace_implemented": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_marketplace(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
