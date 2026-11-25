"""Validate the econ-wm-baseline-v1 coverage contract.

Binds the goal's AEAN-ECON-WM forecast targets and baseline approaches
to repository machinery that already exists and is measured. The
verifier enforces the honest invariants: every named target has a
status from the declared vocabulary, the required baseline set is
implemented, unmeasured metrics are listed rather than claimed, and no
authority flag is true. It verifies the BINDING, not the forecasts.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/econ_wm_baseline_v1.json"
PROTOCOL = "econ-wm-baseline-v1"
REQUIRED_TARGETS = {
    "service_demand", "customer_conversions", "implementation_costs",
    "delivery_times", "cash_flow", "customer_retention",
    "operational_failures", "financial_downside",
}
STATUS_VOCAB = {"covered_sim", "covered_sim_and_recorded",
                "covered_contract", "covered_recorded",
                "partial", "absent"}
REQUIRED_BASELINES = {"persistence", "linear_regression",
                      "deterministic_financial_simulation"}
AUTHORITY_FLAGS = (
    "external_actions_authorized", "new_spending_authorized",
    "neural_wm_promoted", "simulation_counts_as_real_outcome",
)


def validate_contract(data: Any) -> dict:
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return {"protocol_id": PROTOCOL, "valid": False,
                "errors": ["contract_not_a_mapping"]}
    if data.get("contract") != PROTOCOL:
        errors.append("contract_id_mismatch")

    targets = data.get("forecast_targets")
    if not isinstance(targets, list):
        targets = []
        errors.append("forecast_targets_missing")
    seen = set()
    for i, t in enumerate(targets):
        if not isinstance(t, Mapping):
            errors.append(f"targets[{i}]:not_a_mapping")
            continue
        name = t.get("target")
        seen.add(name)
        if t.get("status") not in STATUS_VOCAB:
            errors.append(f"targets[{i}]:bad_status:"
                          f"{t.get('status')!r}")
        if not (isinstance(t.get("machinery"), str)
                and t["machinery"].strip()):
            errors.append(f"targets[{i}]:machinery_empty")
        if t.get("status") in STATUS_VOCAB - {"absent"} and \
                not (isinstance(t.get("measured"), str)
                     and t["measured"].strip()):
            errors.append(f"targets[{i}]:covered_without_basis")
    missing = REQUIRED_TARGETS - seen
    if missing:
        errors.append(f"missing_targets:{sorted(missing)}")

    baselines = data.get("baseline_approaches")
    if not isinstance(baselines, Mapping):
        errors.append("baseline_approaches_missing")
    else:
        impl = baselines.get("implemented")
        if not isinstance(impl, Mapping):
            errors.append("implemented_missing")
        else:
            for req in REQUIRED_BASELINES:
                if req not in impl and not (
                        req == "linear_regression" and
                        "linear_regression" in impl):
                    errors.append(f"baseline_missing:{req}")
        verdict = baselines.get("verdict")
        if not (isinstance(verdict, str) and verdict.strip()):
            errors.append("baseline_verdict_missing")

    metrics = data.get("evaluation_metrics")
    if not isinstance(metrics, Mapping):
        errors.append("evaluation_metrics_missing")
    else:
        if not isinstance(metrics.get("not_measured"), list):
            errors.append("not_measured_list_missing")
        measured = metrics.get("measured")
        if not isinstance(measured, Mapping):
            errors.append("measured_map_missing")
        # honesty invariant: no metric may appear in both lists
        if isinstance(measured, Mapping) and isinstance(
                metrics.get("not_measured"), list):
            overlap = set(measured) & set(metrics["not_measured"])
            if overlap:
                errors.append(f"metric_in_both:{sorted(overlap)}")

    verdict = data.get("verdict")
    if not isinstance(verdict, Mapping):
        errors.append("verdict_missing")
    else:
        if verdict.get("structured_state_selected") is not True:
            errors.append("verdict_must_select_structured_state")
        if verdict.get("neural_wm_justified") is not False:
            errors.append("neural_wm_justified_must_be_false")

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
        "target_count": len(targets),
        "targets_covered": sum(
            1 for t in targets if isinstance(t, Mapping)
            and t.get("status") != "absent"),
        "structured_state_selected": True,
        "neural_wm_promoted": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
