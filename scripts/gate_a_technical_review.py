"""Prepare and validate an independent Gate-A technical review response.

This contract binds a human reviewer to the frozen synthetic engineering
receipt.  It never verifies the reviewer's identity or independence and never
creates a commercial-readiness record or execution authority.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping

from scripts.gate_a_technical_evidence import validate_receipt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REQUEST = ROOT / "audit/gate_a_technical_review_request_v1.json"
DEFAULT_RESPONSE = ROOT / "templates/gate_a_technical_review_response_v1.json"
EVIDENCE = ROOT / "audit/gate_a_technical_evidence_v1.json"
PROTOCOL = "gate-a-technical-review-v1"
CONTROLS = (
    "deletion_and_correction_procedure",
    "no_commerce_execution_boundary",
)
VERDICTS = {"accepted", "rejected", "needs_changes"}
FALSE_FLAGS = (
    "commercial_readiness_records_created",
    "gate_a_passed",
    "recruitment_authorized",
    "pilot_execution_authorized",
    "external_actions_authorized",
    "payment_authorized",
    "legal_clearance",
)
PACKET_STATIC_FILES = (
    "audit/gate_a_technical_review_request_v1.json",
    "audit/gate_a_technical_evidence_v1.json",
    "templates/gate_a_technical_review_response_v1.json",
    "docs/56_GATE_A_TECHNICAL_EVIDENCE_V1.md",
    "docs/63_GATE_A_TECHNICAL_REVIEW_V1.md",
    "scripts/gate_a_technical_review.py",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def packet_files() -> list[str]:
    """Return the exact public/repository evidence set; never scan directories."""
    receipt = _load(EVIDENCE)
    pinned = receipt.get("source_hashes")
    if not isinstance(pinned, Mapping):
        return list(PACKET_STATIC_FILES)
    ordered = [*PACKET_STATIC_FILES, *pinned.keys()]
    return list(dict.fromkeys(ordered))


def assemble_packet(out_dir: Path) -> dict[str, Any]:
    """Create a portable, exclusive review packet with a hash manifest."""
    request_result = validate_request(_load(DEFAULT_REQUEST))
    if not request_result["valid"]:
        return {
            "protocol_id": "gate-a-technical-review-packet-v1",
            "valid": False, "assembled": False,
            "errors": ["review request or upstream receipt is invalid"],
            "gate_a_passed": False, "external_actions_authorized": False,
            "new_spending": "0",
        }
    files = packet_files()
    missing = [name for name in files if not (ROOT / name).is_file()]
    if missing:
        return {
            "protocol_id": "gate-a-technical-review-packet-v1",
            "valid": False, "assembled": False,
            "errors": [f"missing packet source: {name}" for name in missing],
            "gate_a_passed": False, "external_actions_authorized": False,
            "new_spending": "0",
        }
    if out_dir.exists():
        return {
            "protocol_id": "gate-a-technical-review-packet-v1",
            "valid": False, "assembled": False,
            "errors": ["refusing to overwrite existing packet path"],
            "gate_a_passed": False, "external_actions_authorized": False,
            "new_spending": "0",
        }
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any]
    with tempfile.TemporaryDirectory(
            prefix=".gate-a-review-building-", dir=out_dir.parent) as temporary:
        stage = Path(temporary) / "packet"
        stage.mkdir()
        hashes: dict[str, str] = {}
        for name in files:
            source = ROOT / name
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            # canonical LF bytes: the packet is a portable artifact, so its
            # raw bytes must hash identically on any checkout - raw and
            # line-ending-normalized digests coincide inside the packet.
            target.write_bytes(source.read_bytes().replace(b'\r\n', b'\n'))
            hashes[name] = _sha(target)
        manifest = {
            "protocol_id": "gate-a-technical-review-packet-v1",
            "request_sha256": _sha(DEFAULT_REQUEST),
            "files": hashes,
            "contains_private_operator_facts": False,
            "contains_customer_or_owner_data": False,
            "review_completed": False,
            "reviewer_independence_verified": False,
            "commercial_readiness_records_created": False,
            "gate_a_passed": False,
            "recruitment_authorized": False,
            "pilot_execution_authorized": False,
            "external_actions_authorized": False,
            "payment_authorized": False,
            "legal_clearance": False,
            "new_spending": "0",
        }
        (stage / "packet_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        stage.replace(out_dir)
    return {
        "protocol_id": "gate-a-technical-review-packet-v1",
        "valid": True,
        "assembled": True,
        "output_directory": str(out_dir),
        "file_count": len(files),
        "request_sha256": manifest["request_sha256"],
        "contains_private_operator_facts": False,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
        "reviewer_independence_verified": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }


def verify_packet(packet_dir: Path) -> dict[str, Any]:
    """Verify a packet from its internal hash chain and exact allowlist."""
    errors: list[str] = []
    manifest_path = packet_dir / "packet_manifest.json"
    if not manifest_path.is_file():
        errors.append("packet manifest is missing")
        manifest: Mapping[str, Any] = {}
    else:
        try:
            manifest = _load(manifest_path)
        except (OSError, ValueError, json.JSONDecodeError):
            errors.append("packet manifest is not valid JSON")
            manifest = {}
    if manifest.get("protocol_id") != "gate-a-technical-review-packet-v1":
        errors.append("packet protocol changed")
    hashes = manifest.get("files")
    if not isinstance(hashes, Mapping):
        errors.append("packet file hashes are missing")
        hashes = {}

    receipt_path = packet_dir / "audit/gate_a_technical_evidence_v1.json"
    try:
        receipt = _load(receipt_path)
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append("packet technical receipt is unreadable")
        receipt = {}
    pinned = receipt.get("source_hashes")
    expected_files = list(PACKET_STATIC_FILES)
    if isinstance(pinned, Mapping):
        expected_files = list(dict.fromkeys([*expected_files, *pinned.keys()]))
    else:
        errors.append("packet technical receipt lacks source hashes")
    if set(hashes) != set(expected_files):
        errors.append("packet manifest does not contain the exact evidence allowlist")
    actual_files = {
        path.relative_to(packet_dir).as_posix()
        for path in packet_dir.rglob("*") if path.is_file()
    }
    if actual_files != {*expected_files, "packet_manifest.json"}:
        errors.append("packet contains missing or unexpected files")
    for name in expected_files:
        path = packet_dir / name
        if not path.is_file() or hashes.get(name) != _sha(path):
            errors.append(f"packet hash mismatch: {name}")

    request_path = packet_dir / "audit/gate_a_technical_review_request_v1.json"
    response_path = packet_dir / "templates/gate_a_technical_review_response_v1.json"
    try:
        request = _load(request_path)
        response = _load(response_path)
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append("packet request or response template is unreadable")
        request, response = {}, {}
    request_sha = _sha(request_path) if request_path.is_file() else None
    if manifest.get("request_sha256") != request_sha:
        errors.append("packet request hash does not match manifest")
    if response.get("request_sha256") != request_sha:
        errors.append("response template is not bound to packet request")
    source = request.get("source_evidence")
    if not isinstance(source, Mapping) or source.get("sha256") != (
            _sha(receipt_path) if receipt_path.is_file() else None):
        errors.append("packet request is not bound to packet receipt")
    if request.get("controls") != list(CONTROLS):
        errors.append("packet request controls changed")
    for field in FALSE_FLAGS:
        if manifest.get(field) is not False:
            errors.append(f"packet manifest cannot assert {field}")
    if manifest.get("contains_private_operator_facts") is not False:
        errors.append("packet privacy boundary changed")
    if manifest.get("contains_customer_or_owner_data") is not False:
        errors.append("packet customer-data boundary changed")
    if manifest.get("review_completed") is not False:
        errors.append("packet cannot assert completed review")
    if manifest.get("reviewer_independence_verified") is not False:
        errors.append("packet cannot verify reviewer independence")
    if str(manifest.get("new_spending")) != "0":
        errors.append("packet must preserve zero new spending")
    return {
        "protocol_id": "gate-a-technical-review-packet-v1",
        "valid": not errors,
        "errors": errors,
        "file_count": len(expected_files),
        "request_sha256": request_sha,
        "contains_private_operator_facts": False,
        "contains_customer_or_owner_data": False,
        "review_completed": False,
        "reviewer_independence_verified": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }


def validate_request(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("scope") != "independent_human_technical_review_request":
        errors.append("request scope changed")
    source = data.get("source_evidence")
    expected_source = "audit/gate_a_technical_evidence_v1.json"
    if not isinstance(source, Mapping) or source.get("path") != expected_source:
        errors.append("technical-evidence path changed")
    elif source.get("sha256") != _sha(EVIDENCE):
        errors.append("technical-evidence hash drifted")
    receipt = validate_receipt(_load(EVIDENCE))
    if receipt.get("valid") is not True:
        errors.append("upstream technical-evidence receipt is invalid")
    if data.get("controls") != list(CONTROLS):
        errors.append("request must contain the exact ordered controls")
    questions = data.get("required_checks")
    if not isinstance(questions, list) or not questions or not all(
            isinstance(item, str) and item.strip() for item in questions):
        errors.append("required_checks must be a non-empty string list")
    for field in FALSE_FLAGS:
        if data.get(field) is not False:
            errors.append(f"request cannot assert {field}")
    if str(data.get("new_spending")) != "0":
        errors.append("request must preserve zero new spending")
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "source_receipt_valid": receipt.get("valid") is True,
        "control_count": len(CONTROLS),
        "review_completed": False,
        "reviewer_independence_verified": False,
        "gate_a_passed": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def validate_response(
        data: Mapping[str, Any], request_path: Path = DEFAULT_REQUEST,
) -> dict[str, Any]:
    request = _load(request_path)
    request_result = validate_request(request)
    errors: list[str] = []
    incomplete: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("scope") != "independent_human_technical_review_response":
        errors.append("response scope changed")
    if data.get("request_sha256") != _sha(request_path):
        errors.append("response is not bound to the current review request")
    reviewer = data.get("reviewer")
    if not isinstance(reviewer, Mapping):
        errors.append("reviewer must be an object")
        reviewer = {}
    for field in ("reviewer_alias", "competence_basis", "conflict_disclosure",
                  "reviewed_at"):
        if not isinstance(reviewer.get(field), str) or not reviewer[field].strip():
            incomplete.append(f"reviewer.{field}")
    reviewed_at = reviewer.get("reviewed_at")
    if isinstance(reviewed_at, str) and reviewed_at.strip():
        try:
            reviewed_time = datetime.fromisoformat(reviewed_at)
            if reviewed_time.tzinfo is None:
                errors.append("reviewer.reviewed_at must include a timezone")
            elif reviewed_time > datetime.now(timezone.utc):
                errors.append("reviewer.reviewed_at cannot be in the future")
        except ValueError:
            errors.append("reviewer.reviewed_at must be an ISO-8601 timestamp")
    if reviewer.get("relationship_to_aean") != "independent_external":
        incomplete.append("reviewer.relationship_to_aean")
    if reviewer.get("independence_attested") is not True:
        incomplete.append("reviewer.independence_attested")

    checks = data.get("checks")
    expected_checks = request.get("required_checks", [])
    if not isinstance(checks, Mapping):
        errors.append("checks must be an object")
        checks = {}
    elif list(checks) != expected_checks:
        errors.append("checks must match the exact ordered request checks")
    for check in expected_checks:
        if checks.get(check) is not True:
            incomplete.append(f"checks.{check}")

    controls = data.get("controls")
    if not isinstance(controls, list) or len(controls) != len(CONTROLS):
        errors.append("controls must contain the exact ordered review responses")
        controls = []
    elif [item.get("control_name") if isinstance(item, Mapping) else None
          for item in controls] != list(CONTROLS):
        errors.append("control response order or names changed")
    control_verdicts: dict[str, Any] = {}
    for item in controls:
        if not isinstance(item, Mapping):
            continue
        name = item.get("control_name")
        verdict = item.get("verdict")
        control_verdicts[str(name)] = verdict
        if verdict not in VERDICTS:
            incomplete.append(f"controls.{name}.verdict")
        for field in ("findings", "residual_limits"):
            value = item.get(field)
            if not isinstance(value, list) or not value or not all(
                    isinstance(entry, str) and entry.strip() for entry in value):
                incomplete.append(f"controls.{name}.{field}")

    overall = data.get("overall_verdict")
    if overall not in VERDICTS:
        incomplete.append("overall_verdict")
    elif len(control_verdicts) == len(CONTROLS) and all(
            verdict in VERDICTS for verdict in control_verdicts.values()):
        expected_overall = (
            "rejected" if "rejected" in control_verdicts.values() else
            "needs_changes" if "needs_changes" in control_verdicts.values() else
            "accepted")
        if overall != expected_overall:
            errors.append("overall verdict conflicts with control verdicts")
    if not isinstance(data.get("notes"), str) or not data["notes"].strip():
        incomplete.append("notes")
    for field in FALSE_FLAGS:
        if data.get(field) is not False:
            errors.append(f"response cannot assert {field}")
    if str(data.get("new_spending")) != "0":
        errors.append("response must preserve zero new spending")

    review_complete = request_result["valid"] and not errors and not incomplete
    accepted = (review_complete and overall == "accepted" and
                all(control_verdicts.get(name) == "accepted"
                    for name in CONTROLS))
    return {
        "protocol_id": PROTOCOL,
        "valid": request_result["valid"] and not errors,
        "errors": errors,
        "incomplete_fields": sorted(set(incomplete)),
        "review_complete": review_complete,
        "all_controls_accepted": accepted,
        "eligible_to_prepare_kernel_evidence_binding": accepted,
        "reviewer_independence": (
            "self_attested_unverified" if review_complete else "unverified"),
        "reviewer_independence_verified": False,
        "commercial_readiness_records_created": False,
        "gate_a_passed": False,
        "recruitment_authorized": False,
        "pilot_execution_authorized": False,
        "external_actions_authorized": False,
        "payment_authorized": False,
        "legal_clearance": False,
        "new_spending": "0",
    }


def render_request(data: Mapping[str, Any]) -> str:
    result = validate_request(data)
    lines = [
        "# Gate-A independent technical review request",
        "",
        "Review the frozen synthetic receipt and its pinned sources. This is "
        "an engineering review, not legal clearance or pilot authorization.",
        "",
        f"Request SHA-256: `{_sha(DEFAULT_REQUEST)}`",
        f"Source receipt valid: **{str(result['source_receipt_valid']).lower()}**",
        "",
        "## Controls",
        "",
    ]
    lines.extend(f"- `{name}`" for name in CONTROLS)
    lines.extend(["", "## Required checks", ""])
    lines.extend(f"- {item}" for item in data.get("required_checks", []))
    lines.extend([
        "", "Use `templates/gate_a_technical_review_response_v1.json` to "
        "record the response. Identity and independence remain externally "
        "unverified until separately established.", "",
        "This request grants no recruitment, execution, payment or legal authority.",
    ])
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--request", type=Path, default=DEFAULT_REQUEST)
    render = sub.add_parser("render")
    render.add_argument("--request", type=Path, default=DEFAULT_REQUEST)
    check = sub.add_parser("check-response")
    check.add_argument("--request", type=Path, default=DEFAULT_REQUEST)
    check.add_argument("--response", type=Path, default=DEFAULT_RESPONSE)
    packet = sub.add_parser("pack")
    packet.add_argument("--out-dir", type=Path, required=True)
    packet_verify = sub.add_parser("verify-packet")
    packet_verify.add_argument("--packet-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "pack":
        result = assemble_packet(args.out_dir)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["assembled"] else 1
    if args.command == "verify-packet":
        result = verify_packet(args.packet_dir)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["valid"] else 1
    request = _load(args.request)
    if args.command == "render":
        print(render_request(request), end="")
        return 0
    if args.command == "check-response":
        result = validate_response(_load(args.response), args.request)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["review_complete"] else 1
    result = validate_request(request)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
