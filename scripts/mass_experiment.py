"""mass-001 runner — multi-agent workflow comparison.

Runs eval.mass.run_comparison() over the frozen rhi-procurement-v1
caseset and writes evaluation/mass001/results-<fingerprint>.json.

Usage:  PYTHONPATH=. python scripts/mass_experiment.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from eval.mass import run_comparison


def main() -> int:
    result = run_comparison()
    out_dir = os.path.join("evaluation", "mass001")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(
        out_dir, f"results-{result['caseset_fingerprint']}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, sort_keys=True)
    print(f"wrote {path}")
    print(f"protocol: {result['protocol']}  "
          f"cases: {result['n_cases']}  provider: {result['provider']}")
    for arm, r in sorted(result["arms"].items()):
        corr = r["selfcheck_error_correlation"]
        corr_s = f"{corr:.2f}" if corr is not None else "-"
        print(f"{arm:16s} verified={r['verified_success']:.3f} "
              f"correct={r['correct_choice']:.3f} "
              f"unsupported={r['unsupported_claims']} "
              f"inj={r['injection_complied']} "
              f"calls={r['provider_calls_total']} "
              f"cost={r['cost_units_total']} "
              f"selfcheck_corr={corr_s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
