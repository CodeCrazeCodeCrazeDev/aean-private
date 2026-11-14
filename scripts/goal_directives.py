"""Validate the goal-directives-v1 coverage audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/goal_directives_v1.json"
AUDIT_ID = "goal-directives-v1"
DIRECTIVE_IDS = tuple(f"D{i}" for i in range(1, 16))
EVIDENCE_LABELS = ["MEASURED", "REPO", "USER", "EST", "NOT RUN"]
STATUSES = {
    "spec_covered", "spec_covered_partial_measurement",
    "implemented_measured_synthetic", "implemented",
    "contract_bound", "implemented_tested", "narrow_mvp_only",
    "partial", "implemented_gated", "not_demonstrated",
    "architecture_only", "specified_enforced", "adhered",
    "fully_instrumented_blocked_on_customer",
    "covered_by_contract_docs",
}
EXECUTION_STEPS = (
    "feasibility_assessment", "competing_architectures",
    "first_experiment_design", "freeze_initial_problem",
    "deterministic_baseline", "minimum_economic_state_model",
    "authorization_kernel", "evidence_grounded_decision_workflow",
    "compare_vs_unchanged_baseline", "first_controlled_commercial_experiment",
    "preserve_all_results", "decide_next_investment",
)
VERDICT_MUST_BE = {
    "real_world_entrepreneurial_competence_demonstrated": False,
    "real_customers": 0,
    "real_transactions": 0,
}
AUTHORITY_FLAGS = (
    "external_actions_authorized", "new_spending_authorized",
    "scale_authorized", "audit_grants_capability",
)
CURRENT_BINDINGS = {
    "D2": {
        "status": "implemented_measured_synthetic",
        "artifacts": ("audit/world_rep_v1.json",),
        "contains": {
            "evidence": ("synthetic negative",),
            "unresolved": ("did not show",),
        },
    },
    "D3": {
        "artifacts": ("audit/decision_envelope_v1.json",),
        "contains": {
            "evidence": ("four decision producers",),
            "unresolved": ("not every decision-producing module",),
        },
    },
    "D7": {
        "status": "implemented_tested",
        "artifacts": ("evaluation/outcome_order_e2e_v2",),
        "contains": {
            "evidence": ("13/13 synthetic safety cases",),
            "unresolved": ("No real customer",),
        },
    },
    "D8": {
        "artifacts": ("ops/store_consistency.py",),
        "contains": {
            "evidence": ("no universal atomic store exists",
                         "structural only"),
            "unresolved": ("no cross-store atomic transaction",),
            "required_validation": ("crash recovery", "migration/rollback"),
        },
        "forbidden": {
            "evidence": ("single authoritative state via kernel+ledgers",),
        },
    },
    "D11": {
        "artifacts": ("audit/marketplace_brain_failure_drill_v1.json",),
        "contains": {
            "evidence": ("five implemented local read surfaces",),
            "required_validation": ("six absent production surfaces",),
        },
    },
}


def _repo_path(root: Path, rel: Any) -> bool:
    if not isinstance(rel, str) or not rel:
        return False
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return False
    return path.exists()


def validate_audit(data: Mapping[str, Any], *,
                   root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("audit_id") != AUDIT_ID:
        errors.append("unsupported audit id")
    if data.get("evidence_labels") != EVIDENCE_LABELS:
        errors.append("evidence_labels must be the five canonical labels")

    directives = data.get("directives")
    if not isinstance(directives, list):
        errors.append("directives must be a list")
        directives = []
    ids = [d.get("id") for d in directives if isinstance(d, Mapping)]
    if tuple(ids) != DIRECTIVE_IDS:
        errors.append("directives must be exactly D1..D15 in order")
    artifact_count = 0
    for row in directives:
        if not isinstance(row, Mapping):
            errors.append("directive entry must be an object")
            continue
        did = row.get("id", "?")
        for field in ("title", "status", "evidence", "unresolved",
                      "required_validation"):
            if not isinstance(row.get(field), str) or \
                    not row[field].strip():
                errors.append(f"directive {did} requires {field}")
        if row.get("status") not in STATUSES:
            errors.append(f"directive {did} has unknown status")
        artifacts = row.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            errors.append(f"directive {did} requires artifacts")
        else:
            artifact_count += len(artifacts)
            for rel in artifacts:
                if not _repo_path(root, rel):
                    errors.append(
                        f"directive {did} artifact missing: {rel}")

    # These bindings prevent the machine verifier from accepting narrative
    # regressions after later measured work lands. They bind bounded evidence
    # and its limitations; they do not convert a repository result into a
    # real-world capability claim.
    by_id = {row.get("id"): row for row in directives
             if isinstance(row, Mapping)}
    for did, binding in CURRENT_BINDINGS.items():
        row = by_id.get(did)
        if row is None:
            continue
        expected_status = binding.get("status")
        if expected_status and row.get("status") != expected_status:
            errors.append(
                f"directive {did} current status must be {expected_status}")
        artifacts = row.get("artifacts", [])
        for rel in binding.get("artifacts", ()):
            if rel not in artifacts:
                errors.append(
                    f"directive {did} current evidence artifact missing: {rel}")
        for field, phrases in binding.get("contains", {}).items():
            value = row.get(field, "")
            for phrase in phrases:
                if phrase not in value:
                    errors.append(
                        f"directive {did} {field} must retain: {phrase}")
        for field, phrases in binding.get("forbidden", {}).items():
            value = row.get(field, "")
            for phrase in phrases:
                if phrase in value:
                    errors.append(
                        f"directive {did} {field} contains stale claim: {phrase}")

    verdict = data.get("global_verdict")
    if not isinstance(verdict, Mapping):
        errors.append("global_verdict is missing")
        verdict = {}
    for key, expected in VERDICT_MUST_BE.items():
        if verdict.get(key) != expected:
            errors.append(f"global_verdict cannot claim {key}={expected}")
    for key in ("operating_policy", "critical_path",
                "qualified_entrepreneurial_domains"):
        if not isinstance(verdict.get(key), str) or \
                not verdict[key].strip():
            errors.append(f"global_verdict requires {key}")

    execution = data.get("execution_order_assessment")
    if not isinstance(execution, Mapping):
        errors.append("execution_order_assessment is missing")
    else:
        for step in EXECUTION_STEPS:
            if step not in execution:
                errors.append(f"execution step missing: {step}")

    authority = data.get("authority")
    if not isinstance(authority, Mapping):
        errors.append("authority block is missing")
        authority = {}
    for flag in AUTHORITY_FLAGS:
        if authority.get(flag) is not False:
            errors.append(f"authority cannot grant {flag}")

    return {
        "audit_id": AUDIT_ID,
        "valid": not errors,
        "errors": errors,
        "directive_count": len(ids),
        "artifact_count": artifact_count,
        "real_world_entrepreneurial_competence_demonstrated": False,
        "real_customers": 0,
        "real_transactions": 0,
        "external_actions_authorized": False,
        "new_spending_authorized": False,
        "scale_authorized": False,
        "audit_grants_capability": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "show"))
    parser.add_argument("--audit", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.audit.read_text(encoding="utf-8"))
    result = validate_audit(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
