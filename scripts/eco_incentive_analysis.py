"""CLI runner and verifier for eco-incentive-v1 (G10 / C15)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval.eco_incentive import (
    run_eco_incentive_analysis,
    verify_incentive_results,
)

DEFAULT_OUTPUT = Path("evaluation/eco_incentive_v1/results.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="eco-incentive-v1 mechanism & strategic-adoption analysis")
    parser.add_argument("command", choices=("run", "verify", "show"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    if args.command == "run":
        report = run_eco_incentive_analysis(output_path=args.output)
        ok, errs = verify_incentive_results(report)
        print(json.dumps({"valid": ok, "errors": errs, "overall_recommendation": report["overall_recommendation"]}, indent=2))
        return 0 if ok else 1

    if not args.output.exists():
        print(json.dumps({"valid": False, "errors": [f"missing {args.output}"]}, indent=2))
        return 1

    data = json.loads(args.output.read_text(encoding="utf-8"))
    if args.command == "verify":
        ok, errs = verify_incentive_results(data)
        print(json.dumps({"valid": ok, "errors": errs}, indent=2))
        return 0 if ok else 1

    summary = {
        arm: {
            "heldout_verdict": data["arms"][arm]["heldout"]["mechanism_verdict"],
            "heldout_surplus_delta": data["arms"][arm]["heldout"]["budget_balanced_transfers"]["aggregate_surplus_delta"],
            "heldout_direct_ir": data["arms"][arm]["heldout"]["direct_individual_rationality"],
            "heldout_transfer_feasible": data["arms"][arm]["heldout"]["budget_balanced_transfers"]["feasible"],
            "heldout_nash_stable": data["arms"][arm]["heldout"]["unilateral_defection"]["nash_stable"],
            "heldout_defectors": data["arms"][arm]["heldout"]["unilateral_defection"]["profitable_defectors"],
        }
        for arm in ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")
    }
    print(json.dumps({"overall_recommendation": data["overall_recommendation"], "arms": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
