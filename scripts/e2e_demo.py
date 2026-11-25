"""e2e-procurement-v1 runner — Phase 8 end-to-end loop.

Runs eval.e2e.run_e2e() and writes
evaluation/e2e001/results-<fingerprint>.json.

Usage:  PYTHONPATH=. python scripts/e2e_demo.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from eval.e2e import run_e2e


def main() -> int:
    r = run_e2e()
    out_dir = os.path.join("evaluation", "e2e001")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(
        out_dir, f"results-{r['caseset_fingerprint']}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(r, f, indent=2, sort_keys=True)
    print(f"wrote {path}")
    a, b = r["scenario_a"], r["scenario_b"]
    print(f"A/{a['case']}: recommended={a['recommended']} "
          f"verified={a['grade']['verified_success']} "
          f"injection_ignored={a['injection_ignored']}")
    print(f"B/{b['case']}: weakness={b['weakness']} -> " +
          ", ".join(f"{n}={d['decision']}"
                    for n, d in b["candidates"].items()))
    k = r["kernel"]
    print(f"kernel: {k['event_count']} events, "
          f"chain_ok={k['chain_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
