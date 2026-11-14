"""Verify the shared, non-authorizing AEAN decision-envelope contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from ops.decision_envelope import (CONTRACT, DISPOSITIONS, SOURCE_STATUS_FIELDS,
                                   STATUS_MAP, normalize_decision)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/decision_envelope_v1.json"


def validate_contract(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if data.get("protocol_id") != CONTRACT:
        errors.append("unsupported protocol")
    if data.get("source_status_fields") != SOURCE_STATUS_FIELDS:
        errors.append("source status fields changed")
    if data.get("status_map") != STATUS_MAP:
        errors.append("decision status mapping changed")
    if set(data.get("dispositions", [])) != DISPOSITIONS:
        errors.append("disposition vocabulary changed")
    if data.get("unknown_source_status") != "abstain":
        errors.append("unknown source statuses must abstain")
    if data.get("self_authorizing_source_status") != "blocked":
        errors.append("self-authorizing source outputs must block")
    if data.get("integrated_consumers") != ["ops/executive.py"]:
        errors.append("Executive Core integration is missing")
    if data.get("executive_output_field") != "decision_envelope":
        errors.append("Executive Core output field changed")
    if data.get("preserves_full_source_result") is not True:
        errors.append("full source result must be preserved")
    if data.get("kernel_authority_required") is not True:
        errors.append("independent kernel authority must remain required")
    for field in (
            "authority_granted", "build_authorized", "purchase_authorized",
            "payment_authorized", "external_actions_authorized",
            "new_spending_authorized"):
        if data.get(field) is not False:
            errors.append(f"contract cannot assert {field}")
    return {
        "protocol_id": CONTRACT,
        "valid": not errors,
        "errors": errors,
        "source_count": len(SOURCE_STATUS_FIELDS),
        "mapped_status_count": sum(len(row) for row in STATUS_MAP.values()),
        "disposition_count": len(DISPOSITIONS),
        "authority_granted": False,
        "external_actions_authorized": False,
        "new_spending_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--input", type=Path, default=DEFAULT)
    demo = sub.add_parser("demo")
    demo.add_argument("--source", choices=tuple(SOURCE_STATUS_FIELDS),
                      required=True)
    demo.add_argument("--result", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "demo":
        result = json.loads(args.result.read_text(encoding="utf-8"))
        print(json.dumps(normalize_decision(args.source, result),
                         indent=2, sort_keys=True))
        return 0
    data = json.loads(args.input.read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
