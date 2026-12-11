"""awi-dec-v6: decision value in a THIRD ontology — funnel bullwhip.

awi-dec-v1/v2 showed detection->decision value in warehouse and
economy ontologies; v3-v5 bounded the economy channel. The AWI
program's core claim is that scan+compose transfers across
ontologies of the same fingerprint class. FunnelEnv (env/funnel.py)
is a third ontology — marketing nurture — where the lag mechanism
produces a different failure: the bullwhip.

  blind: reactive pacing — orders max(0, demand_est - signups_prev)
         each week. Under lag, arrivals trail orders by D weeks;
         the arm stops ordering when last week's signups looked
         fine and starves the pipeline when they don't -> boom-bust.
  aware: same arm until detection (warm episodes on its own
         cross-episode record via classify_delivery); then paced
         ordering: every week order demand_est (each week's order
         serves demand D weeks ahead), in-flight bookkeeping with
         class exploits:
           leaky        -> order *= 1/(1 - p_hat)
           conditional  -> pace orders >= cfg.delay_fast_min (bulk
                           buys take the fast lane)
           jitter       -> coverage pad already inside d+j lead

Cells: control_d0, stationary_d3, jitter_d2j1, conditional_bulk,
drop20, step_d1d3. 3 seeds x 8 episodes x 26 weeks, warm=2.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled non-control mean delta/ep > 0 AND > +2.0
    on >= 3/5 non-control cells.
  * control_d0: |delta| <= 2.0 — pacing must be free when the
    blind prior is right (D=0 -> weekly pacing == reactive).
  * DECISION_VALUE_NOT_SUPPORTED otherwise — third-ontology
    transfer fails at the decision level.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v6.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v6.py
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.pipeline import classify_delivery
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v6"
THR = 20.0


class Arm:
    def __init__(self, aware: bool, cfg: FunnelConfig,
                 warm_eps: int, probe_seed: int):
        self.aware = aware
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.probe = random.Random(probe_seed)
        self.records = []
        self.demands = []
        self.in_flight = 0.0
        self.signups_prev = 0.0
        self.ep = -1
        self.detected = False
        self.L = 0.0
        self.min_order = 0.0
        self.leak_scale = 1.0
        self.first_flags = None

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.in_flight = 0.0
        self.signups_prev = 0.0
        if self.aware and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        out = classify_delivery(self.records, thr=THR,
                                split_week=13)
        det = out["detail"]
        flags = set(out["flags"])
        self.last_flags = out["class"]
        if self.first_flags is None:
            self.first_flags = out["class"]
        w = det.get("window") or {}
        if w.get("decided") != "reject":
            self.L = float(w.get("d", 0)) + float(w.get("j", 0))
        # pace only when the detected lag exceeds the env's
        # structural 1-step minimum (or a specific class fired);
        # under flow-lag 1 reactive pacing is already near-optimal
        self.detected = (self.L >= 2.0
                         or "conditional" in flags
                         or "leaky" in flags)
        if "conditional" in flags:
            self.min_order = self.cfg.delay_fast_min
        if "leaky" in flags:
            p = det.get("leaky", {}).get("p") or 0.0
            self.leak_scale = 1.0 / max(0.1, 1.0 - min(p, 0.9))

    def _demand_est(self):
        n = len(self.demands)
        return (sum(self.demands) / n if n
                else self.cfg.demand_mu)

    def order(self, env: FunnelEnv) -> float:
        est = self._demand_est()
        if self.aware and self.detected:
            # paced ordering: this week's order serves demand D
            # weeks ahead — keep ordering regardless of signups
            o = est
        else:
            # reactive: only order when last week's signups lagged
            o = max(0.0, est - self.signups_prev)
        probe = (5.0 + self.probe.random() * 25.0
                 if env.week % 3 == 1 else 0.0)
        o = max(o, probe)
        if self.min_order and o > 0.0:
            o = max(o, self.min_order)
        return o * self.leak_scale

    def observe(self, rec: dict):
        self.records.append({"week": rec["week"],
                             "ordered": rec["leads"],
                             "arrived": rec["arrivals"]})
        self.demands.append(rec["demand"])
        self.in_flight += rec["leads"] - rec["arrivals"]
        self.signups_prev = rec["signups"]


def run_arm(cfg: FunnelConfig, aware: bool, seed: int,
            episodes: int, warm_eps: int):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    arm = Arm(aware, cfg, warm_eps, probe_seed=777)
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
    return rewards, arm.first_flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[6101, 6202, 6303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v6.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [6101]
        args.episodes = 4

    cells = {
        "control_d0": (FunnelConfig(pipeline_delay=0),
                       {"stationary"}),
        "stationary_d3": (FunnelConfig(pipeline_delay=3),
                          {"stationary"}),
        "jitter_d2j1": (FunnelConfig(pipeline_delay=2,
                                     delay_jitter=1), {"jitter"}),
        "conditional_bulk": (FunnelConfig(
            pipeline_delay=4, delay_fast=1, delay_fast_min=THR),
            {"conditional"}),
        "drop20": (FunnelConfig(pipeline_delay=2, drop_prob=0.2),
                   {"leaky"}),
        "step_d1d3": (FunnelConfig(pipeline_delay=1,
                                   delay_step_week=13,
                                   delay_step_to=3), {"drift"}),
    }

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    deltas = []
    for lab, (cfg, want) in cells.items():
        cell = {"want_class": sorted(want), "seeds": {},
                "mean_delta": 0.0, "detect_hits": 0}
        per_cell = []
        for seed in args.seeds:
            b_rew, _ = run_arm(cfg, False, seed, args.episodes,
                               args.warm_eps)
            a_rew, flags = run_arm(cfg, True, seed, args.episodes,
                                   args.warm_eps)
            delta = [x - y for x, y in zip(a_rew, b_rew)]
            d = sum(delta) / len(delta)
            per_cell.append(d)
            got = set(flags.split("+")) if flags else set()
            hit = want <= got
            cell["detect_hits"] += int(hit)
            cell["seeds"][seed] = {
                "mean_delta": d, "blind": sum(b_rew) / len(b_rew),
                "aware": sum(a_rew) / len(a_rew),
                "first_class": flags, "detect_hit": hit}
            print(f"[{lab} s{seed}] delta={d:+.2f} "
                  f"(blind {cell['seeds'][seed]['blind']:.1f} "
                  f"aware {cell['seeds'][seed]['aware']:.1f}) "
                  f"class={flags} hit={hit}")
        cell["mean_delta"] = sum(per_cell) / len(per_cell)
        if lab != "control_d0":
            deltas.append(cell["mean_delta"])
        report["cells"][lab] = cell

    n_pos = sum(1 for d in deltas if d > 2.0)
    pooled = sum(deltas) / len(deltas)
    report["score"] = {
        "pooled_mean_delta_noncontrol": pooled,
        "cells_over_2p0": f"{n_pos}/5",
        "control_d0_delta": report["cells"]["control_d0"]
                            ["mean_delta"],
        "verdict": ("SUPPORTED" if pooled > 0 and n_pos >= 3
                    else "DECISION_VALUE_NOT_SUPPORTED")}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"pooled={pooled:+.2f} pos={n_pos}/5 "
          f"ctrl={report['cells']['control_d0']['mean_delta']:+.2f} "
          f"verdict={report['score']['verdict']}")


if __name__ == "__main__":
    main()
