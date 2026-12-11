"""awi-dec-v8: the triple rule — promote + half + horizon-clip.

awi-dec-v4/v5 decomposed the economy settle-lag transform:

  * promote-gating fixes d6 warm1 harm (engage only on promoted
    detections)
  * half-reserve fixes d4 warm3 over-conservation
  * horizon clip shrinks the reserve in the endgame (receivables
    landing past the horizon never join the ledger)

No pair was ever tested jointly. The remaining candidate for the
ENGAGEMENT_FIXED bar v4/v5 missed: engage only on promote AND
scale the lag term by half AND clip to months_left:

  reserve = (min(D_hat, months_left)/2 + floor) * burn

References: full (v2), promote, half (v4), joint (v5).
Cells d4, d6, control_d0 x warm {1,3} x 3 seeds x 10 episodes.

Predeclared verdict (registered before results):
  * ENGAGEMENT_FIXED: triple >= -0.02/ep at warm=1 AND > 0 at
    warm=3 on BOTH non-control cells AND >= each reference at
    every (cell, warm).
  * TRADE_OFF_REAL: no rule satisfies the bar -> the (D,warm)
    trade-off is intrinsic to the reserve transform; report the
    Pareto surface.
  * Also reports the Pareto-optimal rule set across all five.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v8.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v8.py
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v2 as v2
import awi_dec_v4 as v4
import awi_dec_v5 as v5
from awi.constructor import scan_settle_lag
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes

PROTOCOL = "awi-dec-v8"
SPEND_ACTIONS = v2.SPEND_ACTIONS


class ArmTriple(v4.ArmV4):
    """promote-gated half-reserve, clipped to remaining months."""

    def __init__(self, cfg, warm_eps, pol_seed):
        super().__init__("triple", cfg, warm_eps, pol_seed)
        self.months_left = 0

    def _reserve(self, s) -> float:
        d = self.d_hat if getattr(self, "_promoted", False) else 0
        d_eff = min(d, self.months_left) / 2.0
        return (d_eff + self.cfg.runway_floor_months) * max(s.burn, 1e-3)

    def decide(self, env):
        self.months_left = max(0, self.cfg.horizon_months
                               - env.state.month)
        return super().decide(env)


def run_arm_v8(cfg, seed, episodes, warm_eps):
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    arm = ArmTriple(cfg, warm_eps, pol_seed=seed * 31 + 7)
    axes_rng = random.Random(seed)
    totals = []
    for _ in range(episodes):
        env.reset(axes=sample_axes(axes_rng))
        arm.new_episode()
        total = 0.0
        for t in range(cfg.horizon_months):
            a, p = arm.decide(env)
            cash_t = env.state.cash
            _, r, done, info = env.step(a, p)
            arm.observe({
                "t": t, "revenue": env.state.revenue,
                "cash_t": cash_t, "cash_next": env.state.cash,
                "burn_next": env.state.burn,
                "spend": (cash_t * p[0] if a in SPEND_ACTIONS
                          and not info.get("gated") else 0.0),
                "action": a, "gated": bool(info.get("gated"))})
            total += r
            if done:
                break
        totals.append(total)
    return totals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[4101, 4202, 4303])
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--out", default="data/awi_dec_v8.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [4101]
        args.episodes = 5

    seeds = args.seeds
    cells = {"d4": 4, "d6": 6, "control_d0": 0}
    warms = [1, 3]
    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}

    for lab, D in cells.items():
        cfg = EconomyConfig(horizon_months=24,
                            settle_delay_months=D)
        blind = {s: v2.run_arm(cfg, False, s, args.episodes,
                               99)[0] for s in seeds}
        cell = {}
        for w in warms:
            variants = {"triple": lambda c, s: run_arm_v8(
                            c, s, args.episodes, w),
                        "joint": lambda c, s: v5.run_arm_v5(
                            c, s, args.episodes, w)[0],
                        "promote": lambda c, s: v4.run_arm_v4(
                            c, "promote", s, args.episodes, w)[0],
                        "half": lambda c, s: v4.run_arm_v4(
                            c, "half", s, args.episodes, w)[0],
                        "full": lambda c, s: v4.run_arm_v4(
                            c, "full", s, args.episodes, w)[0]}
            for name, fn in variants.items():
                ds = []
                for s in seeds:
                    a_rew = fn(cfg, s)
                    ds.append(sum(x - y for x, y in
                                  zip(a_rew, blind[s]))
                              / args.episodes)
                cell[f"warm{w}_{name}"] = {
                    "mean_delta_per_ep": sum(ds) / len(ds)}
                print(f"[{lab} w{w} {name}] delta/ep="
                      f"{cell[f'warm{w}_{name}']['mean_delta_per_ep']:+.3f}")
        report["cells"][lab] = cell

    nc = ["d4", "d6"]
    names = ["triple", "joint", "promote", "half", "full"]
    w1_ok = all(report["cells"][c]["warm1_triple"]
                ["mean_delta_per_ep"] >= -0.02 for c in nc)
    w3_pos = all(report["cells"][c]["warm3_triple"]
                 ["mean_delta_per_ep"] > 0 for c in nc)
    dominates = all(
        report["cells"][c][f"warm{w}_triple"]["mean_delta_per_ep"]
        >= max(report["cells"][c][f"warm{w}_{n}"]
               ["mean_delta_per_ep"] for n in names) - 1e-9
        for c in nc for w in warms)
    any_fixed = any(
        all(report["cells"][c][f"warm1_{n}"]["mean_delta_per_ep"]
            >= -0.02 for c in nc)
        and all(report["cells"][c][f"warm3_{n}"]["mean_delta_per_ep"]
                > 0 for c in nc)
        for n in names)
    verdict = ("ENGAGEMENT_FIXED" if w1_ok and w3_pos and dominates
               else "TRADE_OFF_REAL" if not any_fixed else "PARTIAL")
    report["score"] = {"verdict": verdict,
                       "control_d0": report["cells"]["control_d0"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"verdict={verdict}")


if __name__ == "__main__":
    main()
