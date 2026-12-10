"""awi-dec-v12: axis attribution where it can BIND — exposure
threshold.

awi-dec-v11 found AXIS_ATTRIBUTION_FREE on the customers axis: the
paced policy pins customers ~ mu*week, so a misattributed break is
a correct week proxy for free. The exposure axis (cumulative leads
ordered) breaks the coupling — its crossing week is
policy-controlled: spending pulls the jump earlier. A
customers-axis-only naive detector now genuinely mistimes the
crossing (its proxy position varies with spend), while the
three-axis scan_demand_break3 attributes it.

  blind: EWMA-paced + spike-adopt (same strong baseline as v11).
  aware: scan_demand_break3 on its own pooled cross-episode
         records, kind-conditioned:
           threshold -> crossing week predicted from customers
                        growth (v11 transform).
           exposure  -> crossing week predicted from OWN spend
                        rate: w* = week + (K_exp - exposure) /
                        (exposure/week); overbook arrivals landing
                        [w*, w*+2]. Overbooking accelerates
                        exposure -> pulls w* closer -> the
                        transform accelerates the crossing itself
                        (awareness-from-spend is endogenous).
           time_step -> calendar anticipation at the fixed week.
           flat/ambiguous -> identical to blind.
  naive: customers-axis-only break fit (no axis test); always
         treated as a customers threshold. On exposure cells its
         proxy mistimes with spend rate -> overbook waste.

Cells: control_flat | exposure_k150 | exposure_k250 |
exposure_noisy | exposure_weak | threshold_k40 | week_step_10.
3 seeds x 8 episodes x 30 weeks, warm=2.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled aware-blind delta/ep > 0 AND > +2.0 on
    >= 3/4 scored threshold cells (exposure_k150, exposure_noisy,
    exposure_weak, threshold_k40; exposure_k250 reported but
    excluded — detection legitimately defers on late crossings)
    AND |control_flat| <= 2.0.
  * AXIS_ATTRIBUTION_MATTERS iff naive-aware delta/ep < -2.0 on
    >= 2/3 exposure cells {k150, noisy, weak}.
  * DECISION_VALUE_NOT_SUPPORTED otherwise.

Usage:
  PYTHONPATH=. python scripts/awi_dec_v12.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v12.py
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import (MIN_OBS, PROMOTE_GAIN, _best_break,
                             _episodes, _flat_sse,
                             scan_demand_break3)
from awi.pipeline import classify_delivery
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v12"
OVERBOOK = 2.0
ALPHA = 0.4
JUMP_MULT = 1.5


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ("blind", "aware", "naive")
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.ep = -1
        self.det = None
        self.naive_K = None
        self.L = 0.0
        self.last_class = None

    def new_episode(self):
        self.ep += 1
        self.demands = []
        if self.kind != "blind" and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        if self.kind == "aware":
            self.det = scan_demand_break3(self.records)
        else:
            eps = _episodes(self.records)
            xs, ys = [], []
            for ep in eps:
                for r in ep:
                    xs.append(r["customers"])
                    ys.append(r["demand"])
            flat = _flat_sse(ys)
            b, sse = _best_break(xs, ys, MIN_OBS)
            if flat > 0 and 1.0 - sse / flat >= PROMOTE_GAIN:
                self.naive_K = b
        out = classify_delivery(self.records, thr=20.0,
                                split_week=15)
        w = (out["detail"].get("window") or {})
        if w.get("decided") != "reject":
            self.L = float(w.get("d", 0)) + float(w.get("j", 0))
        self.last_class = (
            (self.det.kind if self.kind == "aware" and self.det
             else ("threshold" if self.naive_K else "flat"))
            + "+" + (out["class"] or "lag-none"))

    def _est(self):
        n = len(self.demands)
        if n == 0:
            return self.cfg.demand_mu
        ew = self.demands[0]
        for d in self.demands[1:]:
            ew = ALPHA * d + (1 - ALPHA) * ew
        return ew

    def order(self, env: FunnelEnv) -> float:
        est = self._est()
        o = est
        cust_K = exp_K = w_star = None
        if self.kind == "aware" and self.det is not None \
                and self.det.decided == "promote":
            if self.det.kind == "threshold":
                cust_K = self.det.break_at
            elif self.det.kind == "exposure":
                exp_K = self.det.break_at
            elif self.det.kind == "time_step":
                w_star = float(self.det.break_at)
        elif self.kind == "naive" and self.naive_K is not None:
            cust_K = self.naive_K
        if cust_K is not None and env.week >= 1:
            if env.customers >= cust_K:
                o = max(o, env.demand or est)
            else:
                rate = env.customers / env.week
                if rate > 0:
                    w_star = env.week + math.ceil(
                        (cust_K - env.customers) / rate)
        if exp_K is not None and env.week >= 1:
            if env.exposure >= exp_K:
                o = max(o, env.demand or est)
            else:
                rate = env.exposure / env.week
                if rate > 0:
                    w_star = env.week + math.ceil(
                        (exp_K - env.exposure) / rate)
        if w_star is not None:
            lead = max(1, int(round(self.L)))
            if w_star - lead <= env.week <= w_star + 2:
                o = max(o, OVERBOOK * est)
        if self.demands and self.demands[-1] > JUMP_MULT * est:
            o = max(o, self.demands[-1])
        return max(0.0, o)

    def observe(self, rec):
        self.records.append({"week": rec["week"],
                             "customers": rec["customers"],
                             "exposure": rec["exposure"],
                             "leads": rec["leads"],
                             "demand": rec["demand"],
                             "ordered": rec["leads"],
                             "arrived": rec["arrivals"]})
        self.demands.append(rec["demand"])


def run_arm(cfg, kind, seed, episodes, warm_eps):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    arm = Arm(kind, cfg, warm_eps)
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
    return rewards, arm.last_class


CELLS = {
    "control_flat":    {},
    "exposure_k150":   dict(exposure_threshold=150.0,
                            exposure_mu_hi=30.0),
    "exposure_k250":   dict(exposure_threshold=250.0,
                            exposure_mu_hi=28.0),
    "exposure_noisy":  dict(exposure_threshold=150.0,
                            exposure_mu_hi=30.0, demand_sd=5.0),
    "exposure_weak":   dict(exposure_threshold=150.0,
                            exposure_mu_hi=18.0),
    "threshold_k40":   dict(demand_threshold=40.0,
                            demand_mu_hi=30.0),
    "week_step_10":    dict(demand_step_week=10,
                            demand_step_mu=30.0),
}
SCORED_CELLS = ["exposure_k150", "exposure_noisy", "exposure_weak",
                "threshold_k40"]
EXPOSURE_CELLS = ["exposure_k150", "exposure_noisy",
                  "exposure_weak"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[8101, 8202, 8303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v12.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [8101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    pooled_ab = []
    for lab, over in CELLS.items():
        cfg = FunnelConfig(weeks=args.weeks, **{**{
            "demand_mu": 12.0, "demand_sd": 2.0, "pipeline_delay": 2,
            "lead_cost": 2.0, "signup_value": 6.0,
            "start_cash": 400.0}, **over})
        cell = {"seeds": {}, "mean_ab": 0.0, "mean_na": 0.0}
        ab, na = [], []
        for seed in args.seeds:
            b_rew, _ = run_arm(cfg, "blind", seed, args.episodes,
                               args.warm_eps)
            a_rew, a_cls = run_arm(cfg, "aware", seed,
                                   args.episodes, args.warm_eps)
            n_rew, n_cls = run_arm(cfg, "naive", seed,
                                   args.episodes, args.warm_eps)
            dab = sum(x - y for x, y in zip(a_rew, b_rew)) \
                / len(a_rew)
            dna = sum(x - y for x, y in zip(n_rew, a_rew)) \
                / len(a_rew)
            ab.append(dab)
            na.append(dna)
            cell["seeds"][seed] = {
                "aware-blind": round(dab, 2),
                "naive-aware": round(dna, 2),
                "aware_class": a_cls, "naive_class": n_cls}
            print(f"[{lab} s{seed}] a-b={dab:+.1f} "
                  f"n-a={dna:+.1f} | {a_cls} | {n_cls}",
                  flush=True)
        cell["mean_ab"] = sum(ab) / len(ab)
        cell["mean_na"] = sum(na) / len(na)
        report["cells"][lab] = cell
        if lab != "control_flat":
            pooled_ab.extend(ab)

    mean_ab = sum(pooled_ab) / len(pooled_ab)
    thr_pos = sum(1 for lab in SCORED_CELLS
                  if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    exp_neg = sum(1 for lab in EXPOSURE_CELLS
                  if report["cells"][lab]["mean_na"] < -2.0)
    supported = mean_ab > 0 and thr_pos >= 3 and ctrl <= 2.0
    axis = exp_neg >= 2
    verdict = ("SUPPORTED+AXIS_ATTRIBUTION_MATTERS"
               if supported and axis
               else "SUPPORTED" if supported
               else "DECISION_VALUE_NOT_SUPPORTED")
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "scored_cells_pos": f"{thr_pos}/4",
        "control_ab": round(report["cells"]["control_flat"]
                            ["mean_ab"], 2),
        "exposure_cells_naive_neg": f"{exp_neg}/3",
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
