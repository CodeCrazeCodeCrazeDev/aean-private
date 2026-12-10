"""awi-dec-v10: does the mechanism CLASS carry decision value?

awi-dec-v1..v9 attribute decision value to "detection" — but every
aware arm consumed BOTH of classify_delivery's outputs: the lag
estimate (window d+j) AND the class flags (conditional/leaky/...).
The honest counterfactual the arc never ran: a blind arm with plain
lag bookkeeping — raw argmin residual matching, no promotion gate,
no class flags — would get the lead correction without ever
identifying a mechanism CLASS.

Three arms on the v1 warehouse harness, bitwise-paired:

  blind    nominal L=1 base-stock + probe overlay (v1 blind)
  aware    v1 aware: classify_delivery -> L + flag exploits
  lagonly  same arm but consumes ONLY the relaxed scan's argmin
           (d*, j_hat) for its lead — no promotion gate, no class
           flags, no conditional/leaky exploits

If lagonly captures ~all of aware's pooled delta, the arc's value
is bookkeeping (parameter estimation), not class identification —
the program's framing overclaims. If the class-conditional exploits
(conditional batching, leak inflation, jitter pad) carry the gap,
the class labels are load-bearing.

Predeclared verdict (registered before results):
  * CLASS_LABELS_MARGINAL: lagonly >= 0.8 * aware pooled delta
  * CLASS_LABELS_LOAD_BEARING: lagonly <= 0.5 * aware pooled delta
  * PARTIAL otherwise.

Cells: the v1 eight (control_d1, stationary_d4, jitter_d1j2,
conditional_fast, latent_04, step_d1d4, drop30, compound_stepjit).
3 seeds x 8 episodes, warm=2.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v10.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v10.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v1 as v1
from awi.pipeline import scan_delivery_lag_relaxed
from env.warehouse import WarehouseConfig, WarehouseEnv

PROTOCOL = "awi-dec-v10"
THR = 18.0
W = 26


class ArmLagOnly(v1.Policy):
    """v1 aware arm minus the class machinery: lead estimate from
    the relaxed scan's argmin only — no promotion gate, no flags,
    no conditional/leaky exploits."""

    def __init__(self, cfg, warm_eps, probe_seed):
        super().__init__(True, cfg, warm_eps, probe_seed)

    def _detect(self):
        prop, j_hat = scan_delivery_lag_relaxed(self.records)
        self.L = float(prop.lag) + float(j_hat)


def run_lagonly(cfg, seed, episodes, warm_eps):
    env = WarehouseEnv(cfg)
    env.rng.seed(seed)
    arm = ArmLagOnly(cfg, warm_eps, probe_seed=777)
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
                    default=[4101, 4202, 4303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v10.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [4101]
        args.episodes = 4

    cells = {
        "control_d1": WarehouseConfig(weeks=W, pipeline_delay=1),
        "stationary_d4": WarehouseConfig(weeks=W, pipeline_delay=4),
        "jitter_d1j2": WarehouseConfig(weeks=W, pipeline_delay=1,
                                      delay_jitter=2),
        "conditional_fast": WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_fast=1,
            delay_fast_min=THR),
        "latent_04": WarehouseConfig(weeks=W, pipeline_delay=2,
                                     delay_lane_options=(0, 4)),
        "step_d1d4": WarehouseConfig(weeks=W, pipeline_delay=1,
                                     delay_step_week=13,
                                     delay_step_to=4),
        "drop30": WarehouseConfig(weeks=W, pipeline_delay=1,
                                  drop_prob=0.3),
        "compound_stepjit": WarehouseConfig(
            weeks=W, pipeline_delay=1, delay_step_week=13,
            delay_step_to=4, delay_jitter=1),
    }

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    for lab, cfg in cells.items():
        cell = {"seeds": {}}
        for arm_name in ("blind", "aware", "lagonly"):
            cell[arm_name] = {}
        per_cell = {"aware": [], "lagonly": []}
        for seed in args.seeds:
            b_rew, _ = v1.run_arm(cfg, False, seed, args.episodes,
                                  args.warm_eps)
            a_rew, _ = v1.run_arm(cfg, True, seed, args.episodes,
                                  args.warm_eps)
            l_rew = run_lagonly(cfg, seed, args.episodes,
                                args.warm_eps)
            b = sum(b_rew) / len(b_rew)
            d_a = sum(x - y for x, y in zip(a_rew, b_rew)) / args.episodes
            d_l = sum(x - y for x, y in zip(l_rew, b_rew)) / args.episodes
            per_cell["aware"].append(d_a)
            per_cell["lagonly"].append(d_l)
            cell["seeds"][seed] = {"blind": b, "aware_delta": d_a,
                                   "lagonly_delta": d_l}
            print(f"[{lab} s{seed}] blind={b:.1f} "
                  f"aware={d_a:+.2f} lagonly={d_l:+.2f}")
        for arm_name in ("aware", "lagonly"):
            cell[arm_name]["mean_delta"] = (
                sum(per_cell[arm_name]) / len(per_cell[arm_name]))
        report["cells"][lab] = cell

    nc = [c for c in cells if c != "control_d1"]
    pooled_a = sum(report["cells"][c]["aware"]["mean_delta"]
                   for c in nc) / len(nc)
    pooled_l = sum(report["cells"][c]["lagonly"]["mean_delta"]
                   for c in nc) / len(nc)
    ratio = pooled_l / pooled_a if pooled_a > 0 else float("nan")
    verdict = ("CLASS_LABELS_MARGINAL" if ratio >= 0.8
               else "CLASS_LABELS_LOAD_BEARING" if ratio <= 0.5
               else "PARTIAL")
    report["score"] = {"verdict": verdict,
                       "pooled_aware": pooled_a,
                       "pooled_lagonly": pooled_l,
                       "ratio": ratio,
                       "control_d1": report["cells"]["control_d1"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"aware={pooled_a:+.2f} lagonly={pooled_l:+.2f} "
          f"ratio={ratio:.2f} verdict={verdict}")


if __name__ == "__main__":
    main()
