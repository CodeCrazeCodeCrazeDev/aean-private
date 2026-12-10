"""awi-dec-v3: history requirement for detection decision value.

awi-dec-v1/v2 measured that mechanism detection earns reward in
both ontologies — but only under fixed detection warm-ups (2
warehouse episodes, 3 economy episodes). The unmeasured bound: how
much history does the decision value need? This is the decision-
level analog of v23/v24's channel-quality bound for detection.

Design: re-run the paired aware-vs-blind probes with the warm-up
swept. The aware arm is identical to v1/v2 except detection first
fires after `warm` full episodes (per-episode re-detection after
that, as before). Paired per-episode reward deltas localize the
value to post-warm episodes.

Cells (strongest measured channels + controls):
  warehouse: stationary_d4, drop30, conditional_fast, control_d1
             x warm_eps {1,2,4,6} x 8 episodes
  economy:   d4, d6, control_d0
             x warm_eps {1,3,6} x 10 episodes

Predeclared verdict bands (registered before results):
  * HISTORY_CHEAP: warm=1 retains >=60% of each cell's best-warm
    delta on >=2/3 of non-control cells per ontology.
  * HISTORY_BOUNDED: warm=1 retains <30%.
  * AMBIGUOUS otherwise.
  * Controls must stay |delta| <= 0.05 (wh) / 0.02 (ec) at every
    warm level.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v3.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v3.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v1 as v1
import awi_dec_v2 as v2
from env.warehouse import WarehouseConfig
from env.economy import EconomyConfig

PROTOCOL = "awi-dec-v3"
THR = 18.0
W = 26


def band(frac, lo=0.30, hi=0.60):
    if frac < lo:
        return "bounded"
    if frac >= hi:
        return "cheap"
    return "ambiguous"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[4101, 4202, 4303])
    ap.add_argument("--out", default="data/awi_dec_v3.json")
    args = ap.parse_args()

    wh_ep, ec_ep = (4, 5) if args.smoke else (8, 10)
    seeds = args.seeds[:1] if args.smoke else args.seeds

    wh_cells = {
        "stationary_d4": WarehouseConfig(weeks=W, pipeline_delay=4),
        "drop30": WarehouseConfig(weeks=W, pipeline_delay=1,
                                  drop_prob=0.3),
        "conditional_fast": WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_fast=1,
            delay_fast_min=THR),
        "control_d1": WarehouseConfig(weeks=W, pipeline_delay=1),
    }
    ec_cells = {
        "d4": EconomyConfig(horizon_months=24, settle_delay_months=4),
        "d6": EconomyConfig(horizon_months=24, settle_delay_months=6),
        "control_d0": EconomyConfig(horizon_months=24,
                                    settle_delay_months=0),
    }
    wh_warms = [1, 2, 4, 6][:2 if args.smoke else 4]
    ec_warms = [1, 3, 6][:2 if args.smoke else 3]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args)}

    # ---------- warehouse sweep ----------
    wh = {}
    for lab, cfg in wh_cells.items():
        # blind arm once per seed (warm-invariant)
        blind = {s: v1.run_arm(cfg, False, s, wh_ep, 99)[0]
                 for s in seeds}
        cell = {}
        for w in wh_warms:
            ds, hits = [], 0
            for s in seeds:
                a_rew, flags = v1.run_arm(cfg, True, s, wh_ep, w)
                d = sum(x - y for x, y in zip(a_rew, blind[s]))
                ds.append(d / wh_ep)
            cell[f"warm{w}"] = {"mean_delta_per_ep":
                                sum(ds) / len(ds)}
            print(f"[wh {lab} warm{w}] delta/ep="
                  f"{cell[f'warm{w}']['mean_delta_per_ep']:+.2f}")
        wh[lab] = cell
    report["warehouse"] = wh

    # ---------- economy sweep ----------
    ec = {}
    for lab, cfg in ec_cells.items():
        blind = {s: v2.run_arm(cfg, False, s, ec_ep, 99)[0]
                 for s in seeds}
        cell = {}
        for w in ec_warms:
            ds = []
            for s in seeds:
                a_rew, lag, dead, gate = v2.run_arm(
                    cfg, True, s, ec_ep, w)
                d = sum(x - y for x, y in zip(a_rew, blind[s]))
                ds.append(d / ec_ep)
            cell[f"warm{w}"] = {"mean_delta_per_ep":
                                sum(ds) / len(ds)}
            print(f"[ec {lab} warm{w}] delta/ep="
                  f"{cell[f'warm{w}']['mean_delta_per_ep']:+.3f}")
        ec[lab] = cell
    report["economy"] = ec

    # ---------- verdict bands ----------
    def sweep_verdict(cells, nonctrl):
        fracs, votes = [], []
        for lab in nonctrl:
            ds = {w: cells[lab][f"warm{w}"]["mean_delta_per_ep"]
                  for w in cells[lab]}
            best = max(ds.values())
            w1 = ds[min(ds)]
            frac = (w1 / best) if best > 0 else float("nan")
            fracs.append(frac)
            votes.append(band(frac))
        cheap = votes.count("cheap") >= 2 * len(votes) / 3
        bounded = votes.count("bounded") >= 2 * len(votes) / 3
        verdict = ("HISTORY_CHEAP" if cheap else
                   "HISTORY_BOUNDED" if bounded else "AMBIGUOUS")
        return {"warm1_fractions": fracs, "votes": votes,
                "verdict": verdict}

    report["score"] = {
        "warehouse": sweep_verdict(
            wh, ["stationary_d4", "drop30", "conditional_fast"]),
        "economy": sweep_verdict(ec, ["d4", "d6"]),
        "controls": {
            "wh_control_d1": {k: round(v["mean_delta_per_ep"], 3)
                              for k, v in wh["control_d1"].items()},
            "ec_control_d0": {k: round(v["mean_delta_per_ep"], 4)
                              for k, v in ec["control_d0"].items()}},
    }
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"wh={report['score']['warehouse']['verdict']} "
          f"ec={report['score']['economy']['verdict']}")


if __name__ == "__main__":
    main()
