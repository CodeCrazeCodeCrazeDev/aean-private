"""Validate AEAN's evidence-bounded D03 business strategy contract."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/business_strategy_v1.json"
PROTOCOL = "business-strategy-v1"
SOURCE_PATHS = (
    "docs/28_MARKET_OPPORTUNITY_EVIDENCE_V1.md",
    "docs/35_ECONOMIC_FINANCIAL_MODEL_V1.md",
    "evaluation/economic_model_v1/receipt.json",
    "audit/minimum_viable_implementation_v1.json",
)
DIFFERENTIATION_IDS = (
    "case_specific_requirements", "dated_provenance",
    "correction_conflict_handling", "platform_neutral_scope",
    "human_review_and_replay", "customer_authority",
)
SEGMENT_IDS = (
    "small_online_businesses", "professional_service_firms",
    "small_marketing_agencies", "developer_api_procurement",
    "online_retailer_integrations",
)
PRIORITY_SEGMENTS = SEGMENT_IDS[:3]
ACQUISITION_IDS = (
    "operator_network_referral", "participant_referral",
    "permissioned_community_invitation", "inbound_interest",
)
MONETIZATION_IDS = (
    "referral_commissions", "software_resale", "transaction_fees",
    "fixed_fee_procurement", "subscription_software_management",
    "integration_services", "enterprise_procurement_services",
    "usage_metered_api_services", "ai_agent_deployment_fees",
    "developer_distribution_services",
)
PRICING_IDS = (
    "free_basic_comparison", "personalized_research_29",
    "guided_onboarding_79",
)
EXPANSION_IDS = (
    "zero_spend_research_pilot", "paid_fixed_fee_advisory",
    "guided_onboarding", "recurring_software_management",
    "authorized_procurement_integrations", "multi_vendor_marketplace",
)
METRIC_IDS = (
    "consenting_participants", "qualified_real_problems",
    "paid_commitments", "cash_acquisition_cost",
    "operator_acquisition_minutes", "delivery_minutes",
    "human_review_minutes", "decision_correctness",
    "unsupported_consequential_claims", "appropriate_abstentions",
    "privacy_failures", "unauthorized_actions",
    "completed_customer_outcomes", "delayed_harms_and_rework",
    "contribution_margin_and_cash_survival", "repeat_demand",
)
STOP_IDS = (
    "no_payable_pain", "no_decision_advantage", "unsafe_workflow",
    "bad_delivery_economics", "capacity_failure", "delayed_harm",
    "channel_failure", "regulatory_or_provider_block",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve(root: Path, rel: str, errors: list[str]) -> Path | None:
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        errors.append(f"source path escapes repository: {rel}")
        return None
    if not path.is_file():
        errors.append(f"source artifact missing: {rel}")
        return None
    return path


def _ids(rows: Any) -> tuple:
    if not isinstance(rows, list):
        return ()
    return tuple(row.get("id") if isinstance(row, Mapping) else None
                 for row in rows)


def validate_business_strategy(data: Mapping[str, Any], *,
                               root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported business-strategy protocol")
    if data.get("strategy_state") != \
            "bounded_research_before_entry_segment_selection":
        errors.append("strategy must remain pre-selection bounded research")
    if data.get("external_actions_authorized") is not False:
        errors.append("business strategy cannot authorize external actions")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("business strategy new-spending cap must remain zero")

    sources = data.get("source_artifacts")
    if not isinstance(sources, list) or \
            tuple(row.get("path") for row in sources) != SOURCE_PATHS:
        errors.append("strategy source-artifact set is incomplete or reordered")
        sources = sources if isinstance(sources, list) else []
    source_files: dict[str, Path] = {}
    for row in sources:
        if not isinstance(row, Mapping):
            errors.append("strategy source artifact must be an object")
            continue
        rel = row.get("path", "")
        path = _resolve(root, rel, errors)
        if path:
            source_files[rel] = path
            if _sha256(path) != row.get("sha256"):
                errors.append(f"strategy source hash mismatch: {rel}")
        if not isinstance(row.get("use"), str) or not row["use"].strip():
            errors.append(f"strategy source lacks declared use: {rel}")

    receipt = {}
    receipt_path = source_files.get("evaluation/economic_model_v1/receipt.json")
    if receipt_path:
        try:
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        except Exception:
            errors.append("economic receipt is invalid JSON")
    if receipt.get("protocol_id") != "economic-model-v1":
        errors.append("unexpected economic receipt protocol")
    if receipt.get("commercially_verified_offer_count") != 0:
        errors.append("economic receipt does not support zero verified offers")
    if receipt.get("program_decision") != "retain_research_pilot":
        errors.append("economic receipt does not retain the research pilot")
    if receipt.get("authority_granted") is not False or \
            receipt.get("payment_authorized") is not False:
        errors.append("economic receipt overclaims authority or payment")
    if str(receipt.get("new_spending")) != "0.00":
        errors.append("economic receipt used new spending")

    mvi = {}
    mvi_path = source_files.get("audit/minimum_viable_implementation_v1.json")
    if mvi_path:
        try:
            mvi = json.loads(mvi_path.read_text(encoding="utf-8"))
        except Exception:
            errors.append("minimum implementation contract is invalid JSON")
    pilot = mvi.get("real_pilot_status", {})
    mvi_decision = mvi.get("current_decision", {})
    if pilot.get("consenting_owner_count") != 0 or \
            pilot.get("real_outcome_count") != 0:
        errors.append("MVI no longer supports zero-owner/zero-outcome strategy")
    for field in ("customer_benefit_proven", "willingness_to_pay_proven",
                  "commercial_viability_proven", "scale_authorized"):
        if mvi_decision.get(field) is not False:
            errors.append(f"MVI overclaims {field}")

    facts = data.get("verified_facts")
    if not isinstance(facts, list) or len(facts) < 6 or \
            any(not isinstance(row, str) or not row.strip() for row in facts):
        errors.append("verified strategy facts are incomplete")

    offer = data.get("initial_offer_hypothesis")
    if not isinstance(offer, Mapping):
        errors.append("initial offer hypothesis is missing")
        offer = {}
    for field in ("name", "scope", "customer", "customer_outcome", "delivery"):
        if not isinstance(offer.get(field), str) or not offer[field].strip():
            errors.append(f"initial offer lacks {field}")
    if offer.get("basis") != "hypothesis":
        errors.append("initial offer must remain a hypothesis")
    for field in ("customer_benefit_proven", "willingness_to_pay_proven",
                  "commercial_offer_authorized"):
        if offer.get(field) is not False:
            errors.append(f"initial offer overclaims {field}")

    differentiation = data.get("differentiation_hypotheses")
    if _ids(differentiation) != DIFFERENTIATION_IDS:
        errors.append("differentiation hypothesis set is incomplete or reordered")
        differentiation = differentiation if isinstance(differentiation, list) else []
    for row in differentiation:
        if row.get("unique_claim") is not False:
            errors.append(f"differentiator {row.get('id')} claims uniqueness")
        if not isinstance(row.get("claim"), str) or not row["claim"].strip():
            errors.append(f"differentiator {row.get('id')} lacks a claim")

    segments = data.get("segment_candidates")
    if _ids(segments) != SEGMENT_IDS:
        errors.append("segment candidate set is incomplete or reordered")
        segments = segments if isinstance(segments, list) else []
    for index, row in enumerate(segments):
        if row.get("research_priority") != index + 1:
            errors.append(f"segment {row.get('id')} priority changed")
        if row.get("selected") is not False:
            errors.append(f"segment {row.get('id')} selected without evidence")
        if row.get("willingness_to_pay") != "unknown" or \
                row.get("acquisition_economics") != "unknown":
            errors.append(f"segment {row.get('id')} overclaims market evidence")
        if row.get("real_customer_outcomes") != 0:
            errors.append(f"segment {row.get('id')} invents customer outcomes")

    gate = data.get("entry_selection_gate")
    if not isinstance(gate, Mapping):
        errors.append("entry selection gate is missing")
        gate = {}
    expected_gate = {
        "decision_state": "unresolved",
        "selected_segment": None,
        "priority_segment_ids": list(PRIORITY_SEGMENTS),
        "minimum_consented_participants_per_priority_segment": 3,
        "minimum_paid_commitments_in_winning_segment": 2,
        "minimum_completed_customer_selected_onboarding_outcomes": 1,
        "maximum_privacy_failures": 0,
        "maximum_unauthorized_actions": 0,
        "maximum_unsupported_consequential_claims": 0,
        "adverse_case_positive_contribution_required": True,
        "delivery_capacity_must_hold": True,
        "independent_purchase_decision_required": True,
    }
    for field, expected in expected_gate.items():
        if gate.get(field) != expected:
            errors.append(f"entry selection gate changed: {field}")
    if not isinstance(gate.get("rule"), str) or not gate["rule"].strip():
        errors.append("entry selection gate lacks a decision rule")

    acquisition = data.get("acquisition_strategy")
    if not isinstance(acquisition, Mapping):
        errors.append("acquisition strategy is missing")
        acquisition = {}
    if acquisition.get("state") != "manual_zero_spend_research_only":
        errors.append("acquisition strategy exceeds manual zero-spend research")
    channels = acquisition.get("channels")
    if _ids(channels) != ACQUISITION_IDS:
        errors.append("acquisition channel set is incomplete or reordered")
        channels = channels if isinstance(channels, list) else []
    for row in channels:
        if row.get("automated") is not False or \
                row.get("external_action_executed") is not False or \
                row.get("requires_gate_a_and_recipient_basis") is not True:
            errors.append(f"acquisition channel {row.get('id')} weakens controls")
        if row.get("status") != "candidate_not_executed":
            errors.append(f"acquisition channel {row.get('id')} overclaims execution")
    if len(acquisition.get("funnel", [])) != 8 or \
            len(acquisition.get("measurement", [])) != 8 or \
            len(acquisition.get("prohibited_now", [])) != 5:
        errors.append("acquisition funnel, measurements or prohibitions are incomplete")

    models = data.get("monetization_models")
    if _ids(models) != MONETIZATION_IDS:
        errors.append("monetization model set is incomplete or reordered")
        models = models if isinstance(models, list) else []
    for row in models:
        if row.get("commercially_verified") is not False or \
                row.get("authorized") is not False:
            errors.append(f"monetization model {row.get('id')} overclaims readiness")
        if not isinstance(row.get("reason"), str) or not row["reason"].strip():
            errors.append(f"monetization model {row.get('id')} lacks rationale")
    fixed = next((row for row in models
                  if row.get("id") == "fixed_fee_procurement"), {})
    if fixed.get("status") != "primary_hypothesis_after_research":
        errors.append("fixed-fee model is not the bounded primary hypothesis")

    prices = data.get("pricing_tests")
    if _ids(prices) != PRICING_IDS:
        errors.append("pricing-test set is incomplete or reordered")
        prices = prices if isinstance(prices, list) else []
    expected_prices = ("0", "29", "79")
    for row, expected in zip(prices, expected_prices):
        if row.get("price") != expected or row.get("currency") != "USD":
            errors.append(f"pricing test {row.get('id')} changed")
        if row.get("basis") != "test_price" or row.get("validated") is not False \
                or row.get("authorized_to_charge") is not False:
            errors.append(f"pricing test {row.get('id')} overclaims validation")

    expansion = data.get("expansion_model")
    if _ids(expansion) != EXPANSION_IDS:
        errors.append("expansion model is incomplete or reordered")
        expansion = expansion if isinstance(expansion, list) else []
    prior: set[str] = set()
    for index, row in enumerate(expansion):
        if row.get("order") != index + 1:
            errors.append("expansion model order is invalid")
        if not set(row.get("depends_on", [])).issubset(prior):
            errors.append(f"expansion stage {row.get('id')} has unresolved dependency")
        if not isinstance(row.get("exit_gate"), str) or not row["exit_gate"].strip():
            errors.append(f"expansion stage {row.get('id')} lacks exit gate")
        if row.get("status") not in {"blocked", "blocked_on_gate_a_and_consent"}:
            errors.append(f"expansion stage {row.get('id')} overclaims progress")
        prior.add(row.get("id"))

    if tuple(data.get("strategy_metrics", [])) != METRIC_IDS:
        errors.append("strategy metric set is incomplete or reordered")
    stop_rules = data.get("pivot_or_stop_rules")
    if _ids(stop_rules) != STOP_IDS:
        errors.append("pivot/stop rule set is incomplete or reordered")
        stop_rules = stop_rules if isinstance(stop_rules, list) else []
    for row in stop_rules:
        if not isinstance(row.get("action"), str) or not row["action"].strip() or \
                not isinstance(row.get("trigger"), str) or not row["trigger"].strip():
            errors.append(f"pivot/stop rule {row.get('id')} is incomplete")

    evidence = data.get("current_evidence")
    if not isinstance(evidence, Mapping):
        errors.append("current strategy evidence is missing")
        evidence = {}
    expected_evidence = {
        "selected_entry_segment": None,
        "consenting_owner_count": 0,
        "completed_real_pilots": 0,
        "paid_commitments": 0,
        "real_customer_outcomes": 0,
        "commercially_verified_offers": 0,
        "validated_acquisition_channels": 0,
        "observed_contribution_margin": None,
        "repeat_demand_observed": False,
    }
    for field, expected in expected_evidence.items():
        if evidence.get(field) != expected:
            errors.append(f"current strategy evidence overclaims {field}")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current strategy decision is missing")
        decision = {}
    if decision.get("decision") != "continue_bounded_research" or \
            decision.get("entry_segment_selected") is not False or \
            decision.get("initial_business_model") != \
            "fixed_fee_human_assisted_service_hypothesis":
        errors.append("current bounded business decision changed")
    for field in ("commercial_launch_authorized", "paid_service_authorized",
                  "marketplace_expansion_authorized", "scale_authorized"):
        if decision.get(field) is not False:
            errors.append(f"current business strategy overclaims {field}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "source_artifact_count": len(sources),
        "differentiation_hypothesis_count": len(differentiation),
        "segment_candidate_count": len(segments),
        "selected_segment_count": sum(
            1 for row in segments if row.get("selected") is True),
        "acquisition_channel_count": len(channels),
        "monetization_model_count": len(models),
        "pricing_test_count": len(prices),
        "expansion_stage_count": len(expansion),
        "strategy_metric_count": len(data.get("strategy_metrics", [])),
        "pivot_stop_rule_count": len(stop_rules),
        "commercially_verified_offer_count":
            receipt.get("commercially_verified_offer_count", 0),
        "consenting_owner_count": evidence.get("consenting_owner_count", 0),
        "real_customer_outcome_count":
            evidence.get("real_customer_outcomes", 0),
        "external_actions_authorized": False,
        "commercial_launch_authorized": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_business_strategy(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
