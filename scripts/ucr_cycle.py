"""Run the bounded UCR-1 synthetic lifecycle and write an auditable artifact.

Usage from the repository root:

    PYTHONPATH=. python scripts/ucr_cycle.py --out <new-directory>

The fixture is local and synthetic. It performs no external business action,
does not exercise a neural model, does not promote any candidate and does not
change the deterministic operating default.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aean.memory import VentureWorkspace
from ops.cognitive_runtime import (STAGES, UnifiedCognitiveRuntime,
                                   synthetic_cycle_spec)
from ops.kernel import Operator
from ops.ledger_read import parse_events, verify_chain
from ops.tool_registry import TrustedToolRegistry


def deterministic_baseline(spec: dict, path: str) -> dict:
    """The pre-existing thin venture workflow, without UCR integration."""
    ws = VentureWorkspace(path, spec["venture_id"] + "-baseline",
                          business_type=spec["business_type"])
    ev = spec["evidence"]
    evr = ws.add_evidence(ev["claim"], ev["source_id"], ev["observed_at"],
                          ev["known_at"], ev["basis"], fields=ev["fields"])
    prop = ws.draft_experiment(
        spec["hypothesis"], spec["metric"], spec["predicted_value"],
        spec["cost_cap"], spec["stop_rule"], spec["alternatives"], [evr["id"]],
        what_would_change=spec["what_would_change"],
        failure_modes=spec["failure_modes"],
        permissions_needed=spec["permissions_needed"],
        allow_simulated_evidence=True)
    rev = spec["operator_review"]
    ws.review_experiment(prop["id"], rev["reviewer"], rev["approve"],
                         rev["approved_budget"])
    meas = spec["measurement"]
    result = ws.record_result(prop["id"], meas["value"], meas["source_id"],
                              meas["observed_at"], meas["known_at"],
                              basis="simulated")
    err = round(result["metric_value"] - spec["predicted_value"], 6)
    return {"workflow": "venture-jsonl-deterministic-baseline",
            "prediction_error": err,
            "metric_value": result["metric_value"],
            "outcome_review": ws.outcome_review(),
            "chain": verify_chain(parse_events(path)),
            "external_actions": 0,
            "integrated_stage_receipts": 0,
            "neural_model_used": False}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True,
                    help="new or existing empty output directory")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    if os.listdir(args.out):
        raise SystemExit("--out must be empty so demo state cannot be mixed "
                         "with real venture records")

    spec = synthetic_cycle_spec()
    db_path = os.path.join(args.out, "ucr.sqlite")
    op = Operator(db_path)
    vid = op.create_venture("UCR Synthetic Demo")
    op.grant(vid, "tool:synthetic_measure", 1, "operator")
    registry = TrustedToolRegistry(op)

    def measure(tool_args):
        return {"cost": 0.0, "metric_value": tool_args["value"],
                "synthetic": True}

    registry.register("synthetic_measure", measure,
                      irreversible=False, requires_idempotency=True,
                      max_cost=0.0)
    workspace = os.path.join(args.out, "ucr-demo.jsonl")
    runtime = UnifiedCognitiveRuntime(op, workspace, vid, registry)
    started = time.time()
    integrated = runtime.run(spec)
    elapsed = time.time() - started
    baseline = deterministic_baseline(
        spec, os.path.join(args.out, "baseline.jsonl"))

    comparison = {
        "kind": "structural_equivalence_not_intelligence_benchmark",
        "same_realized_metric": (
            baseline["metric_value"] ==
            integrated["stages"]["observe_outcomes"]["realized"]),
        "same_prediction_error": (
            baseline["prediction_error"] ==
            integrated["stages"]["observe_outcomes"]["prediction_error"]),
        "baseline_prediction_error": baseline["prediction_error"],
        "ucr_prediction_error":
            integrated["stages"]["observe_outcomes"]["prediction_error"],
        "integrated_stage_receipts": len(integrated["receipts"]),
        "required_stage_receipts": len(STAGES),
        "baseline_integrated_stage_receipts": 0,
        "external_actions": 0,
        "default_policy_changed": False,
        "intelligence_improvement_demonstrated": False,
        "interpretation": (
            "UCR adds auditable integration around the same deterministic "
            "venture records. A single synthetic lifecycle cannot establish "
            "better entrepreneurial decisions."),
    }
    artifact = {
        "protocol": "ucr-1-demo-v1",
        "generated_at": time.time(),
        "environment": {"python": sys.version.split()[0],
                        "platform": platform.platform()},
        "integrated": integrated,
        "deterministic_baseline": baseline,
        "comparison": comparison,
        "elapsed_seconds": elapsed,
        "workspace_chain": verify_chain(parse_events(workspace)),
        "kernel_event_chain": op.verify_event_chain(),
        "real_world_outcome": False,
        "synthetic_fixture": True,
    }
    out_path = os.path.join(args.out, "ucr_demo.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(artifact, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(json.dumps({"artifact": out_path, "status": integrated["status"],
                      "stages": len(integrated["receipts"]),
                      "replay_valid": integrated["replay_valid"],
                      "external_actions": integrated["external_actions"],
                      "comparison": comparison}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
