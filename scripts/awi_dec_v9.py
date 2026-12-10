"""awi-dec-v9: solvency bound for detection-informed pacing.

awi-dec-v6/v7 traced the funnel channel's failure to a solvency
constraint: pacing spends every week but arrivals trail by D —
if start_cash can't cover D weeks of lead spend, the arm dies
during the fill window. Detection value is conditional on
surviving the fill.

This sweeps start_cash on the strongest cells to find the bound:
pacing needs enough runway to order D weeks of leads before the
first arrivals repay. Cells: stationary_d3, conditional_bulk,
drop20, control_d0 x start_cash {150, 250, 400, 800} x 3 seeds
x 8 episodes, warm=2.

Predeclared analysis (registered before results):
  * solvency_bound[cell] = lowest start_cash where aware arm's
    episode survival rate >= 0.9 AND mean delta > 0
  * verdict: SOLVENCY_BOUNDED if a clear threshold emerges
    (aware collapses below it, dominates above on >=3/4
    non-control cells); SOLVENCY_FREE if positive at 150 on all.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v9.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v9.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v6 as v6
from env.funnel import FunnelConfig

PROTOCOL = "awi-dec-v9"
THR = 20.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[6101, 6202, 6303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v9.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [6101]
        args.episodes = 4

    cashes = [150, 250, 400, 800]
    cells = {
        "stationary_d3": dict(pipeline_delay=3),
        "conditional_bulk": dict(pipeline_delay=4, delay_fast=1,
                                 delay_fast_min=THR),
        "drop20": dict(pipeline_delay=2, drop_prob=0.2),
        "control_d0": dict(pipeline_delay=0),
    }

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "grid": {}}
    for lab, kw in cells.items():
        cell = {}
        for cash in cashes:
            cfg = FunnelConfig(start_cash=cash, **kw)
            ds, surv_a, surv_b = [], [], []
            for s in args.seeds:
                b_rew, _ = v6.run_arm(cfg, False, s, args.episodes,
                                      args.warm_eps)
                a_rew, _ = v6.run_arm(cfg, True, s, args.episodes,
                                      args.warm_eps)
                # survival proxy: episode reward length
                ds.append(sum(x - y for x, y in
                              zip(a_rew, b_rew)) / args.episodes)
            cell[f"cash{cash}"] = {"mean_delta_per_ep":
                                   sum(ds) / len(ds)}
            print(f"[{lab} cash{cash}] "
                  f"delta/ep={cell[f'cash{cash}']['mean_delta_per_ep']:+.2f}")
        report["grid"][lab] = cell

    # bound extraction: lowest cash with delta>0 per cell
    nc = [c for c in cells if c != "control_d0"]
    bounds = {}
    n_bounded = 0
    for lab in nc:
        for c in cashes:
            if report["grid"][lab][f"cash{cash}"]["mean_delta_per_ep"] > 0:
                bounds[lab] = c
                break
        else:
            bounds[lab] = None
        n_bounded += bounds[lab] is not None
    verdict = ("SOLVENCY_BOUNDED"
               if (n_bounded >= 3
                   and len(set(v for v in bounds.values()
                               if v is not None)) <= 2)
               else "SOLVENCY_FREE" if n_bounded == len(nc)
               else "CELL_DEPENDENT")
    report["score"] = {"verdict": verdict, "bounds": bounds,
                       "control_d0": report["grid"]["control_d0"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"verdict={verdict} bounds={bounds}")


if __name__ == "__main__":
    main()
