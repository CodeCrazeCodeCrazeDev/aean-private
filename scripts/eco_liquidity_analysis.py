"""CLI runner and verifier for eco-liquidity-v1 (C18 / Domain D-VII)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval.eco_liquidity import (
    run_eco_liquidity_analysis,
    verify_liquidity_results,
)

DEFAULT_OUTPUT = Path("evaluation/eco_liquidity_v1/results.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="eco-liquidity-v1 forecasting & capital allocation")
    parser.add_argument("command", choices=("run", "verify", "show"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    if args.command == "run":
        report = run_eco_liquidity_analysis(output_path=args.output)
        ok, errs = verify_liquidity_results(report)
        print(json.dumps({"valid": ok, "errors": errs, "selected_allocator": report["selected_allocator"]}, indent=2))
        return 0 if ok else 1

    if not args.output.exists():
        print(json.dumps({"valid": False, "errors": [f"missing {args.output}"]}, indent=2))
        return 1

    data = json.loads(args.output.read_text(encoding="utf-8"))
    if args.command == "verify":
        ok, errs = verify_liquidity_results(data)
        print(json.dumps({"valid": ok, "errors": errs}, indent=2))
        return 0 if ok else 1

    summary = {
        arm: {
            "no_reserve_worst": data["arms"][arm]["policies"]["no_reserve"]["worst_case_bottleneck_headroom"],
            "uniform_worst": data["arms"][arm]["policies"]["uniform_allocation"]["worst_case_bottleneck_headroom"],
            "risk_weighted_worst": data["arms"][arm]["policies"]["risk_weighted_allocation"]["worst_case_bottleneck_headroom"],
            "gain_vs_uniform": data["arms"][arm]["risk_weighted_worst_headroom_gain_vs_uniform"],
            "risk_allocations": data["arms"][arm]["policies"]["risk_weighted_allocation"]["allocations"],
        }
        for arm in ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")
    }
    print(json.dumps({"selected_allocator": data["selected_allocator"], "arms": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
