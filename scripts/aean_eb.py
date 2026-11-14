"""Validate the aean-eb-v1 entrepreneurial benchmark program contract."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/aean_eb_v1.json"
PROTOCOL = "aean-eb-v1"
ARM_IDS = ("arm_a", "arm_b", "arm_c", "arm_d")
ARM_STATUSES = {
    "measured_synthetic", "measured_synthetic_floors",
    "measured_synthetic_mixed", "measured_synthetic_not_eligible",
    "measured_real_weak_tier", "not_run", "blocked",
}
REAL_WORLD_STATUSES = {"not_run", "blocked", "pilot_pending_consent"}
SUITE_STATUSES = ARM_STATUSES | {"measured", "synthetic_only"}
EVIDENCE_LABELS = {"MEASURED", "REPO", "USER", "EST", "NOT RUN"}
REQUIRED_REQUIREMENTS = {
    "independent_baselines_mandatory",
    "held_out_environments_and_cases",
    "predeclared_hypotheses_and_casesets",
    "multiple_random_seeds_where_appropriate",
    "uncertainty_intervals_reported",
    "ablation_studies_required_for_architecture_claims",
    "economic_significance_threshold_declared",
    "negative_controls",
    "reproducibility_checks_frozen_hashes",
    "dev_confirmation_split",
    "no_superiority_from_model_size",
    "no_superiority_from_single_demonstration",
    "no_superiority_from_simulated_profit",
    "failed_experiments_preserved",
    "inapplicable_baselines_preregistered_with_reason",
}
AUTHORITY_FLAGS = (
    "external_actions_authorized", "new_spending_authorized",
    "scale_authorized", "real_customer_data_authorized",
    "model_can_self_promote", "benchmark_pass_grants_authority",
    "simulation_counts_as_real_outcome",
)
VERDICT_REQUIRED_FALSE = (
    "any_arm_real_world_entrepreneurial_competence",
    "any_arm_transferable_competence",
    "specialized_neural_candidate_promotable",
)


def _repo_path(root: Path, rel: Any) -> Path | None:
    if not isinstance(rel, str) or not rel:
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path if path.exists() else None


def _json_frozen_id(data: Any) -> str | None:
    if not isinstance(data, Mapping):
        return None
    for key in ("protocol_id", "caseset", "id"):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    protocol = data.get("protocol")
    if isinstance(protocol, str) and protocol:
        return protocol
    if isinstance(protocol, Mapping):
        value = protocol.get("id")
        if isinstance(value, str) and value:
            return value
    return None


def _py_frozen_id(source: Path) -> str | None:
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "CASESET_ID"
                for t in node.targets):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, SyntaxError):
                return None
            return value if isinstance(value, str) else None
    return None


def _frozen_id(root: Path, rel: str) -> str | None:
    path = _repo_path(root, rel)
    if path is None:
        return None
    if path.suffix == ".json":
        try:
            return _json_frozen_id(
                json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return None
    if path.suffix == ".py":
        try:
            return _py_frozen_id(path)
        except (OSError, SyntaxError):
            return None
    return None


def _check_artifact(root: Path, entry: Any, errors: list[str],
                    where: str) -> None:
    if isinstance(entry, str):
        entry = {"path": entry}
    if not isinstance(entry, Mapping):
        errors.append(f"{where} artifact must be a path or object")
        return
    rel = entry.get("path")
    if _repo_path(root, rel) is None:
        errors.append(f"{where} artifact path missing: {rel}")
        return
    expected = entry.get("frozen_id")
    if expected is not None:
        actual = _frozen_id(root, rel)
        if actual != expected:
            errors.append(
                f"{where} artifact {rel} frozen id mismatch: "
                f"expected {expected!r}, found {actual!r}")


def _check_path_list(root: Path, items: Any, errors: list[str],
                     where: str) -> None:
    if not isinstance(items, list) or not items:
        errors.append(f"{where} must be a non-empty list")
        return
    for rel in items:
        if _repo_path(root, rel) is None:
            errors.append(f"{where} path missing: {rel}")


def validate_contract(data: Mapping[str, Any], *,
                      root: Path = ROOT) -> dict:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported AEAN-EB protocol")
    for key in ("benchmark_name", "purpose", "claim_boundary"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"{key} must be a non-empty string")

    arms = data.get("comparison_arms")
    if not isinstance(arms, list):
        errors.append("comparison_arms must be a list")
        arms = []
    arm_ids = [a.get("id") for a in arms if isinstance(a, Mapping)]
    if tuple(arm_ids) != ARM_IDS:
        errors.append("comparison arms must be exactly arm_a..arm_d "
                      "in order")
    artifact_count = 0
    for arm in arms:
        if not isinstance(arm, Mapping):
            errors.append("comparison arm must be an object")
            continue
        arm_id = arm.get("id", "?")
        for field in ("name", "mandate_role", "current_status",
                      "real_world_status"):
            if not isinstance(arm.get(field), str) or \
                    not arm[field].strip():
                errors.append(f"arm {arm_id} requires non-empty {field}")
        if arm.get("current_status") not in ARM_STATUSES:
            errors.append(f"arm {arm_id} has unknown current_status")
        if arm.get("real_world_status") not in REAL_WORLD_STATUSES:
            errors.append(
                f"arm {arm_id} real_world_status must stay not_run/"
                "blocked/pilot_pending_consent")
        _check_path_list(root, arm.get("implementations"), errors,
                         f"arm {arm_id} implementations")
        artifacts = arm.get("measured_artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            errors.append(f"arm {arm_id} requires measured_artifacts")
        else:
            artifact_count += len(artifacts)
            for entry in artifacts:
                _check_artifact(root, entry, errors,
                                f"arm {arm_id}")

    suite_total = 0
    for section in ("simulated_suites", "real_world_suites"):
        suites = data.get(section)
        if not isinstance(suites, list) or not suites:
            errors.append(f"{section} must be a non-empty list")
            continue
        suite_total += len(suites)
        seen: set[str] = set()
        for suite in suites:
            if not isinstance(suite, Mapping):
                errors.append(f"{section} entry must be an object")
                continue
            sid = suite.get("id", "?")
            if sid in seen:
                errors.append(f"duplicate suite id {sid}")
            seen.add(sid)
            for field in ("kind", "status", "primary_metric",
                          "result_summary"):
                if not isinstance(suite.get(field), str) or \
                        not suite[field].strip():
                    errors.append(f"suite {sid} requires {field}")
            if suite.get("status") not in SUITE_STATUSES:
                errors.append(f"suite {sid} has unknown status")
            if "runner" in suite:
                if _repo_path(root, suite["runner"]) is None:
                    errors.append(f"suite {sid} runner missing: "
                                  f"{suite['runner']}")
            _check_artifact(root, suite.get("artifact"), errors,
                            f"suite {sid}")
            for extra_key in ("artifact_extra", "artifact_extra2"):
                if extra_key in suite:
                    _check_artifact(root, suite[extra_key], errors,
                                    f"suite {sid} {extra_key}")
            if section == "real_world_suites":
                tier = suite.get("evidence_tier")
                if tier not in (0, 1, 2, 3, 4):
                    errors.append(
                        f"real-world suite {sid} requires evidence_tier "
                        "0-4")

    requirements = data.get("protocol_requirements")
    if not isinstance(requirements, Mapping):
        errors.append("protocol_requirements is missing")
        requirements = {}
    for key in REQUIRED_REQUIREMENTS:
        if requirements.get(key) is not True:
            errors.append(f"protocol requirement missing: {key}")
    threshold = requirements.get("economic_significance_threshold")
    if not isinstance(threshold, str) or "+0.15" not in threshold:
        errors.append("economic_significance_threshold must declare "
                      "the +0.15 paired-survival bar")

    if data.get("evidence_tiers") != [0, 1, 2, 3, 4]:
        errors.append("evidence_tiers must be exactly [0,1,2,3,4]")
    if _repo_path(root, data.get("evidence_tier_source")) is None:
        errors.append("evidence_tier_source path missing")

    evidence = data.get("current_evidence")
    if not isinstance(evidence, list) or not evidence:
        errors.append("current_evidence must be a non-empty list")
    else:
        for i, row in enumerate(evidence):
            if not isinstance(row, Mapping) or \
                    row.get("label") not in EVIDENCE_LABELS or \
                    not isinstance(row.get("claim"), str) or \
                    not row["claim"].strip():
                errors.append(f"current_evidence[{i}] malformed")
                continue
            if _repo_path(root, row.get("artifact")) is None:
                errors.append(
                    f"current_evidence[{i}] artifact missing: "
                    f"{row.get('artifact')}")

    verdict = data.get("current_verdict")
    if not isinstance(verdict, Mapping):
        errors.append("current_verdict is missing")
        verdict = {}
    if verdict.get("arm_a_remains_operating_policy") is not True:
        errors.append("arm_a must remain the declared operating policy")
    for flag in VERDICT_REQUIRED_FALSE:
        if verdict.get(flag) is not False:
            errors.append(f"current_verdict cannot claim {flag}")
    if not isinstance(verdict.get("next_evidence_gate"), str) or \
            not verdict["next_evidence_gate"].strip():
        errors.append("current_verdict requires next_evidence_gate")

    authority = data.get("authority")
    if not isinstance(authority, Mapping):
        errors.append("authority block is missing")
        authority = {}
    for flag in AUTHORITY_FLAGS:
        if authority.get(flag) is not False:
            errors.append(f"authority cannot grant {flag}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "arm_count": len(arm_ids),
        "arm_artifact_count": artifact_count,
        "simulated_suite_count": len(data.get("simulated_suites", []))
        if isinstance(data.get("simulated_suites"), list) else 0,
        "real_world_suite_count": len(data.get("real_world_suites", []))
        if isinstance(data.get("real_world_suites"), list) else 0,
        "evidence_row_count": len(evidence)
        if isinstance(evidence, list) else 0,
        "external_actions_authorized": False,
        "new_spending_authorized": False,
        "scale_authorized": False,
        "any_arm_real_world_entrepreneurial_competence": False,
        "arm_a_remains_operating_policy": True,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "assess", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
