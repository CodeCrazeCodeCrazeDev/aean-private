"""Collect Gate-A operator facts without granting review or authority.

The intake file can only fill fields that the current participant and review
templates report as missing.  Protected conclusions and permissions are never
accepted as answers.  Output files are explicit review candidates and are
created only when all required facts validate.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, MutableMapping

from scripts.gate_a_participant_pack import validate_pack
from scripts.gate_a_review_inputs import validate_bundle


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "templates/gate_a_operator_intake_v1.json"
PARTICIPANT_DEFAULT = ROOT / "templates/gate_a_participant_pack_v1.json"
REVIEW_DEFAULT = ROOT / "templates/gate_a_review_inputs_v1.json"
PROTOCOL = "gate-a-operator-intake-v1"
SOURCE_CONTRACTS = {
    "participant_pack": "templates/gate_a_participant_pack_v1.json",
    "review_inputs": "templates/gate_a_review_inputs_v1.json",
}
FALSE_FIELDS = (
    "professional_review_completed",
    "owner_consent_recorded",
    "commercial_readiness_records_created",
    "gate_a_passed",
    "recruitment_authorized",
    "pilot_execution_authorized",
    "external_actions_authorized",
    "payment_authorized",
    "legal_clearance",
)
DERIVED_REVIEW_FIELD = "common_pilot_facts.participant_pack_candidate_ready"
BOOLEAN_ANSWERS = {
    "details_confirmed_by_operator",
    "actual_processing_environment_confirmed",
    "processors_confirmed_none",
    "identity_disclosed",
    "manual_one_to_one",
    "no_charge_opt_out",
    "personal_data_used",
    "prior_invitation_consent",
    "prior_relationship",
}
NUMBER_ANSWERS = {
    "maximum_consent_days",
    "acknowledgement_hours",
    "incident_retention_days",
    "retention_days_after_final_followup",
    "annual_turnover_kes",
    "employee_count",
    "planned_recipient_count",
}
LIST_ANSWERS = {
    "data_subject_categories",
    "personal_data_categories",
    "processing_operations",
    "processors_or_external_services",
    "security_controls",
    "storage_locations",
}
GROUP_LABELS = {
    "participant_pack.consent_procedure": "Consent and withdrawal",
    "participant_pack.incident_and_complaint_procedure":
        "Incident and complaints",
    "participant_pack.operator": "Operator contacts and timing",
    "participant_pack.privacy_notice": "Privacy notice",
    "review_inputs.data_role_brief": "Data role and processing",
    "review_inputs.recruitment_method_brief": "Recruitment method",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical(data: Mapping[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def expected_answer_keys(
        participant: Mapping[str, Any] | None = None,
        review_inputs: Mapping[str, Any] | None = None,
) -> list[str]:
    participant_data = (participant if participant is not None
                        else _load(PARTICIPANT_DEFAULT))
    review_data = (review_inputs if review_inputs is not None
                   else _load(REVIEW_DEFAULT))
    pack = validate_pack(participant_data)
    review = validate_bundle(review_data)
    keys = [f"participant_pack.{item}" for item in pack.get("blockers", [])]
    keys.extend(
        f"review_inputs.{item}"
        for item in review.get("data_role_blockers", [])
        if item != DERIVED_REVIEW_FIELD)
    keys.extend(
        f"review_inputs.{item}"
        for item in review.get("recruitment_blockers", [])
        if item != DERIVED_REVIEW_FIELD)
    return keys


def answer_fields() -> list[dict[str, str]]:
    """Return display metadata only; never return answer values."""
    fields = []
    for key in expected_answer_keys():
        name = key.rsplit(".", 1)[-1]
        if name in BOOLEAN_ANSWERS:
            kind, guidance = "boolean", "Choose yes or no."
        elif name in NUMBER_ANSWERS:
            kind, guidance = "number", "Enter a number; zero is allowed where true."
        elif name in LIST_ANSWERS:
            kind = "list"
            guidance = ("Enter one item per line. Leave blank only when "
                        "'processors confirmed none' is Yes."
                        if name == "processors_or_external_services" else
                        "Enter one item per line.")
        else:
            kind, guidance = "text", "Enter the actual operator fact."
        group_key = ".".join(key.split(".")[:2])
        fields.append({
            "key": key,
            "label": name.replace("_", " ").capitalize(),
            "group": GROUP_LABELS[group_key],
            "kind": kind,
            "guidance": guidance,
        })
    return fields


def blank_screen_contract() -> dict[str, Any]:
    """Return a value-free export skeleton for the local operator screen."""
    return {
        "protocol_id": PROTOCOL,
        "scope": "operator_supplied_facts_only",
        "source_contracts": deepcopy(SOURCE_CONTRACTS),
        "answers": {key: None for key in expected_answer_keys()},
        **{field: False for field in FALSE_FIELDS},
        "new_spending": "0",
    }


def _validate_structure(
        data: Mapping[str, Any], participant: Mapping[str, Any],
        review_inputs: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("scope") != "operator_supplied_facts_only":
        errors.append("intake scope must remain operator-supplied facts only")
    if data.get("source_contracts") != SOURCE_CONTRACTS:
        errors.append("source-contract mapping changed")
    answers = data.get("answers")
    if not isinstance(answers, Mapping):
        errors.append("answers must be an object")
    else:
        expected = expected_answer_keys(participant, review_inputs)
        if list(answers) != expected:
            errors.append("answers must contain the exact ordered missing-fact fields")
        for key, value in answers.items():
            if isinstance(value, Mapping):
                errors.append(f"answer must be a scalar or list: {key}")
    for field in FALSE_FIELDS:
        if data.get(field) is not False:
            errors.append(f"intake cannot assert {field}")
    if str(data.get("new_spending")) != "0":
        errors.append("intake must preserve zero new spending")
    if validate_pack(participant).get("valid") is not True:
        errors.append("upstream participant-pack contract is invalid")
    if validate_bundle(review_inputs).get("valid") is not True:
        errors.append("upstream review-inputs contract is invalid")
    return errors


def _set_path(document: MutableMapping[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    target: MutableMapping[str, Any] = document
    for part in parts[:-1]:
        child = target.get(part)
        if not isinstance(child, MutableMapping):
            raise ValueError(f"non-object path segment: {path}")
        target = child
    if parts[-1] not in target:
        raise ValueError(f"unknown destination field: {path}")
    target[parts[-1]] = value


def evaluate_intake(
        data: Mapping[str, Any], *,
        participant: Mapping[str, Any] | None = None,
        review_inputs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    participant_candidate = deepcopy(
        participant if participant is not None else _load(PARTICIPANT_DEFAULT))
    review_candidate = deepcopy(
        review_inputs if review_inputs is not None else _load(REVIEW_DEFAULT))
    errors = _validate_structure(data, participant_candidate, review_candidate)
    expected_keys = expected_answer_keys(participant_candidate, review_candidate)
    answers = data.get("answers") if isinstance(data.get("answers"), Mapping) else {}
    missing = [key for key in expected_keys
               if answers.get(key) is None]
    if not errors:
        try:
            for key, value in answers.items():
                if value is None:
                    continue
                source, path = key.split(".", 1)
                destination = (participant_candidate if source == "participant_pack"
                               else review_candidate)
                _set_path(destination, path, deepcopy(value))
        except (ValueError, TypeError) as exc:
            errors.append(str(exc))

    participant_candidate["status"] = "candidate_ready_for_independent_review"
    pack_result = validate_pack(participant_candidate)
    review_candidate["common_pilot_facts"][
        "participant_pack_candidate_ready"] = bool(
            pack_result.get("documentation_ready_for_independent_review"))
    review_result = validate_bundle(review_candidate)
    ready = (not errors and not missing and
             pack_result.get("documentation_ready_for_independent_review") is True and
             review_result.get("ready_for_external_review") is True)
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "expected_answer_count": len(expected_keys),
        "answered_count": sum(value is not None for value in answers.values()),
        "missing_answer_fields": missing,
        "participant_blocker_fields": pack_result.get("blockers", []),
        "data_role_blocker_fields": review_result.get("data_role_blockers", []),
        "recruitment_blocker_fields": review_result.get("recruitment_blockers", []),
        "ready_to_assemble_review_candidates": ready,
        "professional_review_completed": False,
        "owner_consent_recorded": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
        "_participant_candidate": participant_candidate,
        "_review_candidate": review_candidate,
    }


def validate_intake(data: Mapping[str, Any]) -> dict[str, Any]:
    result = evaluate_intake(data)
    return {key: value for key, value in result.items()
            if not key.startswith("_")}


def render_questionnaire(data: Mapping[str, Any]) -> str:
    result = validate_intake(data)
    lines = [
        "# Gate-A operator facts",
        "",
        "Supply actual operator facts only. Do not enter owner/customer data. "
        "Completing this form creates review candidates, not approval.",
        "",
    ]
    current_group = None
    for key in expected_answer_keys():
        group = ".".join(key.split(".")[:2])
        if group != current_group:
            lines.extend([f"## {group.replace('_', ' ').title()}", ""])
            current_group = group
        label = key.rsplit(".", 1)[-1].replace("_", " ").capitalize()
        marker = "answered" if data.get("answers", {}).get(key) is not None else "missing"
        lines.append(f"- [{marker}] {label} (`{key}`)")
    lines.extend([
        "",
        f"Answered: **{result['answered_count']}/{result['expected_answer_count']}**",
        "",
        "Professional review completed: **false**",
        "",
        "Gate A passed: **false**",
    ])
    return "\n".join(lines) + "\n"


def assemble(data: Mapping[str, Any], out_dir: Path) -> dict[str, Any]:
    result = evaluate_intake(data)
    if not result["valid"] or not result["ready_to_assemble_review_candidates"]:
        return {**{key: value for key, value in result.items()
                   if not key.startswith("_")}, "assembled": False}
    participant_payload = _canonical(result["_participant_candidate"])
    review_payload = _canonical(result["_review_candidate"])
    targets = {
        "participant_pack": out_dir / "gate_a_participant_pack_candidate.json",
        "review_inputs": out_dir / "gate_a_review_inputs_candidate.json",
        "manifest": out_dir / "manifest.json",
    }
    if out_dir.exists() or any(path.exists() for path in targets.values()):
        return {
            "protocol_id": PROTOCOL,
            "valid": False,
            "assembled": False,
            "errors": ["refusing to overwrite an existing output file"],
            "gate_a_passed": False,
            "external_actions_authorized": False,
            "new_spending": "0",
        }
    manifest = {
        "protocol_id": "gate-a-operator-intake-output-v1",
        "files": {
            targets["participant_pack"].name: _sha(participant_payload),
            targets["review_inputs"].name: _sha(review_payload),
        },
        "contains_operator_supplied_facts": True,
        "professional_review_completed": False,
        "owner_consent_recorded": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }
    manifest_payload = _canonical(manifest)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        out_dir.mkdir(exist_ok=False)
    except FileExistsError:
        return {
            "protocol_id": PROTOCOL,
            "valid": False,
            "assembled": False,
            "errors": ["refusing to overwrite an existing output directory"],
            "gate_a_passed": False,
            "external_actions_authorized": False,
            "new_spending": "0",
        }
    for name, payload in (("participant_pack", participant_payload),
                          ("review_inputs", review_payload),
                          ("manifest", manifest_payload)):
        with targets[name].open("xb") as handle:
            handle.write(payload)
    return {
        "protocol_id": PROTOCOL,
        "valid": True,
        "assembled": True,
        "output_files": {name: str(path) for name, path in targets.items()},
        "file_hashes": manifest["files"],
        "professional_review_completed": False,
        "owner_consent_recorded": False,
        "gate_a_passed": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "questionnaire", "assemble"))
    parser.add_argument("--input", type=Path, default=DEFAULT)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args(argv)
    data = _load(args.input)
    if args.command == "questionnaire":
        print(render_questionnaire(data), end="")
        return 0
    if args.command == "assemble":
        if args.out_dir is None:
            parser.error("assemble requires --out-dir")
        result = assemble(data, args.out_dir)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("assembled") else 1
    result = validate_intake(data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ready_to_assemble_review_candidates"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
