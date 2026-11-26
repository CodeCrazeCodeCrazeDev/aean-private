"""Assemble and verify the two private Gate-A reviewer packets.

WP-S2.2 consumes the exclusive output of ``gate_a_operator_intake.py
assemble`` and produces two hash-manifested packet directories:

* ``independent-reviewer`` — participant consent/withdrawal, privacy
  notice and incident route, plus the frozen technical receipt and the
  existing technical-review response contract.
* ``data-protection-professional`` — data-role/ODPC and
  direct-marketing review briefs with the dated official-source set.

Packets are review candidates only. They never verify reviewer identity,
record owner consent, create commercial-readiness records, pass Gate A,
or authorize recruitment, pilot execution, external actions, payment or
legal clearance. Output is private operator-fact material and the CLI
requires ``--out-dir`` under ``data/private``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Mapping

from scripts.gate_a_participant_pack import render_notice, validate_pack
from scripts.gate_a_review_inputs import validate_bundle


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "gate-a-review-packets-v1"
PACKET_PROTOCOL = "gate-a-review-packet-v1"
INTAKE_PROTOCOL = "gate-a-operator-intake-output-v1"
PARTICIPANT_FILE = "gate_a_participant_pack_candidate.json"
REVIEW_FILE = "gate_a_review_inputs_candidate.json"
INTAKE_MANIFEST = "manifest.json"
INTAKE_MANIFEST_OUT = "intake_manifest.json"
INSTRUCTION_FILE = "REVIEW_INSTRUCTIONS.md"
NOTICE_FILE = "participant_notice.md"
TOP_MANIFEST = "review_packets_manifest.json"
INPUT_FILES = {PARTICIPANT_FILE, REVIEW_FILE, INTAKE_MANIFEST}
PACKET_NAMES = ("independent-reviewer", "data-protection-professional")

INDEPENDENT_STATIC = (
    "audit/gate_a_technical_evidence_v1.json",
    "audit/gate_a_technical_review_request_v1.json",
    "templates/gate_a_technical_review_response_v1.json",
    "docs/53_RESEARCH_PILOT_GATE_A_RUNBOOK.md",
    "docs/56_GATE_A_TECHNICAL_EVIDENCE_V1.md",
    "docs/57_GATE_A_PARTICIPANT_PACK_V1.md",
    "docs/63_GATE_A_TECHNICAL_REVIEW_V1.md",
)
PROFESSIONAL_STATIC = (
    "docs/29_KENYA_INTERNATIONAL_COMPLIANCE_V1.md",
    "docs/53_RESEARCH_PILOT_GATE_A_RUNBOOK.md",
    "docs/58_GATE_A_REVIEW_INPUTS_V1.md",
)
STATIC_FILES = {
    "independent-reviewer": INDEPENDENT_STATIC,
    "data-protection-professional": PROFESSIONAL_STATIC,
}
CANDIDATE_FILE = {
    "independent-reviewer": PARTICIPANT_FILE,
    "data-protection-professional": REVIEW_FILE,
}

FALSE_FLAGS = (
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
PACKET_FALSE_FLAGS = (
    "review_completed",
    "reviewer_independence_verified",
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


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha_path(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _canonical(data: Mapping[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(payload)


def _is_private_output(path: Path) -> bool:
    parts = [part.lower() for part in path.resolve().parts]
    return any(parts[i] == "data" and parts[i + 1] == "private"
               for i in range(len(parts) - 1))


def _instruction_text(audience: str, participant: Mapping[str, Any] | None,
                      review: Mapping[str, Any] | None) -> str:
    if audience == "independent-reviewer":
        pilot = (participant or {}).get("pilot", {})
        lines = [
            "# Gate-A independent reviewer packet",
            "",
            "You are being asked to review a bounded research-pilot evidence "
            "packet. This packet is a review candidate, not an approval.",
            "",
            f"Pilot: `{pilot.get('pilot_id', 'unknown')}`",
            f"Service: {pilot.get('service_description', 'not stated')}",
            "",
            "## Review scope",
            "",
            "- Consent and withdrawal procedure.",
            "- Participant privacy notice and residual-data limits.",
            "- Incident, complaint, correction and deletion routes.",
            "- The frozen synthetic technical receipt for deletion/correction "
            "and the no-commerce execution boundary.",
            "",
            "## What this review does",
            "",
            "- Examine the listed candidate files and pinned hashes.",
            "- Record findings, residual limits and a verdict per control.",
            "- Identify counterexamples or missing evidence.",
            "",
            "## What this review does not do",
            "",
            "- It does not verify your identity or independence; that remains "
            "an operator/external fact.",
            "- It does not record owner consent or create commercial-readiness "
            "records.",
            "- It does not pass Gate A.",
            "- It does not certify legal compliance.",
            "- It does not authorize recruitment, pilot execution, external "
            "actions, payment or legal clearance.",
            "",
            "Return findings to the operator. Only the operator may record a "
            "review through the commercial-readiness path after separate "
            "verification.",
            "",
        ]
        return "\n".join(lines)

    data_role = (review or {}).get("data_role_brief", {})
    recruitment = (review or {}).get("recruitment_method_brief", {})
    lines = [
        "# Gate-A data-protection professional packet",
        "",
        "You are being asked to review data-role/ODPC and direct-marketing "
        "questions for one bounded zero-spending research pilot. This packet "
        "is a review candidate, not a legal determination.",
        "",
        "## Review scope",
        "",
        "- Controller, processor or joint-role analysis for the actual pilot "
        "facts.",
        "- ODPC registration and exemption analysis, including the supplied "
        "size inputs without treating them as an automatic exemption.",
        "- DPIA applicability and research-guidance applicability.",
        "- Processor agreements and cross-border safeguards, if any.",
        "- Privacy-notice, retention, security and pre-collection changes.",
        "- Whether the exact selected recruitment channel is direct marketing "
        "and any consent/opt-out/channel rules that apply.",
        "",
        "## Data-role questions",
        "",
    ]
    lines.extend(f"- `{q}`" for q in data_role.get("review_questions", []))
    lines.extend(["", "## Recruitment questions", ""])
    lines.extend(f"- `{q}`" for q in recruitment.get("review_questions", []))
    lines.extend([
        "",
        "## What this review does not do",
        "",
        "- It does not make the role, registration, DPIA or marketing "
        "determinations inside the JSON; those fields must remain "
        "`unresolved` until your signed review is separately recorded.",
        "- It does not authorize recruitment, invitations, pilot execution, "
        "external actions, payment or legal clearance.",
        "- It does not create commercial-readiness records or pass Gate A.",
        "",
        "Return a professional review to the operator. The operator records "
        "it through the commercial-readiness path only after verification.",
        "",
    ])
    return "\n".join(lines)


def _load_inputs(input_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not input_dir.is_dir():
        return {"errors": [f"input directory missing: {input_dir}"],
                "assembled": False}
    actual = {path.name for path in input_dir.iterdir() if path.is_file()}
    if actual != INPUT_FILES:
        errors.append("input directory must contain exactly the assembled "
                      "intake output files")
    manifest_path = input_dir / INTAKE_MANIFEST
    manifest: Mapping[str, Any] = {}
    try:
        manifest = _load(manifest_path)
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append("intake manifest is unreadable")
    if manifest.get("protocol_id") != INTAKE_PROTOCOL:
        errors.append("intake manifest protocol changed")
    files = manifest.get("files")
    if not isinstance(files, Mapping):
        errors.append("intake manifest file hashes are missing")
        files = {}
    elif set(files) != {PARTICIPANT_FILE, REVIEW_FILE}:
        errors.append("intake manifest file set changed")
    for name in (PARTICIPANT_FILE, REVIEW_FILE):
        expected = files.get(name)
        path = input_dir / name
        if not path.is_file():
            errors.append(f"missing input candidate: {name}")
        elif expected != _sha_path(path):
            errors.append(f"intake manifest hash mismatch: {name}")
    for field in FALSE_FLAGS:
        if field in manifest and manifest.get(field) is not False:
            errors.append(f"intake manifest cannot assert {field}")
    if manifest.get("contains_operator_supplied_facts") is not True:
        errors.append("intake manifest must mark operator-supplied facts")
    if str(manifest.get("new_spending")) != "0":
        errors.append("intake manifest must preserve zero new spending")

    participant: Mapping[str, Any] = {}
    review: Mapping[str, Any] = {}
    participant_path = input_dir / PARTICIPANT_FILE
    review_path = input_dir / REVIEW_FILE
    if participant_path.is_file():
        try:
            participant = _load(participant_path)
        except (OSError, ValueError, json.JSONDecodeError):
            errors.append("participant pack candidate is unreadable")
    if review_path.is_file():
        try:
            review = _load(review_path)
        except (OSError, ValueError, json.JSONDecodeError):
            errors.append("review inputs candidate is unreadable")

    pack_result = validate_pack(participant) if participant else {}
    review_result = validate_bundle(review) if review else {}
    if participant and not (
            pack_result.get("valid") and
            pack_result.get("documentation_ready_for_independent_review")):
        errors.append("participant pack candidate is not ready for "
                      "independent review")
    if review and not (
            review_result.get("valid") and
            review_result.get("ready_for_external_review")):
        errors.append("review inputs candidate is not ready for external "
                      "review")
    if errors:
        return {"errors": errors, "assembled": False}
    return {
        "assembled": True,
        "errors": [],
        "input_dir": input_dir,
        "participant": participant,
        "review": review,
        "intake_manifest_sha256": _sha_path(manifest_path),
    }


def _packet_manifest(audience: str, packet_dir: Path,
                     intake_manifest_sha256: str) -> dict[str, Any]:
    hashes = {
        path.relative_to(packet_dir).as_posix(): _sha_path(path)
        for path in sorted(packet_dir.rglob("*"))
        if path.is_file() and path.name != "packet_manifest.json"
    }
    return {
        "protocol_id": PACKET_PROTOCOL,
        "audience": audience,
        "packet": audience,
        "intake_manifest_sha256": intake_manifest_sha256,
        "files": hashes,
        "contains_private_operator_facts": True,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
        "reviewer_independence_verified": False,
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
    }


def _write_packet(stage_dir: Path, audience: str,
                  loaded: Mapping[str, Any]) -> Path:
    input_dir = loaded["input_dir"]
    packet_dir = stage_dir / audience
    packet_dir.mkdir(parents=True)
    candidate_name = CANDIDATE_FILE[audience]
    shutil.copyfile(input_dir / candidate_name, packet_dir / candidate_name)
    _write_exclusive(packet_dir / INTAKE_MANIFEST_OUT,
                     (input_dir / INTAKE_MANIFEST).read_bytes())
    participant = loaded.get("participant")
    review = loaded.get("review")
    _write_exclusive(
        packet_dir / INSTRUCTION_FILE,
        _instruction_text(audience, participant, review).encode("utf-8"))
    if audience == "independent-reviewer":
        notice = render_notice(participant)
        if not notice.get("rendered"):
            raise ValueError("participant notice could not be rendered")
        _write_exclusive(packet_dir / NOTICE_FILE,
                         (notice["markdown"] + "\n").encode("utf-8"))
    for name in STATIC_FILES[audience]:
        source = ROOT / name
        if not source.is_file():
            raise FileNotFoundError(f"missing packet source: {name}")
        target = packet_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    manifest = _packet_manifest(audience, packet_dir,
                                loaded["intake_manifest_sha256"])
    _write_exclusive(packet_dir / "packet_manifest.json",
                     _canonical(manifest))
    return packet_dir


def assemble_packets(input_dir: Path, out_dir: Path, *,
                     require_private: bool = True) -> dict[str, Any]:
    """Create the two private reviewer packets. Exclusive and hash-bound."""
    input_dir = Path(input_dir)
    out_dir = Path(out_dir)
    base = {
        "protocol_id": PROTOCOL,
        "assembled": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }
    if require_private and not _is_private_output(out_dir):
        return {**base, "valid": False,
                "errors": ["out-dir must be under data/private because the "
                           "packets contain operator-supplied facts"]}
    loaded = _load_inputs(input_dir)
    if not loaded.get("assembled"):
        return {**base, "valid": False, "errors": loaded.get("errors", [])}
    if out_dir.exists():
        return {**base, "valid": False,
                "errors": ["refusing to overwrite existing output path"]}
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(
                prefix=".gate-a-packets-", dir=out_dir.parent) as temporary:
            stage = Path(temporary) / "packets"
            stage.mkdir()
            packet_dirs = {
                audience: _write_packet(stage, audience, loaded)
                for audience in PACKET_NAMES
            }
            top = {
                "protocol_id": PROTOCOL,
                "packets": {
                    audience: _sha_path(packet_dirs[audience] /
                                        "packet_manifest.json")
                    for audience in PACKET_NAMES
                },
                "contains_private_operator_facts": True,
                "contains_customer_or_owner_data": False,
                "review_completed": False,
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
            }
            _write_exclusive(stage / TOP_MANIFEST, _canonical(top))
            stage.replace(out_dir)
    except (OSError, ValueError, FileNotFoundError) as exc:
        return {**base, "valid": False, "errors": [str(exc)]}
    return {
        **base,
        "valid": True,
        "assembled": True,
        "output_directory": str(out_dir),
        "packet_directories": {name: str(out_dir / name)
                               for name in PACKET_NAMES},
        "packet_count": len(PACKET_NAMES),
        "contains_private_operator_facts": True,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
        "professional_review_completed": False,
        "owner_consent_recorded": False,
        "commercial_readiness_records_created": False,
    }


def _manifest(packet_dir: Path) -> tuple[Mapping[str, Any], list[str]]:
    path = packet_dir / "packet_manifest.json"
    if not path.is_file():
        return {}, ["packet manifest is missing"]
    try:
        data = _load(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return {}, ["packet manifest is not valid JSON"]
    return data, []


def _candidate_for_verify(audience: str, packet_dir: Path):
    path = packet_dir / CANDIDATE_FILE[audience]
    try:
        data = _load(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None, [f"packet candidate unreadable: {CANDIDATE_FILE[audience]}"]
    if audience == "independent-reviewer":
        result = validate_pack(data)
        ready = result.get("valid") and result.get(
            "documentation_ready_for_independent_review")
    else:
        result = validate_bundle(data)
        ready = result.get("valid") and result.get(
            "ready_for_external_review")
    if not ready:
        return data, ["packet candidate is not review-ready"]
    return data, []


def verify_packet(packet_dir: Path) -> dict[str, Any]:
    """Verify one packet's internal hash chain and regenerated content."""
    packet_dir = Path(packet_dir)
    errors: list[str] = []
    audience = packet_dir.name
    if audience not in PACKET_NAMES:
        audience = ""
    manifest, manifest_errors = _manifest(packet_dir)
    errors.extend(manifest_errors)
    if manifest.get("protocol_id") != PACKET_PROTOCOL:
        errors.append("packet protocol changed")
    if manifest.get("audience") != audience or manifest.get("packet") != audience:
        errors.append("packet audience does not match directory")
    if manifest.get("contains_private_operator_facts") is not True:
        errors.append("packet must mark private operator facts")
    if manifest.get("contains_customer_or_owner_data") is not False:
        errors.append("packet customer-data boundary changed")
    for field in PACKET_FALSE_FLAGS:
        if manifest.get(field) is not False:
            errors.append(f"packet manifest cannot assert {field}")
    if str(manifest.get("new_spending")) != "0":
        errors.append("packet must preserve zero new spending")

    hashes = manifest.get("files")
    if not isinstance(hashes, Mapping):
        errors.append("packet file hashes are missing")
        hashes = {}
    actual = {
        path.relative_to(packet_dir).as_posix()
        for path in packet_dir.rglob("*")
        if path.is_file() and path.name != "packet_manifest.json"
    }
    if set(hashes) != actual:
        errors.append("packet manifest does not match exact file set")
    for name in sorted(set(hashes) & actual):
        path = packet_dir / name
        if _sha_path(path) != hashes.get(name):
            errors.append(f"packet hash mismatch: {name}")

    participant = review = None
    if audience:
        candidate, candidate_errors = _candidate_for_verify(audience,
                                                            packet_dir)
        errors.extend(candidate_errors)
        if audience == "independent-reviewer":
            participant = candidate
        else:
            review = candidate
        expected_instruction = _instruction_text(audience, participant,
                                                  review)
        instruction_path = packet_dir / INSTRUCTION_FILE
        if instruction_path.is_file():
            if instruction_path.read_text(encoding="utf-8") != expected_instruction:
                errors.append("review instruction content drifted")
        else:
            errors.append("review instruction file is missing")
        if audience == "independent-reviewer":
            notice_path = packet_dir / NOTICE_FILE
            if notice_path.is_file() and participant is not None:
                notice = render_notice(participant)
                if not notice.get("rendered") or \
                        notice_path.read_text(encoding="utf-8") != \
                        notice["markdown"] + "\n":
                    errors.append("participant notice content drifted")
            elif not notice_path.is_file():
                errors.append("participant notice file is missing")
        for name in STATIC_FILES[audience]:
            source = ROOT / name
            target = packet_dir / name
            if source.is_file() and target.is_file() and \
                    target.read_bytes() != source.read_bytes():
                errors.append(f"static packet source drift: {name}")

    return {
        "protocol_id": PACKET_PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "audience": audience or None,
        "file_count": len(actual),
        "contains_private_operator_facts": True,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
        "reviewer_independence_verified": False,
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
    }


def verify_packets(out_dir: Path) -> dict[str, Any]:
    """Verify the paired packet output from its top hash manifest."""
    out_dir = Path(out_dir)
    errors: list[str] = []
    manifest_path = out_dir / TOP_MANIFEST
    manifest: Mapping[str, Any] = {}
    try:
        manifest = _load(manifest_path)
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append("packet-set manifest is unreadable")
    if manifest.get("protocol_id") != PROTOCOL:
        errors.append("packet-set protocol changed")
    packets = manifest.get("packets")
    if not isinstance(packets, Mapping) or \
            set(packets) != set(PACKET_NAMES):
        errors.append("packet-set manifest must name the exact two packets")
        packets = {}
    results = {}
    for name in PACKET_NAMES:
        packet_dir = out_dir / name
        packet_manifest = packet_dir / "packet_manifest.json"
        expected = packets.get(name)
        if expected is None:
            errors.append(f"packet-set manifest missing hash: {name}")
        elif not packet_manifest.is_file() or \
                _sha_path(packet_manifest) != expected:
            errors.append(f"packet-set manifest hash mismatch: {name}")
        results[name] = verify_packet(packet_dir)
        errors.extend(f"{name}: {error}"
                      for error in results[name].get("errors", []))
    for field in FALSE_FLAGS:
        if manifest.get(field) is not False:
            errors.append(f"packet-set manifest cannot assert {field}")
    if manifest.get("contains_private_operator_facts") is not True:
        errors.append("packet-set must mark private operator facts")
    if manifest.get("contains_customer_or_owner_data") is not False:
        errors.append("packet-set customer-data boundary changed")
    if str(manifest.get("new_spending")) != "0":
        errors.append("packet-set must preserve zero new spending")
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "packets": results,
        "contains_private_operator_facts": True,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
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
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    assemble = sub.add_parser("assemble")
    assemble.add_argument("--input", type=Path, required=True,
                          help="assembled gate_a_operator_intake output dir")
    assemble.add_argument("--out-dir", type=Path, required=True,
                          help="new private output dir under data/private")
    verify = sub.add_parser("verify")
    group = verify.add_mutually_exclusive_group(required=True)
    group.add_argument("--out-dir", type=Path,
                       help="verify both packets under this output dir")
    group.add_argument("--packet", type=Path,
                       help="verify one packet directory")
    args = parser.parse_args(argv)
    if args.command == "assemble":
        result = assemble_packets(args.input, args.out_dir,
                                  require_private=True)
    elif args.packet is not None:
        result = verify_packet(args.packet)
    else:
        result = verify_packets(args.out_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("valid") or result.get("assembled") else 1


if __name__ == "__main__":
    sys.exit(main())
