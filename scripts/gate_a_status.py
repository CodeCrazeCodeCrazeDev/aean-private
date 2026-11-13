"""Derive one read-only status matrix for AEAN research-pilot Gate A.

The command validates three upstream source contracts and reports field names
that still block review.  It neither copies participant values nor writes to
the kernel, records consent, or grants authority.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from scripts.gate_a_participant_pack import validate_pack
from scripts.gate_a_review_inputs import validate_bundle
from scripts.gate_a_technical_evidence import validate_receipt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/gate_a_status_v1.json"
TECHNICAL_DEFAULT = ROOT / "audit/gate_a_technical_evidence_v1.json"
PARTICIPANT_DEFAULT = ROOT / "templates/gate_a_participant_pack_v1.json"
REVIEW_DEFAULT = ROOT / "templates/gate_a_review_inputs_v1.json"
PROTOCOL = "gate-a-status-v1"

SOURCE_CONTRACTS = {
    "technical_evidence": {
        "path": "audit/gate_a_technical_evidence_v1.json",
        "protocol_id": "gate-a-technical-evidence-v1",
    },
    "participant_pack": {
        "path": "templates/gate_a_participant_pack_v1.json",
        "protocol_id": "gate-a-participant-pack-v1",
    },
    "review_inputs": {
        "path": "templates/gate_a_review_inputs_v1.json",
        "protocol_id": "gate-a-review-inputs-v1",
    },
}

CONTROL_ROWS = [
    ("consent_and_withdrawal", "participant_pack", "consent_procedure",
     "internal_procedure"),
    ("data_role_and_odpc_assessment", "review_inputs", "data_role_brief",
     "professional_review"),
    ("privacy_notice", "participant_pack", "privacy_notice",
     "internal_procedure"),
    ("deletion_and_correction_procedure", "technical_evidence", "controls",
     "test_receipt"),
    ("direct_marketing_assessment", "review_inputs",
     "recruitment_method_brief", "professional_review"),
    ("incident_and_complaint_route", "participant_pack",
     "incident_and_complaint_procedure", "internal_procedure"),
    ("no_commerce_execution_boundary", "technical_evidence", "controls",
     "test_receipt"),
]
EXPECTED_CONTROLS = [
    {
        "control_name": control,
        "source_contract": source,
        "source_section": section,
        "evidence_kind": evidence_kind,
    }
    for control, source, section, evidence_kind in CONTROL_ROWS
]
FALSE_FIELDS = (
    "kernel_readiness_assessment_recorded",
    "professional_review_completed",
    "legal_clearance",
    "recruitment_authorized",
    "pilot_execution_authorized",
    "external_actions_authorized",
    "payment_authorized",
    "scale_authorized",
    "gate_a_passed",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _source_data(
        technical: Mapping[str, Any] | None,
        participant: Mapping[str, Any] | None,
        review_inputs: Mapping[str, Any] | None,
) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]]:
    return (
        technical if technical is not None else _load(TECHNICAL_DEFAULT),
        participant if participant is not None else _load(PARTICIPANT_DEFAULT),
        review_inputs if review_inputs is not None else _load(REVIEW_DEFAULT),
    )


def derive_status(
        contract: Mapping[str, Any], *,
        technical: Mapping[str, Any] | None = None,
        participant: Mapping[str, Any] | None = None,
        review_inputs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate contract and upstream sources, then derive the current matrix."""
    errors: list[str] = []
    if contract.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if contract.get("scope") != "read_only_gate_a_status":
        errors.append("status scope must remain read-only")
    if contract.get("source_contracts") != SOURCE_CONTRACTS:
        errors.append("source-contract mapping changed")
    if contract.get("controls") != EXPECTED_CONTROLS:
        errors.append("controls must contain the exact ordered Gate-A mapping")
    actions = contract.get("next_actions")
    if not isinstance(actions, list) or len(actions) != 10 or any(
            not isinstance(item, str) or not item.strip() for item in actions):
        errors.append("next_actions must contain ten ordered nonempty actions")
    for field in FALSE_FIELDS:
        if contract.get(field) is not False:
            errors.append(f"status contract cannot assert {field}")
    if contract.get("owner_consent_count") != 0 or isinstance(
            contract.get("owner_consent_count"), bool):
        errors.append("status contract cannot assert owner consent")
    if str(contract.get("new_spending")) != "0":
        errors.append("status contract must preserve zero new spending")

    technical_data, participant_data, review_data = _source_data(
        technical, participant, review_inputs)
    source_results = {
        "technical_evidence": validate_receipt(technical_data),
        "participant_pack": validate_pack(participant_data),
        "review_inputs": validate_bundle(review_data),
    }
    for name, result in source_results.items():
        if result.get("valid") is not True:
            errors.append(f"upstream source invalid: {name}")

    participant_blockers = list(source_results["participant_pack"].get(
        "blockers", []))
    data_role_blockers = list(source_results["review_inputs"].get(
        "data_role_blockers", []))
    recruitment_blockers = list(source_results["review_inputs"].get(
        "recruitment_blockers", []))

    matrix = []
    for expected in EXPECTED_CONTROLS:
        row = dict(expected)
        name = row["control_name"]
        blockers: list[str]
        if row["source_contract"] == "participant_pack":
            blockers = participant_blockers
            status = ("blocked_operator_facts" if blockers else
                      "awaiting_independent_human_review")
        elif name == "data_role_and_odpc_assessment":
            blockers = data_role_blockers
            status = ("blocked_operator_facts_and_professional_review"
                      if blockers else "awaiting_professional_review")
        elif name == "direct_marketing_assessment":
            blockers = recruitment_blockers
            status = ("blocked_operator_facts_and_professional_review"
                      if blockers else "awaiting_professional_review")
        else:
            blockers = []
            status = "awaiting_independent_human_review"
        row.update({
            "source_valid": source_results[row["source_contract"]].get(
                "valid") is True,
            "status": status,
            "blocker_fields": list(blockers),
            "commercial_readiness_record_created": False,
        })
        matrix.append(row)

    blocked = sum(row["status"].startswith("blocked_") for row in matrix)
    awaiting = sum("awaiting_" in row["status"] for row in matrix)
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "source_integrity": {
            name: result.get("valid") is True
            for name, result in source_results.items()
        },
        "control_matrix": matrix,
        "control_count": len(matrix),
        "satisfied_control_count": 0,
        "blocked_control_count": blocked,
        "awaiting_review_control_count": awaiting,
        "readiness_records_created": 0,
        "overall_status": ("blocked_before_kernel_review" if not errors else
                           "source_or_contract_integrity_failure"),
        "gate_a_passed": False,
        "kernel_readiness_assessment_recorded": False,
        "owner_consent_count": 0,
        "professional_review_completed": False,
        "legal_clearance": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "scale_authorized": False,
        "new_spending": "0",
        "next_actions": list(actions) if isinstance(actions, list) else [],
    }


def validate_status(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Master-audit verifier name; blocked readiness is still valid status."""
    return derive_status(contract)


def render_status(result: Mapping[str, Any]) -> str:
    lines = [
        "# Gate-A status",
        "",
        f"Overall: **{result.get('overall_status')}**",
        "",
        "This is read-only status. It grants no consent, legal clearance, "
        "recruitment, pilot, payment or external-action authority.",
        "",
        "| Control | Source | Status | Blocker fields |",
        "| --- | --- | --- | --- |",
    ]
    for row in result.get("control_matrix", []):
        blockers = ", ".join(row.get("blocker_fields", [])) or "none"
        lines.append(
            f"| {row.get('control_name')} | {row.get('source_contract')} | "
            f"{row.get('status')} | {blockers} |")
    lines.extend(["", "## Next actions", ""])
    lines.extend(f"{number}. {action}" for number, action in enumerate(
        result.get("next_actions", []), start=1))
    lines.extend([
        "",
        "Gate A passed: **false**",
        "",
        "Owner consent records: **0**",
        "",
        "New spending: **0**",
    ])
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "render", "show"),
                        nargs="?", default="status")
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    contract = _load(args.contract)
    if args.command == "show":
        print(json.dumps(contract, indent=2, sort_keys=True))
        return 0
    result = derive_status(contract)
    if args.command == "render":
        print(render_status(result), end="")
        return 0 if result["valid"] else 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] and result["gate_a_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
