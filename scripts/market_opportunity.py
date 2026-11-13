"""Validate AEAN's D02 market-opportunity evidence contract."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/market_opportunity_v1.json"
PROTOCOL = "market-opportunity-v1"
SOURCE_IDS = (
    "aws_marketplace_faq", "microsoft_purchasing_overview",
    "microsoft_procurement_overview", "google_marketplace_partners",
    "google_private_offers", "salesforce_security_review",
    "salesforce_installation_guide", "shopify_app_requirements",
    "capterra_comparison", "g2_comparison", "tropic_platform_overview",
    "vendr_renewals", "vendr_procurement_automation",
)
SYSTEM_IDS = (
    "aws_marketplace", "microsoft_marketplace", "google_cloud_marketplace",
    "salesforce_appexchange", "shopify_app_store",
    "comparison_platforms", "procurement_platforms",
)
REJECTED_IDS = (
    "no_amazon_for_software", "no_cloud_software_commerce",
    "no_cross_category_comparison", "no_procurement_operating_system",
    "aean_first_ai_procurement_platform",
)
GAP_IDS = (
    "small_firm_one_decision_service", "cross_platform_requirements",
    "case_specific_evidence", "procurement_workflow_seam",
    "guided_onboarding_gap",
)
SEGMENT_IDS = (
    "small_online_businesses", "professional_service_firms",
    "small_marketing_agencies", "developer_api_procurement",
    "online_retailer_integrations",
)
PRIORITY_SEGMENTS = SEGMENT_IDS[:3]
EVIDENCE_ZERO_FIELDS = (
    "consenting_customer_interviews", "completed_real_comparisons",
    "paid_commitments", "independent_purchases",
    "completed_onboarding_outcomes", "validated_gap_hypotheses",
    "selected_entry_segments", "measured_acquisition_channels",
    "measured_delivery_economics",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _ids(rows: Any) -> tuple:
    if not isinstance(rows, list):
        return ()
    return tuple(row.get("id") if isinstance(row, Mapping) else None
                 for row in rows)


def validate_market_opportunity(data: Mapping[str, Any], *,
                                root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported market-opportunity protocol")
    if data.get("research_state") != \
            "public_landscape_current_customer_demand_unmeasured":
        errors.append("market research state overclaims customer evidence")
    if data.get("external_actions_authorized") is not False:
        errors.append("market research cannot authorize external action")
    if str(data.get("new_spending_cap")) != "0":
        errors.append("market research new-spending cap must remain zero")

    source_doc = data.get("source_document")
    if not isinstance(source_doc, Mapping):
        errors.append("market source document binding is missing")
        source_doc = {}
    rel = source_doc.get("path")
    if rel != "docs/28_MARKET_OPPORTUNITY_EVIDENCE_V1.md":
        errors.append("unexpected market source document")
    path = (root / str(rel)).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        errors.append("market source document escapes repository")
        path = None
    if path is not None:
        if not path.is_file():
            errors.append("market source document is missing")
        elif _sha256(path) != source_doc.get("sha256"):
            errors.append("market source document hash mismatch")

    sources = data.get("source_records")
    if _ids(sources) != SOURCE_IDS:
        errors.append("market source-record set is incomplete or reordered")
        sources = sources if isinstance(sources, list) else []
    source_ids = set()
    for row in sources:
        source_id = row.get("id")
        source_ids.add(source_id)
        if not isinstance(row.get("provider"), str) or not row["provider"].strip():
            errors.append(f"market source {source_id} lacks provider")
        url = row.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            errors.append(f"market source {source_id} lacks HTTPS URL")
        if row.get("retrieved_on") != "2026-11-13":
            errors.append(f"market source {source_id} has wrong retrieval date")
        expected_status = ("partial_interactive_block" if
                           source_id == "salesforce_security_review" else
                           "accessed")
        if row.get("retrieval_status") != expected_status:
            errors.append(f"market source {source_id} hides retrieval status")
        if row.get("basis") not in {"provider_documentation",
                                    "provider_product_page"}:
            errors.append(f"market source {source_id} has invalid basis")
        if row.get("provider_claim_only") is not True or \
                row.get("independently_verified") is not False:
            errors.append(f"market source {source_id} launders provider claims")

    limitations = data.get("access_limitations")
    if not isinstance(limitations, list) or len(limitations) != 1:
        errors.append("market access limitations are incomplete")
        limitations = limitations if isinstance(limitations, list) else []
    if limitations:
        row = limitations[0]
        if row.get("source_id") != "salesforce_security_review" or \
                not isinstance(row.get("failure"), str) or not row["failure"] or \
                not isinstance(row.get("handling"), str) or not row["handling"]:
            errors.append("Salesforce access limitation is not preserved")

    systems = data.get("market_systems")
    if _ids(systems) != SYSTEM_IDS:
        errors.append("market-system set is incomplete or reordered")
        systems = systems if isinstance(systems, list) else []
    for row in systems:
        system_id = row.get("id")
        if not isinstance(row.get("providers"), list) or not row["providers"]:
            errors.append(f"market system {system_id} lacks provider")
        refs = row.get("source_ids")
        if not isinstance(refs, list) or not refs or \
                not set(refs).issubset(source_ids):
            errors.append(f"market system {system_id} has invalid sources")
        if not isinstance(row.get("documented_capabilities"), list) or \
                len(row["documented_capabilities"]) < 4:
            errors.append(f"market system {system_id} lacks capability coverage")
        for field in ("ruled_out_claim", "possible_gap_hypothesis"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"market system {system_id} lacks {field}")
        if row.get("gap_verified") is not False or \
                row.get("customer_demand_evidence") is not False:
            errors.append(f"market system {system_id} overclaims opportunity evidence")

    rejected = data.get("rejected_claims")
    if _ids(rejected) != REJECTED_IDS:
        errors.append("rejected market-claim set is incomplete or reordered")
        rejected = rejected if isinstance(rejected, list) else []
    for row in rejected:
        if row.get("rejected") is not True or \
                not isinstance(row.get("claim"), str) or not row["claim"].strip():
            errors.append(f"rejected claim {row.get('id')} is not explicit")

    gaps = data.get("gap_hypotheses")
    if _ids(gaps) != GAP_IDS:
        errors.append("market gap-hypothesis set is incomplete or reordered")
        gaps = gaps if isinstance(gaps, list) else []
    for row in gaps:
        if row.get("verified") is not False:
            errors.append(f"gap hypothesis {row.get('id')} is overclaimed")
        if not isinstance(row.get("hypothesis"), str) or not row["hypothesis"].strip():
            errors.append(f"gap hypothesis {row.get('id')} lacks statement")

    segments = data.get("candidate_segments")
    if _ids(segments) != SEGMENT_IDS:
        errors.append("market candidate-segment set is incomplete or reordered")
        segments = segments if isinstance(segments, list) else []
    for row in segments:
        segment_id = row.get("id")
        if row.get("selected") is not False:
            errors.append(f"segment {segment_id} selected without customer evidence")
        if row.get("pain") != "plausible_not_validated" or \
                row.get("willingness_to_pay") != "unknown" or \
                row.get("acquisition_cost") != "unknown" or \
                row.get("delivery_economics") != "unknown":
            errors.append(f"segment {segment_id} overclaims market evidence")
        if row.get("real_outcomes") != 0:
            errors.append(f"segment {segment_id} invents real outcomes")

    protocol = data.get("customer_research_protocol")
    if not isinstance(protocol, Mapping):
        errors.append("customer research protocol is missing")
        protocol = {}
    expected = {
        "priority_segments": list(PRIORITY_SEGMENTS),
        "minimum_consented_participants_per_priority_segment": 3,
        "same_interview_and_task_protocol": True,
        "record_refusals_and_silence_without_inventing_reason": True,
        "minimum_paid_commitments_in_selected_segment": 2,
        "minimum_completed_customer_selected_onboarding_outcomes": 1,
        "maximum_privacy_failures": 0,
        "maximum_unauthorized_actions": 0,
        "maximum_unsupported_consequential_claims": 0,
    }
    for field, value in expected.items():
        if protocol.get(field) != value:
            errors.append(f"customer research protocol changed: {field}")
    if not isinstance(protocol.get("measure"), list) or \
            len(protocol["measure"]) != 8:
        errors.append("customer research measurements are incomplete")

    evidence = data.get("current_evidence")
    if not isinstance(evidence, Mapping):
        errors.append("current market evidence is missing")
        evidence = {}
    for field in EVIDENCE_ZERO_FIELDS:
        if evidence.get(field) != 0:
            errors.append(f"current market evidence overclaims {field}")

    decision = data.get("current_decision")
    if not isinstance(decision, Mapping):
        errors.append("current market decision is missing")
        decision = {}
    if decision.get("decision") != \
            "retain_competing_hypotheses_and_collect_customer_evidence":
        errors.append("current market decision changed")
    for field in ("entry_segment_selected", "market_gap_verified",
                  "market_size_claim_supported",
                  "product_market_fit_claim_supported",
                  "commercial_launch_authorized", "scale_authorized"):
        if decision.get(field) is not False:
            errors.append(f"current market decision overclaims {field}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "source_record_count": len(sources),
        "access_limitation_count": len(limitations),
        "market_system_count": len(systems),
        "rejected_claim_count": len(rejected),
        "gap_hypothesis_count": len(gaps),
        "verified_gap_count": sum(
            1 for row in gaps if row.get("verified") is True),
        "candidate_segment_count": len(segments),
        "selected_segment_count": sum(
            1 for row in segments if row.get("selected") is True),
        "consenting_customer_interview_count":
            evidence.get("consenting_customer_interviews", 0),
        "real_outcome_count": sum(
            row.get("real_outcomes", 0) for row in segments
            if isinstance(row.get("real_outcomes"), int)),
        "external_actions_authorized": False,
        "market_gap_verified": False,
        "commercial_launch_authorized": False,
        "scale_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_market_opportunity(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
