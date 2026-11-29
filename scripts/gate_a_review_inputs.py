"""Validate Gate-A data-role and recruitment review briefing inputs."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "templates/gate_a_review_inputs_v1.json"
PROTOCOL = "gate-a-review-inputs-v1"
PLACEHOLDER = re.compile(
    r"(^|\b)(todo|tbd|replace|example|not set|unknown|_{3,})(\b|$)", re.I)
SOURCE_IDS = {
    "kenya-data-protection-act",
    "kenya-data-protection-general-regulations",
    "odpc-registration-guidance",
    "odpc-registration-faq",
    "odpc-dpia-guidance",
    "odpc-research-guidance",
    "odpc-self-assessment",
    "odpc-data-subject-rights",
    "ca-sector-regulations-index",
}
DATA_ROLE_QUESTIONS = {
    "controller_processor_or_joint_role",
    "lawful_basis_by_processing_purpose",
    "odpc_registration_required_or_exempt",
    "registration_category_if_required",
    "dpia_required_or_not_and_why",
    "research_guidance_applicability",
    "processor_agreements_required",
    "cross_border_safeguards_required",
    "privacy_notice_changes_required",
    "retention_and_deletion_changes_required",
    "security_controls_required",
    "conditions_before_non_public_collection",
}
RECRUITMENT_QUESTIONS = {
    "is_selected_method_direct_marketing",
    "is_prior_consent_required",
    "is_not_applicable_supportable",
    "source_of_contact_permitted",
    "identity_disclosure_required",
    "opt_out_and_suppression_requirements",
    "channel_specific_rules",
    "time_or_frequency_limits",
    "recording_or_monitoring_rules",
    "conditions_before_first_invitation",
}
PROHIBITED_CHANNELS = {
    "automated_calling", "bulk_email", "purchased_contact_list",
    "scraped_contact_list", "ai_voice_call",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _usable(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not \
        PLACEHOLDER.search(value.strip())


def _list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(_usable(item)
                                                           for item in value)


def _sources(value: Any, errors: list[str]) -> None:
    if not isinstance(value, list):
        errors.append("official_sources must be a list")
        return
    ids = {row.get("source_id") for row in value if isinstance(row, Mapping)}
    if ids != SOURCE_IDS or len(value) != len(SOURCE_IDS):
        errors.append("official_sources must contain the exact current source set")
    for row in value:
        if not isinstance(row, Mapping):
            errors.append("official source row must be an object")
            continue
        for name in ("source_id", "publisher", "url", "retrieved_at",
                     "provenance", "verification_status", "review_use"):
            if not _usable(row.get(name)):
                errors.append(f"source {row.get('source_id')} missing {name}")
        if row.get("provenance") != "official_public_source":
            errors.append(f"source {row.get('source_id')} has invalid provenance")
        if row.get("verification_status") != \
                "retrieved_not_professionally_interpreted":
            errors.append(
                f"source {row.get('source_id')} launders legal verification")


def validate_bundle(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    data_blockers: list[str] = []
    recruitment_blockers: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("status") != "unresolved_review_inputs":
        errors.append("review-input status must remain unresolved")
    _sources(data.get("official_sources"), errors)

    common = data.get("common_pilot_facts")
    if not isinstance(common, Mapping):
        common = {}
        errors.append("common_pilot_facts is required")
    for name in ("pilot_id", "jurisdiction", "service_description"):
        if not _usable(common.get(name)):
            errors.append(f"common_pilot_facts.{name} is required")
    for name in ("zero_new_spending", "manual_delivery_only",
                 "non_public_collection_not_started"):
        if common.get(name) is not True:
            errors.append(f"common_pilot_facts.{name} must remain true")
    for name in ("external_actions_authorized", "recruitment_authorized",
                 "payment_authorized"):
        if common.get(name) is not False:
            errors.append(f"common_pilot_facts.{name} must remain false")
    if common.get("participant_pack_candidate_ready") is not True:
        data_blockers.append("common_pilot_facts.participant_pack_candidate_ready")
        recruitment_blockers.append(
            "common_pilot_facts.participant_pack_candidate_ready")

    data_role = data.get("data_role_brief")
    if not isinstance(data_role, Mapping):
        data_role = {}
        errors.append("data_role_brief is required")
    facts = data_role.get("operator_facts")
    if not isinstance(facts, Mapping):
        facts = {}
        errors.append("data_role_brief.operator_facts is required")
    for name in ("operator_entity_or_alias", "purpose_and_means_decision_maker",
                 "actual_processing_environment", "incident_contact_route"):
        if not _usable(facts.get(name)):
            data_blockers.append(f"data_role_brief.operator_facts.{name}")
    for name in ("data_subject_categories", "personal_data_categories",
                 "processing_operations", "storage_locations",
                 "security_controls"):
        if not _list(facts.get(name)):
            data_blockers.append(f"data_role_brief.operator_facts.{name}")
    if facts.get("sensitive_personal_data_collected") is not False:
        data_blockers.append(
            "data_role_brief.operator_facts.sensitive_personal_data_collected")
    if facts.get("transfer_outside_kenya_authorized") is not False:
        errors.append("data-role brief cannot authorize transfer outside Kenya")
    processors = facts.get("processors_or_external_services")
    if not isinstance(processors, list) or any(not _usable(item)
                                               for item in processors):
        data_blockers.append(
            "data_role_brief.operator_facts.processors_or_external_services")
    if not processors and facts.get("processors_confirmed_none") is not True:
        data_blockers.append(
            "data_role_brief.operator_facts.processors_confirmed_none")
    for name in ("employee_count", "annual_turnover_kes"):
        value = facts.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or \
                not math.isfinite(value) or value < 0:
            data_blockers.append(f"data_role_brief.operator_facts.{name}")
    if set(data_role.get("review_questions", [])) != DATA_ROLE_QUESTIONS:
        errors.append("data-role professional-review questions are incomplete")
    if data_role.get("role_determination") != "unresolved":
        errors.append("software cannot determine controller/processor role")
    if data_role.get("registration_determination") != "unresolved":
        errors.append("software cannot determine ODPC registration status")
    if data_role.get("dpia_determination") != "unresolved":
        errors.append("software cannot determine DPIA applicability")
    if data_role.get("professional_review_ref") is not None:
        errors.append("unreviewed brief cannot contain professional review ref")

    recruitment = data.get("recruitment_method_brief")
    if not isinstance(recruitment, Mapping):
        recruitment = {}
        errors.append("recruitment_method_brief is required")
    rfacts = recruitment.get("operator_facts")
    if not isinstance(rfacts, Mapping):
        rfacts = {}
        errors.append("recruitment_method_brief.operator_facts is required")
    channel = rfacts.get("selected_channel")
    if not _usable(channel):
        recruitment_blockers.append(
            "recruitment_method_brief.operator_facts.selected_channel")
    elif channel in PROHIBITED_CHANNELS:
        errors.append(f"selected recruitment channel is prohibited: {channel}")
    for name in ("source_of_contact", "research_invitation_purpose",
                 "identity_disclosure_text", "opt_out_route",
                 "suppression_record_location", "contact_hours"):
        if not _usable(rfacts.get(name)):
            recruitment_blockers.append(
                f"recruitment_method_brief.operator_facts.{name}")
    for name in ("prior_relationship", "prior_invitation_consent",
                 "manual_one_to_one", "personal_data_used",
                 "identity_disclosed", "no_charge_opt_out",
                 "recording_or_monitoring"):
        if not isinstance(rfacts.get(name), bool):
            recruitment_blockers.append(
                f"recruitment_method_brief.operator_facts.{name}")
    count = rfacts.get("planned_recipient_count")
    if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
        recruitment_blockers.append(
            "recruitment_method_brief.operator_facts.planned_recipient_count")
    if rfacts.get("automated") is not False or \
            rfacts.get("bulk_send") is not False:
        errors.append("automated or bulk recruitment is outside Gate-A scope")
    if set(recruitment.get("review_questions", [])) != RECRUITMENT_QUESTIONS:
        errors.append("recruitment professional-review questions are incomplete")
    if recruitment.get("direct_marketing_determination") != "unresolved":
        errors.append("software cannot determine direct-marketing applicability")
    if recruitment.get("not_applicable_claimed") is not False:
        errors.append("unreviewed recruitment cannot claim not_applicable")
    if recruitment.get("professional_review_ref") is not None:
        errors.append("unreviewed recruitment cannot contain review ref")

    for name in ("professional_review_completed",
                 "commercial_readiness_records_created", "gate_a_passed",
                 "recruitment_authorized", "pilot_execution_authorized",
                 "legal_clearance"):
        if data.get(name) is not False:
            errors.append(f"unsupported review-input claim: {name}")

    data_blockers = sorted(set(data_blockers))
    recruitment_blockers = sorted(set(recruitment_blockers))
    data_ready = not errors and not data_blockers
    recruitment_ready = not errors and not recruitment_blockers
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "data_role_blockers": data_blockers,
        "data_role_blocker_count": len(data_blockers),
        "data_role_brief_ready_for_professional_review": data_ready,
        "recruitment_blockers": recruitment_blockers,
        "recruitment_blocker_count": len(recruitment_blockers),
        "recruitment_brief_ready_for_professional_review": recruitment_ready,
        "ready_for_external_review": data_ready and recruitment_ready,
        "role_determination": "unresolved",
        "registration_determination": "unresolved",
        "dpia_determination": "unresolved",
        "direct_marketing_determination": "unresolved",
        "professional_review_completed": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "legal_clearance": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "show"))
    parser.add_argument("--input", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = _load(args.input)
    if args.command == "show":
        print(json.dumps(data, indent=2, sort_keys=True))
        return 0
    result = validate_bundle(data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ready_for_external_review"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
