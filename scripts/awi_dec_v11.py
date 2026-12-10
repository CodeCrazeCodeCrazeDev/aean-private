"""awi-dec-v11: decision value of THRESHOLD detection — and the cost
of axis misattribution.

awi-mech-v25 showed the regime-threshold fingerprint is detectable
and axis-attributable (reputation cliff vs calendar step). This is
the decision-level probe on the same cells. The funnel here carries
TWO mechanisms: the nurture lag (pipeline_delay — handled by
classify_delivery as in awi-dec-v6) AND the regime threshold.

  blind: EWMA-paced ordering — order = EWMA(observed demand) each
         week. Under a regime jump the EWMA lags the new level for
         ~1/alpha weeks; arrivals = orders from D weeks ago, so the
         arm under-serves every hi-demand week until the estimate
         catches up.
  aware: same base + scan_demand_break on its own pooled
         cross-episode records (re-detected at each episode
         boundary). Kind-conditioned transform:
           threshold -> predict this episode's crossing week
                        w* = week + (K_hat - customers)/rate_hat;
                        overbook arrivals landing in [w*, w*+2]
                        (booked at w*-L_hat); after the jump is
                        observed, adopt the new level immediately.
           time_step -> same anticipation keyed on the fixed week
                        break (w* = break_at every episode).
           flat/ambiguous -> identical to blind.
  naive: same but a SINGLE-AXIS detector — fits the break on the
         customers axis only and always trusts it (no paired vote).
         On threshold cells it is right by construction; on
         week_step cells it anticipates a phantom crossing and
         over-books for a jump that never comes — the decision-level
         cost of skipping axis attribution.

Cells: control_flat | threshold_k40 | threshold_k60 |
threshold_noisy | threshold_weak | week_step_10 | week_step_16.
3 seeds x 8 episodes x 30 weeks, warm=2 episodes.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled aware-blind delta/ep > 0 AND > +2.0 on
    >= 3/4 threshold cells; control_flat |aware-blind| <= 2.0.
  * AXIS_ATTRIBUTION_MATTERS iff naive-aware delta/ep < -2.0 on
    >= 1/2 week_step cells (the vote pays, not just detects).
  * DECISION_VALUE_NOT_SUPPORTED otherwise.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v11.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v11.py
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import (MIN_OBS, PROMOTE_GAIN, _best_break,
                             _episodes, _flat_sse,
                             scan_demand_break)
from awi.pipeline import classify_delivery
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v11"
OVERBOOK = 2.0        # arrival overshoot while the crossing lands
ALPHA = 0.4           # blind EWMA weight
JUMP_MULT = 1.5       # observed demand > JUMP_MULT * est -> adopt


class Arm:
    def __init__(self, kind: str, cfg: FunnelConfig,
                 warm_eps: int):
        assert kind in ("blind", "aware", "naive")
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.ep = -1
        self.det = None           # BreakProposal or None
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
            self.det = scan_demand_break(self.records)
        else:  # naive: customers axis only, no vote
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
        K, w_star = None, None
        if self.kind == "aware" and self.det is not None:
            if self.det.decided == "promote":
                if self.det.kind == "threshold":
                    K = self.det.break_at
                elif self.det.kind == "time_step":
                    w_star = float(self.det.break_at)
        elif self.kind == "naive" and self.naive_K is not None:
            K = self.naive_K
        if K is not None:
            if env.customers >= K:
                o = max(o, env.demand or est)   # crossed: adopt
            elif env.week >= 1:
                rate = env.customers / env.week
                if rate > 0:
                    w_star = env.week + math.ceil(
                        (K - env.customers) / rate)
        if w_star is not None:
            lead = max(1, int(round(self.L)))
            if w_star - lead <= env.week <= w_star:
                o = max(o, OVERBOOK * est)
        # jump already observed: adopt immediately — applies to ALL
        # arms (the blind arm is a mechanism-blind but not
        # demand-blind reactive baseline; aware's edge is then
        # purely anticipation, not reaction speed)
        if self.demands and self.demands[-1] > JUMP_MULT * est:
            o = max(o, self.demands[-1])
        return max(0.0, o)

    def observe(self, rec: dict):
        self.records.append({"week": rec["week"],
                             "customers": rec["customers"],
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
    "threshold_k40":   dict(demand_threshold=40.0, demand_mu_hi=30.0),
    "threshold_k60":   dict(demand_threshold=60.0, demand_mu_hi=26.0),
    "threshold_noisy": dict(demand_threshold=40.0, demand_mu_hi=30.0,
                            demand_sd=5.0),
    "threshold_weak":  dict(demand_threshold=40.0, demand_mu_hi=18.0),
    "week_step_10":    dict(demand_step_week=10, demand_step_mu=30.0),
    "week_step_16":    dict(demand_step_week=16, demand_step_mu=28.0),
}
THRESHOLD_CELLS = ["threshold_k40", "threshold_k60",
                   "threshold_noisy", "threshold_weak"]
STEP_CELLS = ["week_step_10", "week_step_16"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[7101, 7202, 7303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v11.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [7101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    pooled_ab, pooled_na = [], []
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
            print(f"[{lab} s{seed}] aware-blind={dab:+.1f} "
                  f"naive-aware={dna:+.1f} | {a_cls} | {n_cls}")
        cell["mean_ab"] = sum(ab) / len(ab)
        cell["mean_na"] = sum(na) / len(na)
        report["cells"][lab] = cell
        if lab != "control_flat":
            pooled_ab.extend(ab)
            pooled_na.extend(na)

    mean_ab = sum(pooled_ab) / len(pooled_ab)
    thr_pos = sum(1 for lab in THRESHOLD_CELLS
                  if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    step_neg = sum(1 for lab in STEP_CELLS
                   if report["cells"][lab]["mean_na"] < -2.0)
    supported = mean_ab > 0 and thr_pos >= 3 and ctrl <= 2.0
    axis = step_neg >= 1
    verdict = ("SUPPORTED+AXIS_ATTRIBUTION_MATTERS"
               if supported and axis
               else "SUPPORTED" if supported
               else "DECISION_VALUE_NOT_SUPPORTED")
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "threshold_cells_pos": f"{thr_pos}/4",
        "control_ab": round(report["cells"]["control_flat"]
                            ["mean_ab"], 2),
        "step_cells_naive_neg": f"{step_neg}/2",
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
