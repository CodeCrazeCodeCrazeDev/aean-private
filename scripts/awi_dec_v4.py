"""awi-dec-v4: engagement-rule ablation for settle-lag decisions.

awi-dec-v3 found the economy channel's failure mode: premature
detection HARMS (d6 warm=1 delta/ep = -0.82). Two candidate causes
with different fixes:

  * wrong detection  -> gate engagement on decided=="promote"
  * right detection, wrong transform -> the full (D+floor)*burn
    reserve freezes growth spending early; graduated or
    cash-headroom rules should recover value

This protocol ablates the engagement rule on the same paired
harness. Four aware variants, identical detection input
(scan_settle_lag on accumulated transitions, per-episode
re-detection):

  full      v2 baseline: reserve = (D_hat + floor) * burn
  promote   engage only when scan decided "promote" (else D=0)
  half      reserve = (D_hat/2 + floor) * burn
  cashfrac  reserve = min((D_hat + floor)*burn, 0.5 * cash)

Cells d4, d6 x warm_eps {1, 3} x 3 seeds x 10 episodes vs the v2
blind arm. control_d0 sanity: every variant must stay ~0.

Predeclared verdict (registered before results):
  * ENGAGEMENT_FIXED: some variant is >= -0.02/ep at warm=1 AND
    > 0 pooled at warm=3 on BOTH d4 and d6.
  * DETECTION_WRONGLY_PROMOTES: "promote" alone removes the warm=1
    harm but no rule restores positive value -> the channel needs
    more evidence than the detector can give.
  * RESERVE_REJECTED: no variant reaches non-negative warm=1 ->
    the reserve transform itself is wrong for this channel.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v4.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v4.py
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
from awi.constructor import scan_settle_lag
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder

PROTOCOL = "awi-dec-v4"
SPEND_ACTIONS = v2.SPEND_ACTIONS
PROPOSE_SPEND = v2.PROPOSE_SPEND


class ArmV4(v2.Arm):
    """v2 aware arm with a selectable reserve-engagement rule."""

    def __init__(self, rule: str, cfg, warm_eps, pol_seed):
        super().__init__(True, cfg, warm_eps, pol_seed)
        self.rule = rule
        self.engaged = False

    def _detect(self):
        prop = scan_settle_lag(self.records)
        if self.first_lag is None:
            self.first_lag = prop.lag if prop.decided != "reject" else 0
        if prop.decided != "reject":
            self.d_hat = prop.lag
        # engagement state for the "promote" rule
        self._promoted = prop.decided == "promote" and prop.lag > 0

    def _reserve(self, s) -> float:
        floor = self.cfg.runway_floor_months
        burn = max(s.burn, 1e-3)
        if self.rule == "full":
            return (self.d_hat + floor) * burn
        if self.rule == "promote":
            d = self.d_hat if getattr(self, "_promoted", False) else 0
            return (d + floor) * burn
        if self.rule == "half":
            return (self.d_hat / 2.0 + floor) * burn
        if self.rule == "cashfrac":
            return min((self.d_hat + floor) * burn, 0.5 * s.cash)
        raise ValueError(self.rule)


def run_arm_v4(cfg, rule, seed, episodes, warm_eps):
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    arm = ArmV4(rule, cfg, warm_eps, pol_seed=seed * 31 + 7)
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
    ap.add_argument("--out", default="data/awi_dec_v4.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [4101]
        args.episodes = 5

    seeds = args.seeds
    cells = {"d4": 4, "d6": 6, "control_d0": 0}
    warms = [1, 3]
    rules = ["full", "promote", "half", "cashfrac"]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args),
              "cells": {}}
    for lab, D in cells.items():
        cfg = EconomyConfig(horizon_months=24,
                            settle_delay_months=D)
        blind = {s: v2.run_arm(cfg, False, s, args.episodes,
                               99)[0] for s in seeds}
        cell = {}
        for w in warms:
            for rule in rules:
                ds = []
                for s in seeds:
                    a_rew, lag, dead = run_arm_v4(
                        cfg, rule, s, args.episodes, w)
                    ds.append(sum(x - y for x, y in
                                  zip(a_rew, blind[s]))
                              / args.episodes)
                key = f"warm{w}_{rule}"
                cell[key] = {"mean_delta_per_ep":
                             sum(ds) / len(ds)}
                print(f"[{lab} w{w} {rule}] "
                      f"delta/ep={cell[key]['mean_delta_per_ep']:+.3f}")
        report["cells"][lab] = cell

    # verdict
    nc = ["d4", "d6"]
    fixed = all(
        report["cells"][c][f"warm1_{r}"]["mean_delta_per_ep"] >= -0.02
        and report["cells"][c][f"warm3_{r}"]["mean_delta_per_ep"] > 0
        for c in nc for r in rules)
    promote_kills_harm = all(
        report["cells"][c]["warm1_promote"]["mean_delta_per_ep"]
        >= -0.02 for c in nc)
    any_nonneg_w1 = any(
        all(report["cells"][c][f"warm1_{r}"]["mean_delta_per_ep"]
            >= -0.02 for c in nc)
        for r in rules)
    verdict = ("ENGAGEMENT_FIXED" if fixed else
               "DETECTION_WRONGLY_PROMOTES" if promote_kills_harm
               else "RESERVE_REJECTED" if not any_nonneg_w1
               else "MIXED")
    report["score"] = {"verdict": verdict,
                       "control_d0": report["cells"]["control_d0"]}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"verdict={verdict}")


if __name__ == "__main__":
    main()
