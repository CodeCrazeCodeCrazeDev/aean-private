"""Validate the learn-readiness-v1 contract.

Binds the goal's AEAN-LEARN prerequisite list (section 11) to tested
repository machinery. The verifier enforces honest invariants: every
named prerequisite has a status from the declared vocabulary, the ten
required prerequisites are all present, declared machinery paths
exist on disk, gaps are listed not hidden, and every authority flag
in the verdict is false. It verifies the BINDING, not the training.

Usage:  PYTHONPATH=. python scripts/learn_readiness.py verify [path]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/learn_readiness_v1.json"
PROTOCOL = "learn-readiness-v1"

REQUIRED_PREREQS = {
    "reliable_trajectory_schema", "trusted_environment_observations",
    "independent_graders", "reward_definitions",
    "replayable_experiments", "dataset_provenance",
    "leakage_detection", "reward_hacking_tests",
    "model_versioning", "regression_tests",
}
STATUS_VOCAB = {"covered", "covered_sim", "partial", "absent"}
VERDICT_FALSE_FLAGS = (
    "training_authorized", "new_spending_authorized",
    "weight_modification_authorized",
)

_PATH_RE = re.compile(r"((?:training|eval|env|ops|belief|aean|tests)"
                    r"/[A-Za-z0-9_./]+\.py)")


def _machinery_paths(text: str) -> list[str]:
    return _PATH_RE.findall(text or "")


def validate_contract(data: Any) -> dict:
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return {"protocol_id": PROTOCOL, "valid": False,
                "errors": ["contract_not_a_mapping"]}
    if data.get("contract") != PROTOCOL:
        errors.append("contract_id_mismatch")

    reqs = data.get("prerequisites")
    if not isinstance(reqs, list):
        reqs = []
        errors.append("prerequisites_missing")
    seen = set()
    for i, p in enumerate(reqs):
        if not isinstance(p, Mapping):
            errors.append(f"prerequisites[{i}]:not_a_mapping")
            continue
        name = p.get("prerequisite")
        seen.add(name)
        if p.get("status") not in STATUS_VOCAB:
            errors.append(f"prerequisites[{i}]:bad_status:"
                          f"{p.get('status')!r}")
        mach = p.get("machinery")
        if not isinstance(mach, str) or not mach.strip():
            errors.append(f"prerequisites[{i}]:machinery_missing")
        else:
            for path in _machinery_paths(mach):
                if not (ROOT / path).is_file():
                    errors.append(f"prerequisites[{i}]:"
                                  f"machinery_path_missing:{path}")
        if p.get("status") == "partial" and not p.get("gap"):
            errors.append(f"prerequisites[{i}]:partial_without_gap")
        if not p.get("tested_by"):
            errors.append(f"prerequisites[{i}]:tested_by_missing")
    missing = REQUIRED_PREREQS - seen
    if missing:
        errors.append("prerequisites_missing_names:"
                      + ",".join(sorted(missing)))

    ladder = (data.get("comparison_arms") or {}).get("ladder")
    if not isinstance(ladder, list) or len(ladder) < 5:
        errors.append("comparison_arms_ladder_incomplete")
    else:
        for i, r in enumerate(ladder):
            if not isinstance(r, Mapping) or r.get("rung") != i \
                    or not r.get("arm") or not r.get("gate"):
                errors.append(f"ladder[{i}]:malformed")
    if not (data.get("comparison_arms") or {}).get("rule"):
        errors.append("comparison_arms_rule_missing")

    verdict = data.get("verdict")
    if not isinstance(verdict, Mapping):
        errors.append("verdict_missing")
    else:
        for flag in VERDICT_FALSE_FLAGS:
            if verdict.get(flag) is not False:
                errors.append(f"verdict_flag_must_be_false:{flag}")
        if not verdict.get("prerequisites_met_for"):
            errors.append("verdict_scope_missing")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "prerequisites_declared": len(seen & REQUIRED_PREREQS),
        "prerequisites_total": len(reqs),
        "statuses": {p.get("prerequisite"): p.get("status")
                     for p in reqs if isinstance(p, Mapping)},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["verify"])
    ap.add_argument("path", nargs="?", default=str(DEFAULT))
    args = ap.parse_args()
    data = json.loads(Path(args.path).read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
