"""Validate AEAN's evidence-gated mandate roadmap."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/mandate_roadmap_v1.json"
PROTOCOL = "mandate-roadmap-v1"
STATUSES = {"evidence_incomplete", "components_present_not_qualified",
            "blocked", "not_started", "qualified"}
REQUIRED_PHASE_FIELDS = {
    "phase", "name", "status", "phase_qualified", "dependencies",
    "deliverables", "resources", "milestones", "entry_criteria",
    "exit_criteria", "stop_or_demotion", "evidence",
}


def validate_roadmap(data: Mapping[str, Any], *, root: Path = ROOT) -> dict:
    errors = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    if data.get("progression_not_inevitable") is not True:
        errors.append("roadmap must state that progression is not inevitable")
    if data.get("zero_new_spending_now") is not True:
        errors.append("current zero-spending constraint is missing")
    if data.get("external_actions_authorized") is not False:
        errors.append("roadmap cannot authorize external actions")
    phases = data.get("phases")
    if not isinstance(phases, list):
        phases = []
        errors.append("phases must be a list")
    by_id = {}
    for row in phases:
        if not isinstance(row, Mapping):
            errors.append("phase entry must be an object")
            continue
        missing = REQUIRED_PHASE_FIELDS - set(row)
        if missing:
            errors.append(f"phase {row.get('phase')} missing: {sorted(missing)}")
            continue
        phase = row["phase"]
        if isinstance(phase, bool) or not isinstance(phase, int) or phase in by_id:
            errors.append("phase ids must be unique integers")
            continue
        by_id[phase] = row
        if row["status"] not in STATUSES:
            errors.append(f"phase {phase} has invalid status")
        if row["phase_qualified"] is not (row["status"] == "qualified"):
            errors.append(f"phase {phase} qualification/status mismatch")
        for field in ("deliverables", "milestones", "entry_criteria",
                      "exit_criteria", "stop_or_demotion", "evidence"):
            if not isinstance(row[field], list) or not row[field]:
                errors.append(f"phase {phase} requires non-empty {field}")
        deps = row["dependencies"]
        if not isinstance(deps, list) or any(
                isinstance(dep, bool) or not isinstance(dep, int) or dep >= phase
                for dep in deps):
            errors.append(f"phase {phase} dependencies must be earlier phases")
        resources = row["resources"]
        budget = resources.get("cash_budget") if isinstance(resources, Mapping) else None
        if not isinstance(budget, Mapping):
            errors.append(f"phase {phase} cash budget is missing")
        else:
            if budget.get("currency") != "USD":
                errors.append(f"phase {phase} budget currency must be USD")
            if str(budget.get("current_authorized")) != "0":
                errors.append(f"phase {phase} improperly authorizes spending")
            try:
                low = int(budget.get("estimate_low"))
                high = int(budget.get("estimate_high"))
                if low < 0 or high < low:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append(f"phase {phase} cost range is invalid")
        for evidence in row["evidence"]:
            path = (root / evidence).resolve()
            try:
                path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"phase {phase} evidence escapes repository")
                continue
            if not path.exists():
                errors.append(f"phase {phase} evidence missing: {evidence}")
    if set(by_id) != set(range(9)):
        errors.append("roadmap must contain exactly phases 0 through 8")
    for phase, row in by_id.items():
        unknown = set(row["dependencies"]) - set(by_id)
        if unknown:
            errors.append(f"phase {phase} has unknown dependencies: {sorted(unknown)}")
        if row["phase_qualified"]:
            unqualified = [dep for dep in row["dependencies"]
                           if not by_id[dep]["phase_qualified"]]
            if unqualified:
                errors.append(f"phase {phase} qualified before dependencies {unqualified}")
    phase5 = by_id.get(5, {})
    commerce_text = json.dumps(phase5, sort_keys=True).lower()
    for term in ("agreement", "payment provider", "reconciliation", "compliance",
                 "dispute", "settlement"):
        if term not in commerce_text:
            errors.append(f"phase 5 missing commerce gate: {term}")
    phase3_text = json.dumps(by_id.get(3, {}), sort_keys=True).lower()
    for term in ("paying", "contribution", "refund", "repeat"):
        if term not in phase3_text:
            errors.append(f"phase 3 missing validation gate: {term}")
    qualified = sorted(phase for phase, row in by_id.items()
                       if row["phase_qualified"])
    return {
        "protocol_id": PROTOCOL, "valid": not errors, "errors": errors,
        "phase_count": len(by_id), "qualified_phases": qualified,
        "current_phase_gate": "phase_0_not_passed" if 0 in by_id and
            not by_id[0]["phase_qualified"] else "phase_0_passed",
        "scale_authorized": False,
        "external_actions_authorized": False,
        "current_commercial_ceiling": data.get("current_commercial_ceiling"),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "show"))
    parser.add_argument("--roadmap", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.roadmap.read_text(encoding="utf-8"))
    result = validate_roadmap(data)
    print(json.dumps(result if args.command == "verify" else data,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
