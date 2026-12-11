"""awi-dec-v1: decision value of mechanism detection.

The awi-mech arc (v2-v24) measured *detection* — classify_delivery
recovers the mechanism class of the hidden pipeline. This protocol
asks the question detection was FOR: does using the detected class
in the ordering policy earn more reward than a mechanism-blind
policy on identical worlds?

Design — paired arms on bitwise-identical RNG streams:

  * BLIND: base-stock with nominal lead L=1 plus the probe overlay
    (variable order every 3rd week) — a detector-blind operator.
  * AWARE: identical policy, but after `warm` full episodes it runs
    classify_delivery + the lag scans on its own accumulated record
    and adapts:

      - effective lead L = detected lag + detected jitter support
      - "conditional" -> orders batched to >= cfg.delay_fast_min so
        every booked order takes the fast lane
      - "leaky" -> orders scaled by 1/(1 - p_hat) to cover dropped
        units
      - re-detection after every episode lets drift cells update L

    The aware arm's records span episodes (a new week-0 starts a new
    flow pair for the scans, exactly as collect_warehouse_records
    pools them).

Metric: mean paired episode reward delta (aware - blind) per cell.
Secondary: first-detection flags vs expected class.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled mean delta > 0 AND delta > +0.5 mean reward
    per episode on >= 5/8 cells.
  * control_d1 (nominal prior already correct): |delta| <= 0.75 —
    adaptation must be near-free when the prior is right.
  * If pooled mean delta <= 0 or aware loses on >= half the cells:
    DECISION_VALUE_NOT_SUPPORTED at this policy class — reported,
    not hidden.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v1.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v1.py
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
from env.warehouse import WarehouseConfig, WarehouseEnv

PROTOCOL = "awi-dec-v1"
W, THR = 26, 18.0


class Policy:
    """Base-stock policy; aware arm re-parameterizes from its own
    accumulated record after `warm` episodes."""

    def __init__(self, aware: bool, cfg: WarehouseConfig,
                 warm_eps: int, probe_seed: int):
        self.aware = aware
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.probe = random.Random(probe_seed)
        self.records = []          # cross-episode flow record
        self.demands = []          # this-episode demand history
        self.in_flight = 0.0
        self.ep = -1
        self.L = 1.0               # nominal lead belief
        self.z = 1.5
        self.min_order = 0.0
        self.leak_scale = 1.0
        self.first_flags = None
        self.detections = []

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.in_flight = 0.0
        if self.aware and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        out = classify_delivery(self.records, thr=THR,
                                split_week=13)
        det = out["detail"]
        flags = set(out["flags"])
        if self.first_flags is None:
            self.first_flags = out["class"]
        self.detections.append(out["class"])
        w = det.get("window") or {}
        if w.get("decided") != "reject":
            self.L = float(w.get("d", 1)) + float(w.get("j", 0))
        if "conditional" in flags:
            self.min_order = self.cfg.delay_fast_min
        if "latent" in flags:
            lanes = det.get("lanes", {}).get("lanes") or []
            try:
                self.L = max(self.L, float(max(lanes)))
            except (TypeError, ValueError):
                pass
        if "leaky" in flags:
            p = det.get("leaky", {}).get("p") or 0.0
            self.leak_scale = 1.0 / max(0.1, 1.0 - min(p, 0.9))

    def order(self, env: WarehouseEnv) -> float:
        n = len(self.demands)
        mu = sum(self.demands) / n if n else self.cfg.demand_mu
        if n > 1:
            var = sum((d - mu) ** 2 for d in self.demands) / (n - 1)
            sd = math.sqrt(var)
        else:
            sd = self.cfg.demand_sd
        lead = self.L + 1.0
        target = mu * lead + self.z * sd * math.sqrt(lead)
        base = max(0.0, target - env.on_hand - self.in_flight)
        probe = (5.0 + self.probe.random() * 25.0
                 if env.week % 3 == 1 else 0.0)
        o = max(base, probe)
        if self.min_order and o > 0.0:
            o = max(o, self.min_order)
        return o * self.leak_scale

    def observe(self, rec: dict):
        self.records.append({"week": rec["week"],
                             "ordered": rec["ordered"],
                             "arrived": rec["arrived"]})
        self.demands.append(rec["demand"])
        self.in_flight += rec["ordered"] - rec["arrived"]


def run_arm(cfg: WarehouseConfig, aware: bool, seed: int,
            episodes: int, warm_eps: int):
    env = WarehouseEnv(cfg)
    env.rng.seed(seed)
    pol = Policy(aware, cfg, warm_eps, probe_seed=777)
    rewards = []
    for _ in range(episodes):
        env.reset()
        pol.new_episode()
        total = 0.0
        for _ in range(cfg.weeks):
            _, r, done, rec = env.step(pol.order(env))
            pol.observe(rec)
            total += r
            if done:
                break
        rewards.append(total)
    return rewards, pol.first_flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[5101, 5202, 5303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v1.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [5101]
        args.episodes = 4

    cells = {
        # control: nominal prior (L=1) already right
        "control_d1": (WarehouseConfig(weeks=W, pipeline_delay=1),
                       {"stationary"}),
        "stationary_d4": (WarehouseConfig(weeks=W, pipeline_delay=4),
                          {"stationary"}),
        "jitter_d1j2": (WarehouseConfig(weeks=W, pipeline_delay=1,
                                       delay_jitter=2), {"jitter"}),
        "conditional_fast": (WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_fast=1,
            delay_fast_min=THR), {"conditional"}),
        "latent_04": (WarehouseConfig(weeks=W, pipeline_delay=2,
                                     delay_lane_options=(0, 4)),
                      {"latent"}),
        "step_d1d4": (WarehouseConfig(weeks=W, pipeline_delay=1,
                                     delay_step_week=13,
                                     delay_step_to=4), {"drift"}),
        "drop30": (WarehouseConfig(weeks=W, pipeline_delay=1,
                                  drop_prob=0.3), {"leaky"}),
        "compound_stepjit": (WarehouseConfig(
            weeks=W, pipeline_delay=1, delay_step_week=13,
            delay_step_to=4, delay_jitter=1), {"drift"}),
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
            delta = [a - b for a, b in zip(a_rew, b_rew)]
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
        deltas.append(cell["mean_delta"])
        report["cells"][lab] = cell

    n_pos = sum(1 for c in report["cells"].values()
                if c["mean_delta"] > 0.5)
    pooled = sum(deltas) / len(deltas)
    report["score"] = {
        "pooled_mean_delta": pooled,
        "cells_over_0p5": n_pos,
        "control_d1_delta": report["cells"]["control_d1"]
                            ["mean_delta"],
        "verdict": ("SUPPORTED" if pooled > 0 and n_pos >= 5
                    else "DECISION_VALUE_NOT_SUPPORTED")}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"pooled={pooled:+.2f} cells>0.5={n_pos}/8 "
          f"verdict={report['score']['verdict']}")


if __name__ == "__main__":
    main()
