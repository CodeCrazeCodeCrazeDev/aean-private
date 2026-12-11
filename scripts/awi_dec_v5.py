"""awi-dec-v5: joint engagement rule for the settle-lag channel.

awi-dec-v4 decomposed the economy channel's harm into two causes
and no static rule fixed both:

  * engagement on non-promoted detections  (d6 warm1 -0.82 ->
    +0.46 under promote-gating)
  * a static (D+floor)*burn reserve that over-conserves when the
    remaining horizon is short or the detected lag exceeds the
    months left (d4 warm3 -0.27 -> +1.65 under half-reserve)

This protocol tests the joint rule both findings point to:

  joint:  engage only on decided=="promote";
          reserve = (min(D_hat, months_left) + floor) * burn

The horizon clip is the principled graduation: receivables landing
after the episode's last month never join the ledger, so reserving
burn cover for them is pure deadweight. When months_left >= D the
rule reduces to the full reserve; the endgame degenerates to the
gate's own floor.

References: full (v2 baseline) and promote (v4's warm=1 fix).
Cells d4, d6, control_d0 x warm {1,3} x 3 seeds x 10 episodes.

Predeclared verdict (registered before results):
  * ENGAGEMENT_FIXED: joint >= -0.02/ep at warm=1 AND > 0 pooled
    at warm=3 on BOTH d4 and d6, and joint >= full at every
    (cell, warm).
  * PARTIAL: joint fixes the warm=1 harm but loses to full
    somewhere -> the residual trade-off is real, report it.
  * JOINT_REJECTED: joint fails the warm=1 bar.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v5.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v5.py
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
from awi.constructor import scan_settle_lag
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes

PROTOCOL = "awi-dec-v5"
SPEND_ACTIONS = v2.SPEND_ACTIONS


class ArmJoint(v4.ArmV4):
    """promote-gated + horizon-clipped reserve."""

    def __init__(self, cfg, warm_eps, pol_seed):
        super().__init__("joint", cfg, warm_eps, pol_seed)
        self.months_left = 0

    def _reserve(self, s) -> float:
        d = self.d_hat if getattr(self, "_promoted", False) else 0
        d_eff = min(d, self.months_left)
        return (d_eff + self.cfg.runway_floor_months) * max(s.burn, 1e-3)

    def decide(self, env):
        self.months_left = max(0, self.cfg.horizon_months
                               - env.state.month)
        return super().decide(env)


def run_arm_v5(cfg, seed, episodes, warm_eps):
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    arm = ArmJoint(cfg, warm_eps, pol_seed=seed * 31 + 7)
    axes_rng = random.Random(seed)
    totals, deaths = [], 0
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
        deaths += int(env.state.cash <= 0)
        totals.append(total)
    return totals, arm.first_lag, deaths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[4101, 4202, 4303])
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--out", default="data/awi_dec_v5.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [4101]
        args.episodes = 5

    seeds = args.seeds
    cells = {"d4": 4, "d6": 6, "control_d0": 0}
    warms = [1, 3]
    refs = ["full", "promote"]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    for lab, D in cells.items():
        cfg = EconomyConfig(horizon_months=24,
                            settle_delay_months=D)
        blind = {s: v2.run_arm(cfg, False, s, args.episodes,
                               99)[0] for s in seeds}
        cell = {}
        for w in warms:
            ds = []
            for s in seeds:
                a_rew, _, _ = run_arm_v5(cfg, s, args.episodes, w)
                ds.append(sum(x - y for x, y in
                              zip(a_rew, blind[s]))
                          / args.episodes)
            cell[f"warm{w}_joint"] = {"mean_delta_per_ep":
                                      sum(ds) / len(ds)}
            print(f"[{lab} w{w} joint] "
                  f"delta/ep={cell[f'warm{w}_joint']['mean_delta_per_ep']:+.3f}")
            # reference rules via v4's runner
            for rule in refs:
                ds = []
                for s in seeds:
                    a_rew, _, _ = v4.run_arm_v4(
                        cfg, rule, s, args.episodes, w)
                    ds.append(sum(x - y for x, y in
                                  zip(a_rew, blind[s]))
                              / args.episodes)
                cell[f"warm{w}_{rule}"] = {
                    "mean_delta_per_ep": sum(ds) / len(ds)}
                print(f"[{lab} w{w} {rule}] "
                      f"delta/ep={cell[f'warm{w}_{rule}']['mean_delta_per_ep']:+.3f}")
        report["cells"][lab] = cell

    nc = ["d4", "d6"]
    w1_ok = all(
        report["cells"][c]["warm1_joint"]["mean_delta_per_ep"]
        >= -0.02 for c in nc)
    w3_pos = all(
        report["cells"][c]["warm3_joint"]["mean_delta_per_ep"] > 0
        for c in nc)
    dominates = all(
        report["cells"][c][f"warm{w}_joint"]["mean_delta_per_ep"]
        >= report["cells"][c][f"warm{w}_full"]["mean_delta_per_ep"]
        - 1e-9
        for c in nc for w in warms)
    verdict = ("ENGAGEMENT_FIXED" if w1_ok and w3_pos and dominates
               else "PARTIAL" if w1_ok else "JOINT_REJECTED")
    report["score"] = {"verdict": verdict,
                       "control_d0": report["cells"]["control_d0"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"verdict={verdict}")


if __name__ == "__main__":
    main()
