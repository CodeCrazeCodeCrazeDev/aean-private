"""Validate and render AEAN's draft Gate-A participant information pack."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "templates/gate_a_participant_pack_v1.json"
PROTOCOL = "gate-a-participant-pack-v1"
PACK_STATUSES = {"draft_not_for_use", "candidate_ready_for_independent_review"}
CONTROL_IDS = (
    "consent_and_withdrawal",
    "privacy_notice",
    "incident_and_complaint_route",
)
INCIDENT_STATES = (
    "detected", "triaged", "contained", "participant_notified",
    "corrected_or_deleted", "closed", "post_incident_reviewed",
)
PLACEHOLDER = re.compile(
    r"(^|\b)(todo|tbd|replace|example|not set|unknown|_{3,})(\b|$)", re.I)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _usable(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not \
        PLACEHOLDER.search(value.strip())


def _positive_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and \
        value > 0


def validate_pack(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    blockers: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("status") not in PACK_STATUSES:
        errors.append("invalid pack status")

    pilot = data.get("pilot")
    if not isinstance(pilot, Mapping):
        pilot = {}
        errors.append("pilot section is required")
    for name in ("pilot_id", "service_description", "jurisdiction"):
        if not _usable(pilot.get(name)):
            errors.append(f"pilot.{name} is required")
    required_true = ("zero_new_spending", "manual_delivery_only",
                     "non_public_collection_not_started")
    required_false = (
        "external_actions_authorized", "purchase_authorized",
        "vendor_contact_authorized", "provisioning_authorized",
        "payment_authorized",
    )
    for name in required_true:
        if pilot.get(name) is not True:
            errors.append(f"pilot.{name} must remain true")
    for name in required_false:
        if pilot.get(name) is not False:
            errors.append(f"pilot.{name} must remain false")

    operator = data.get("operator")
    if not isinstance(operator, Mapping):
        operator = {}
        errors.append("operator section is required")
    for name in ("operator_alias", "participant_contact_route",
                 "escalation_route", "incident_record_location"):
        if not _usable(operator.get(name)):
            blockers.append(f"operator.{name}")
    for name in ("acknowledgement_hours", "incident_retention_days"):
        if not _positive_number(operator.get(name)):
            blockers.append(f"operator.{name}")
    if operator.get("details_confirmed_by_operator") is not True:
        blockers.append("operator.details_confirmed_by_operator")

    privacy = data.get("privacy_notice")
    if not isinstance(privacy, Mapping):
        privacy = {}
        errors.append("privacy_notice section is required")
    for name in ("purposes", "data_categories", "prohibited_data",
                 "access_roles", "residual_data_limits"):
        value = privacy.get(name)
        if not isinstance(value, list) or not value or any(
                not _usable(item) for item in value):
            errors.append(f"privacy_notice.{name} must be a nonempty list")
    privacy_text = json.dumps(privacy, sort_keys=True).lower()
    for term in ("credential", "payment", "tombstone", "backup", "export"):
        if term not in privacy_text:
            errors.append(f"privacy notice missing required boundary: {term}")
    if privacy.get("external_transfer_authorized") is not False:
        errors.append("privacy notice cannot authorize external transfer")
    if privacy.get("actual_processing_environment_confirmed") is not True:
        blockers.append("privacy_notice.actual_processing_environment_confirmed")
    if not _positive_number(privacy.get("retention_days_after_final_followup")):
        blockers.append("privacy_notice.retention_days_after_final_followup")
    for name in ("correction_route", "deletion_route", "complaint_route",
                 "processing_environment_description"):
        if not _usable(privacy.get(name)):
            blockers.append(f"privacy_notice.{name}")

    consent = data.get("consent_procedure")
    if not isinstance(consent, Mapping):
        consent = {}
        errors.append("consent_procedure section is required")
    for name in (
            "invitation_is_not_consent", "owner_authority_required",
            "active_consent_before_non_public_data",
            "retention_deletion_choice_required", "withdrawal_stops_processing",
            "separate_owner_record_required"):
        if consent.get(name) is not True:
            errors.append(f"consent_procedure.{name} must remain true")
    scope_fields = consent.get("owner_record_fields")
    required_fields = {
        "owner_alias", "authority_basis", "allowed_information",
        "excluded_information", "viewers", "purpose", "consented_at",
        "expires_at", "retention_or_deletion_choice", "withdrawal_route",
        "operator_confirmation",
    }
    if not isinstance(scope_fields, list) or set(scope_fields) != required_fields:
        errors.append("consent owner-record fields are incomplete")
    if not _positive_number(consent.get("maximum_consent_days")):
        blockers.append("consent_procedure.maximum_consent_days")
    for name in ("withdrawal_route", "operator_confirmation_method"):
        if not _usable(consent.get(name)):
            blockers.append(f"consent_procedure.{name}")

    incident = data.get("incident_and_complaint_procedure")
    if not isinstance(incident, Mapping):
        incident = {}
        errors.append("incident_and_complaint_procedure section is required")
    if tuple(incident.get("states", [])) != INCIDENT_STATES:
        errors.append("incident states are incomplete or reordered")
    for name in ("stop_new_processing", "preserve_minimum_audit_evidence",
                 "restrict_access", "honest_deletion_limits",
                 "reopen_affected_conclusions"):
        if incident.get(name) is not True:
            errors.append(f"incident procedure invariant missing: {name}")
    for name in ("participant_route", "operator_route", "escalation_route"):
        if not _usable(incident.get(name)):
            blockers.append(f"incident_and_complaint_procedure.{name}")
    if not _positive_number(incident.get("acknowledgement_hours")):
        blockers.append(
            "incident_and_complaint_procedure.acknowledgement_hours")

    if data.get("owner_consent_recorded") is not False:
        errors.append("this documentation pack cannot record owner consent")
    if data.get("professional_review_completed") is not False:
        errors.append("this draft cannot claim professional review")
    for name in ("commercial_readiness_records_created", "gate_a_passed",
                 "pilot_execution_authorized", "legal_clearance"):
        if data.get(name) is not False:
            errors.append(f"unsupported participant-pack claim: {name}")

    blockers = sorted(set(blockers))
    ready = not errors and not blockers
    candidate_controls = [
        {"control_name": name, "evidence_kind": "internal_procedure",
         "ready_for_independent_review": ready,
         "commercial_readiness_record_created": False}
        for name in CONTROL_IDS
    ]
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "blockers": blockers,
        "blocker_count": len(blockers),
        "candidate_controls": candidate_controls,
        "documentation_ready_for_independent_review": ready,
        "participant_notice_renderable": ready,
        "missing_external_controls": [
            "data_role_and_odpc_assessment",
            "direct_marketing_assessment",
            "independent_review_of_technical_receipt",
            "owner_specific_consent_after_document_review",
        ],
        "owner_consent_recorded": False,
        "professional_review_completed": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "pilot_execution_authorized": False,
        "legal_clearance": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "new_spending": "0",
    }


def render_notice(data: Mapping[str, Any]) -> dict[str, Any]:
    result = validate_pack(data)
    if not result["participant_notice_renderable"]:
        return {**result, "rendered": False, "markdown": None}
    pilot = data["pilot"]
    operator = data["operator"]
    privacy = data["privacy_notice"]
    consent = data["consent_procedure"]
    markdown = f"""# Participant information — draft for independent review

Service: {pilot['service_description']}

Operator: {operator['operator_alias']}
Contact, correction, deletion, withdrawal and complaints: {operator['participant_contact_route']}
Expected acknowledgement: within {operator['acknowledgement_hours']} hours.
Escalation route: {operator['escalation_route']}

## Purpose and information

Purposes: {'; '.join(privacy['purposes'])}

Information requested: {'; '.join(privacy['data_categories'])}

Do not provide: {'; '.join(privacy['prohibited_data'])}

Access is limited to: {'; '.join(privacy['access_roles'])}

Processing environment: {privacy['processing_environment_description']}
No external transfer is authorized. Records are scheduled for deletion within
{privacy['retention_days_after_final_followup']} days after final follow-up, or
earlier on a valid withdrawal/deletion request, subject to the limits below.

Residual-data limits: {'; '.join(privacy['residual_data_limits'])}

## Choice and control

An invitation or positive reply is not consent. A separate owner record is
required before non-public data is collected. Consent lasts no more than
{consent['maximum_consent_days']} days, can be narrower, and can be withdrawn
through {consent['withdrawal_route']}. Withdrawal stops new processing.

AEAN will not purchase software, contact vendors, provision accounts, install
software or make payments. The participant makes every external decision.

## Incidents and complaints

New processing stops on a complaint or suspected incident. AEAN restricts
access, preserves only the minimum audit evidence, assesses correction/deletion
and reopens affected conclusions. Incident records are kept at
{operator['incident_record_location']} for {operator['incident_retention_days']}
days. This document is a review candidate and is not legal clearance.
"""
    return {**result, "rendered": True, "markdown": markdown}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "render", "show"))
    parser.add_argument("--input", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = _load(args.input)
    if args.command == "check":
        result = validate_pack(data)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["documentation_ready_for_independent_review"] else 1
    if args.command == "render":
        result = render_notice(data)
        if result["rendered"]:
            print(result["markdown"], end="")
            return 0
        print(json.dumps(result, indent=2, sort_keys=True))
        return 1
    print(json.dumps(data, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
