"""awi-dec-v7: transform-selection frontier (funnel ontology).

awi-dec-v6 showed the decision transform is ontology-dependent:
leak inflation was right in the warehouse (stockpiling) and
harmful in the funnel (demand ceiling — excess arrivals expire).
The open quantitative question: how much value does PICKING the
right transform carry per cell? That's the headroom any learned
or rule-based transform-selector could recover — the decision-
level version of a per-cell oracle.

Sweep: on every funnel cell, run each paced variant vs the
reactive blind arm on identical seeds:

  pace        detection-informed continuous pacing (v6 aware core)
  pace_infl   pacing + leak inflation (v6 aware, drop handling)
  pace_batch  pacing + conditional bulk-batching >=20 (v6 aware)

Cells: control_d0, stationary_d3, jitter_d2j1, conditional_bulk,
drop20, step_d1d3. 3 seeds x 8 episodes, warm=2.

Predeclared analysis (registered before results):
  * oracle_delta[cell] = max over variants of mean delta/ep
  * best_fixed = the single variant with the highest pooled
    non-control delta
  * selection_headroom = pooled(oracle - best_fixed) — the value
    a perfect per-cell transform selector adds over the best
    one-rule-fits-all transform
  * verdict: SELECTOR_MATTERS if headroom > 20/ep on pooled;
    ONE_RULE_SUFFICES if headroom < 5/ep; else MARGINAL.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v7.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v7.py
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v6 as v6
from awi.pipeline import classify_delivery
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v7"
THR = 20.0


class ArmV7(v6.Arm):
    """v6 aware arm with a selectable post-detection transform."""

    def __init__(self, transform: str, cfg, warm_eps, probe_seed):
        super().__init__(True, cfg, warm_eps, probe_seed)
        self.transform = transform

    def _detect(self):
        super()._detect()
        # transforms share the detection; differ in the exploit —
        # reset the v6 defaults first so variants stay separated
        self.min_order = (self.cfg.delay_fast_min
                          if self.transform == "pace_batch"
                          and "conditional"
                          in self.last_flags.split("+")
                          else 0.0)
        flags = set(self.last_flags.split("+"))
        self.leak_scale = (1.0 / 0.8   # p_hat=0.2 cells
                           if (self.transform == "pace_infl"
                               and "leaky" in flags) else 1.0)


def run_arm_v7(cfg, transform, seed, episodes, warm_eps):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    arm = ArmV7(transform, cfg, warm_eps, probe_seed=777)
    rewards = []
    for _ in range(episodes):
        env.reset()
        arm.new_episode()
        total = 0.0
        for _ in range(cfg.weeks):
            _, r, done, rec = env.step(arm.order(env))
            arm.observe(rec)
            total += r
            if done:
                break
        rewards.append(total)
    return rewards


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[6101, 6202, 6303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v7.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [6101]
        args.episodes = 4

    cells = {
        "control_d0": FunnelConfig(pipeline_delay=0),
        "stationary_d3": FunnelConfig(pipeline_delay=3),
        "jitter_d2j1": FunnelConfig(pipeline_delay=2,
                                    delay_jitter=1),
        "conditional_bulk": FunnelConfig(
            pipeline_delay=4, delay_fast=1, delay_fast_min=THR),
        "drop20": FunnelConfig(pipeline_delay=2, drop_prob=0.2),
        "step_d1d3": FunnelConfig(pipeline_delay=1,
                                  delay_step_week=13,
                                  delay_step_to=3),
    }
    variants = ["pace", "pace_infl", "pace_batch"]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    for lab, cfg in cells.items():
        blind = {s: v6.run_arm(cfg, False, s, args.episodes,
                               args.warm_eps)[0] for s in args.seeds}
        cell = {}
        for var in variants:
            ds = []
            for s in args.seeds:
                a_rew = run_arm_v7(cfg, var, s, args.episodes,
                                   args.warm_eps)
                ds.append(sum(x - y for x, y in
                              zip(a_rew, blind[s]))
                          / args.episodes)
            cell[var] = {"mean_delta_per_ep":
                         sum(ds) / len(ds)}
            print(f"[{lab} {var}] "
                  f"delta/ep={cell[var]['mean_delta_per_ep']:+.2f}")
        oracle = max(cell[v]["mean_delta_per_ep"] for v in variants)
        cell["oracle"] = {"variant": max(
            variants, key=lambda v: cell[v]["mean_delta_per_ep"]),
            "delta_per_ep": oracle}
        report["cells"][lab] = cell

    nc = [lab for lab in cells if lab != "control_d0"]
    pooled = {v: sum(report["cells"][c][v]["mean_delta_per_ep"]
                     for c in nc) / len(nc) for v in variants}
    best_fixed = max(pooled, key=pooled.get)
    oracle_pooled = sum(report["cells"][c]["oracle"]
                        ["delta_per_ep"] for c in nc) / len(nc)
    headroom = oracle_pooled - pooled[best_fixed]
    verdict = ("SELECTOR_MATTERS" if headroom > 20 else
               "ONE_RULE_SUFFICES" if headroom < 5 else "MARGINAL")
    report["score"] = {"verdict": verdict,
                       "pooled_by_variant": pooled,
                       "best_fixed": best_fixed,
                       "oracle_pooled": oracle_pooled,
                       "selection_headroom_per_ep": headroom,
                       "control_d0": report["cells"]["control_d0"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"best_fixed={best_fixed} oracle={oracle_pooled:+.1f} "
          f"headroom={headroom:+.1f} verdict={verdict}")


if __name__ == "__main__":
    main()
