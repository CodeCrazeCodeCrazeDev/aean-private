"""Verify and assess AEAN's mandate-wide adversarial review artifact."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REVIEW = ROOT / "audit" / "mandate_adversarial_findings_v1.json"
REQUIRED_LENSES = {"technical", "scientific", "economic", "commercial",
                   "security", "legal"}
SEVERITIES = {"critical", "high", "medium", "low"}
STATUSES = {"open", "mitigated", "accepted", "closed"}
REQUIRED_FINDING_FIELDS = {
    "id", "lens", "severity", "status", "title", "claim_at_risk",
    "evidence", "required_proof", "owner", "blocks",
}


def load_review(path: Path = DEFAULT_REVIEW) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_review(review: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    errors: list[str] = []
    if review.get("protocol_id") != "mandate-adversarial-review-v1":
        errors.append("unexpected protocol_id")
    lenses = review.get("lenses")
    if not isinstance(lenses, list) or set(lenses) != REQUIRED_LENSES:
        errors.append("all six required review lenses must appear exactly once")
    elif len(lenses) != len(set(lenses)):
        errors.append("review lenses contain duplicates")

    findings = review.get("findings")
    if not isinstance(findings, list) or not findings:
        errors.append("findings must be a nonempty list")
        findings = []
    ids: list[str] = []
    root_resolved = root.resolve()
    for index, finding in enumerate(findings):
        prefix = f"finding[{index}]"
        if not isinstance(finding, dict):
            errors.append(f"{prefix} must be an object")
            continue
        missing = sorted(REQUIRED_FINDING_FIELDS - set(finding))
        if missing:
            errors.append(f"{prefix} missing fields: {','.join(missing)}")
            continue
        finding_id = finding["id"]
        if not isinstance(finding_id, str) or not finding_id.startswith("AR-"):
            errors.append(f"{prefix} has invalid id")
        else:
            ids.append(finding_id)
        if finding["lens"] not in REQUIRED_LENSES:
            errors.append(f"{finding_id} has invalid lens")
        if finding["severity"] not in SEVERITIES:
            errors.append(f"{finding_id} has invalid severity")
        if finding["status"] not in STATUSES:
            errors.append(f"{finding_id} has invalid status")
        for field in ("title", "claim_at_risk", "owner"):
            if not isinstance(finding[field], str) or not finding[field].strip():
                errors.append(f"{finding_id} has empty {field}")
        for field in ("evidence", "required_proof", "blocks"):
            value = finding[field]
            if not isinstance(value, list) or not value or any(
                    not isinstance(item, str) or not item.strip()
                    for item in value):
                errors.append(f"{finding_id} has invalid {field}")
        if isinstance(finding["evidence"], list):
            for evidence in finding["evidence"]:
                if not isinstance(evidence, str):
                    continue
                candidate = (root / evidence).resolve()
                try:
                    candidate.relative_to(root_resolved)
                except ValueError:
                    errors.append(f"{finding_id} evidence escapes repository: {evidence}")
                    continue
                if not candidate.exists():
                    errors.append(f"{finding_id} evidence missing: {evidence}")
    duplicates = sorted(item for item, count in Counter(ids).items() if count > 1)
    if duplicates:
        errors.append("duplicate finding ids: " + ",".join(duplicates))

    id_set = set(ids)
    coverage = review.get("deliverable_coverage")
    expected_deliverables = {f"D{number:02d}" for number in range(1, 16)}
    if not isinstance(coverage, dict) or set(coverage) != expected_deliverables:
        errors.append("deliverable_coverage must contain exactly D01-D15")
        coverage = {}
    for deliverable, covered_ids in coverage.items():
        if not isinstance(covered_ids, list) or not covered_ids:
            errors.append(f"{deliverable} has no adversarial finding")
            continue
        unknown = sorted(set(covered_ids) - id_set)
        if unknown:
            errors.append(f"{deliverable} references unknown findings: " +
                          ",".join(unknown))

    blockers = sorted(
        finding["id"] for finding in findings
        if isinstance(finding, dict) and finding.get("status") == "open" and
        finding.get("severity") in {"critical", "high"} and
        isinstance(finding.get("id"), str))
    decision = review.get("decision")
    if not isinstance(decision, dict):
        errors.append("decision must be an object")
        decision = {}
    required_decision = {
        "program_status", "scale_gate", "commercial_stage_ceiling",
        "autonomy_ceiling", "external_independent_review_completed", "reason",
    }
    missing_decision = sorted(required_decision - set(decision))
    if missing_decision:
        errors.append("decision missing: " + ",".join(missing_decision))
    if blockers and decision.get("scale_gate") != "fail":
        errors.append("scale_gate must fail while critical/high findings are open")
    if decision.get("external_independent_review_completed") is not False:
        errors.append("external independent review is not evidenced")
    if review.get("review_independence") != \
            "internal_adversarial_review_not_external_replication":
        errors.append("review independence must remain explicitly internal")

    severity_counts = Counter(
        finding.get("severity") for finding in findings
        if isinstance(finding, dict) and finding.get("severity") in SEVERITIES)
    status_counts = Counter(
        finding.get("status") for finding in findings
        if isinstance(finding, dict) and finding.get("status") in STATUSES)
    return {
        "protocol_id": review.get("protocol_id"),
        "valid": not errors,
        "errors": errors,
        "finding_count": len(findings),
        "severity_counts": dict(sorted(severity_counts.items())),
        "status_counts": dict(sorted(status_counts.items())),
        "blocking_findings": blockers,
        "scale_ready": not blockers and decision.get("scale_gate") == "pass",
        "decision": decision,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess"),
                        nargs="?", default="verify")
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    result = verify_review(load_review(args.review))
    if args.command == "assess":
        result = {**result, "required_action": (
            "resolve blocking findings with the required proof; do not scale"
            if result["blocking_findings"] else
            "obtain external independent review before any scale decision")}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
