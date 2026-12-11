"""awi-dec-v17: composed arm, SECOND ontology — warehouse.

v16 measured the composed mechanism-aware arm in funnel;
v27 measured that the DETECTORS transfer to warehouse via a
field-rename adapter. The uncovered matrix cell: does the
DISPATCHER transfer — can detected parameters (P, amp, phi,
K_hat, D_hat) re-parameterize a warehouse-NATIVE transform
through the same precedence? v1-v8 already measured that the
transforms themselves do NOT transfer verbatim (each ontology
needs its own), so the aware arm here keeps the warehouse
base-stock shape (v1) and only re-parameterizes it:

  target = mu_t * h + z * sd * sqrt(h) - on_hand - in_flight

  family     | re-parameterization
  -----------|-----------------------------------------
  season     | mu_t = mu_hat*(1+amp*sin(2pi(w+h+phi)/P))
  threshold/ | crossing projected from the winning axis;
  exposure   |   when within h weeks, mu_t -> mu_hi_hat
  time_step  |   (uplift-sized, the v16 lesson)
  lag        | h = L_hat + 1 (pipeline delay correction)
  none       | prior mu/h — the blind baseline

  blind: the same base-stock policy with prior mu/h, no
  detection (v1's control arm). Shared probe orders in BOTH
  arms (identifiability rent, identical sequences for pairing).

Protocol (predeclared in RESEARCH_DECISION_LOG):
- 6 cells x 3 seeds x 8 episodes, horizon 26.
- Cells: control_flat | season_p8_a04 | thr_sales_k120 |
  thr_orders_k200 (exposure axis) | delay_d4 (lag) |
  week_step_12 (calendar confound).
Verdicts:
  COMPOSED_TRANSFER_SUPPORTED iff pooled aware-blind > 0 AND
    >=3/4 mechanism cells positive AND |control| <= 2.0.
  MISATTRIBUTION_HARM suffix if wrong-family dispatch AND
    delta < -2.0. PRUDENCE: confound cells >= -2.0 and no
    excess stockouts vs blind.
  COMPOSED_TRANSFER_NOT_SUPPORTED otherwise.
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import (scan_adstock_threshold,
                             scan_demand_break3,
                             scan_demand_season)
from awi.pipeline import classify_delivery
from env.warehouse import WarehouseConfig, WarehouseEnv

PROTOCOL = "awi-dec-v17"
THR = 20.0          # classify_delivery min-order flag threshold
HEDGE = 1.0         # multiplies sd*sqrt(h) safety term


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ("blind", "aware")
        self.kind, self.cfg, self.warm_eps = kind, cfg, warm_eps
        self.records = []          # warehouse raw records
        self.mapped = []           # adapter output for the scans
        self.demands = []
        self.in_flight = 0.0
        self.ep = -1
        self.probe = random.Random(777)
        self.L = 1.0
        self.leak_scale = 1.0
        self.min_order = 0.0
        self.family = "none"
        self.season = None         # (mu, amp, phi, P)
        self.break_det = None      # (kind, b, mu_hi_hat)
        self.last_class = "none"

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.in_flight = 0.0
        if self.kind == "aware" and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        det_season = scan_demand_season(self.mapped)
        det_ad = scan_adstock_threshold(self.mapped)
        det_br = scan_demand_break3(self.mapped)
        lag = classify_delivery(self.records, thr=THR,
                                split_week=13)
        w = lag["detail"].get("window") or {}
        if w.get("decided") != "reject":
            self.L = float(w.get("d", 1)) + float(w.get("j", 0))
        flags = set(lag["flags"])
        if "conditional" in flags:
            self.min_order = self.cfg.delay_fast_min
        if "leaky" in flags:
            p = lag["detail"].get("leaky", {}).get("p") or 0.0
            self.leak_scale = 1.0 / max(0.1, 1.0 - min(p, 0.9))
        self.family = "none"
        if (det_season.decided == "promote"
                and det_season.kind == "season"):
            ex = det_season.per_episode
            self.season = (ex["mu_hat"], ex["amp_hat"],
                           ex["phi_hat"], ex["period_star"])
            self.family = "season"
        elif (det_ad.decided == "promote"
              and det_ad.kind == "adstock"):
            # exposure-axis regime = d->1 adstock limit (v27):
            # crossing-anticipation, not maintenance
            self.family = "adstock"
            self.break_det = ("exposure",
                              det_ad.break_at,
                              det_ad.per_episode.get("mu_hi_hat"))
        elif (det_br.decided == "promote"
              and det_br.kind in ("threshold", "exposure",
                                  "time_step")):
            kind, b = det_br.kind, det_br.break_at
            ax = {"threshold": "cum_sales",
                  "exposure": "cum_ordered",
                  "time_step": "week"}[kind]
            hi = [r["demand"] for r in self.records if r[ax] > b]
            mu_hi_hat = (sum(hi) / len(hi)) if hi else None
            self.break_det = (kind, b, mu_hi_hat)
            self.family = kind
        elif self.L >= 2.0:
            self.family = "lag"
        self.last_class = (
            f"{self.family}|s:{det_season.kind} "
            f"a:{det_ad.kind} b:{det_br.kind} l:{self.L:.0f}")

    def _mu_hat(self):
        n = len(self.demands)
        if n == 0:
            return self.cfg.demand_mu
        mu = self.demands[0]
        for d in self.demands[1:]:
            mu = 0.4 * d + 0.6 * mu
        return mu

    def order(self, env: WarehouseEnv) -> float:
        h = self.L + 1.0
        mu_t = self._mu_hat()
        n = len(self.demands)
        sd = self.cfg.demand_sd
        if n > 1:
            m = sum(self.demands) / n
            sd = math.sqrt(
                sum((d - m) ** 2 for d in self.demands) / (n - 1))
        if self.family == "season" and self.season:
            mu, amp, phi, p = self.season
            # TWO measured failure modes, both in mu_t:
            # 1. point forecast at w+h under-orders the rising
            #    leg / over-orders the falling leg — leadtime
            #    demand is the integral over [w+1, w+h]
            # 2. pooled mu_hat mismatches per-episode demand_mu
            #    (reset draws U(8,22)) — use the detected SHAPE
            #    with the episode-local level
            n = len(self.demands)
            mu_loc = (sum(self.demands) / n) if n else mu
            hh = int(round(h))
            shape = sum(
                1.0 + amp * math.sin(
                    2.0 * math.pi * (env.week + i + phi) / p)
                for i in range(1, hh + 1)) / hh
            mu_t = mu_loc * shape
        elif (self.family in ("threshold", "exposure",
                              "time_step", "adstock")
              and self.break_det):
            kind, b, mu_hi_hat = self.break_det
            level = (env.cum_sales if kind == "threshold"
                     else env.cum_ordered if kind == "exposure"
                     else None)
            if level is not None and mu_hi_hat is not None:
                if level >= b:
                    mu_t = max(mu_t, mu_hi_hat)
                else:
                    rate = (level / env.week) if env.week else 0.0
                    if rate > 0:
                        w_star = env.week + math.ceil(
                            (b - level) / rate)
                        if w_star - h <= env.week <= w_star:
                            mu_t = max(mu_t, mu_hi_hat)
            elif kind == "time_step" and mu_hi_hat is not None:
                w_star = float(b)
                if w_star - h <= env.week:
                    mu_t = max(mu_t, mu_hi_hat)
        target = mu_t * h + HEDGE * sd * math.sqrt(h)
        o = max(0.0, target - env.on_hand - self.in_flight)
        if env.week % 3 == 1:                     # shared probe
            o = max(o, 5.0 + self.probe.random() * 25.0)
        if self.min_order and o > 0.0:
            o = max(o, self.min_order)
        return o * self.leak_scale

    def observe(self, rec):
        self.records.append(rec)
        self.mapped.append({
            "week": rec["week"], "demand": rec["demand"],
            "customers": rec["cum_sales"],
            "exposure": rec["cum_ordered"],
            "leads": rec["ordered"]})
        self.demands.append(rec["demand"])
        self.in_flight += rec["ordered"] - rec["arrived"]


def run_arm(cfg, kind, seed, episodes, warm_eps):
    env = WarehouseEnv(cfg)
    env.rng.seed(seed)
    arm = Arm(kind, cfg, warm_eps)
    rewards, stockouts = [], 0
    for _ in range(episodes):
        env.reset()
        arm.new_episode()
        total = 0.0
        for _ in range(cfg.weeks):
            _, r, done, rec = env.step(arm.order(env))
            arm.observe(rec)
            total += r
            if rec["lost"] > 0:
                stockouts += 1
            if done:
                break
        rewards.append(total)
    return rewards, arm.last_class, stockouts


CELLS = {
    "control_flat":   {},
    "season_p8_a04":  dict(demand_season_period=8.0,
                           demand_season_amp=0.4),
    "thr_sales_k120": dict(demand_threshold=120.0,
                           demand_mu_hi=28.0),
    "thr_orders_k200": dict(order_threshold=200.0,
                            demand_mu_hi=28.0),
    "delay_d4":       dict(pipeline_delay=4),
    "week_step_12":   dict(demand_step_week=12,
                           demand_step_mu=28.0),
}
MECH_CELLS = ["season_p8_a04", "thr_sales_k120",
              "thr_orders_k200", "delay_d4"]
FAMILY_EXPECT = {"season_p8_a04": "season",
                 "thr_sales_k120": "threshold",
                 "thr_orders_k200": "exposure",
                 "delay_d4": "lag",
                 "week_step_12": "time_step",
                 "control_flat": "none"}
FAMILY_OK = {"thr_orders_k200": ("exposure", "adstock", "none")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[6101, 6202, 6303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--out", default="data/awi_dec_v17.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [6101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    pooled = []
    for lab, over in CELLS.items():
        cfg = WarehouseConfig(weeks=26, **{**{
            "demand_mu": 14.0, "demand_sd": 2.0,
            "pipeline_delay": 1}, **over})
        cell = {"seeds": {}, "mean_ab": 0.0, "families": [],
                "stockouts_blind": 0, "stockouts_aware": 0}
        ds = []
        for seed in args.seeds:
            b_rew, _, b_so = run_arm(cfg, "blind", seed,
                                     args.episodes, args.warm_eps)
            a_rew, a_cls, a_so = run_arm(cfg, "aware", seed,
                                         args.episodes,
                                         args.warm_eps)
            d = sum(x - y for x, y in zip(a_rew, b_rew)) \
                / len(a_rew)
            ds.append(d)
            fam = a_cls.split("|")[0] if a_cls else "none"
            cell["families"].append(fam)
            cell["stockouts_blind"] += b_so
            cell["stockouts_aware"] += a_so
            cell["seeds"][seed] = {"aware-blind": round(d, 2),
                                   "aware_class": a_cls}
            print(f"[{lab} s{seed}] aware-blind={d:+.1f} "
                  f"stockouts={a_so}/{b_so} | {a_cls}",
                  flush=True)
        cell["mean_ab"] = sum(ds) / len(ds)
        ok_set = FAMILY_OK.get(lab, (FAMILY_EXPECT.get(lab),
                                     "none"))
        cell["misattributed"] = any(
            f not in ok_set for f in cell["families"])
        report["cells"][lab] = cell
        if lab != "control_flat":
            pooled.extend(ds)

    mean_ab = sum(pooled) / len(pooled)
    pos = sum(1 for lab in MECH_CELLS
              if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    step = report["cells"]["week_step_12"]
    misattr = [lab for lab in MECH_CELLS
               if report["cells"][lab]["misattributed"]
               and report["cells"][lab]["mean_ab"] < -2.0]
    prudence = (step["mean_ab"] >= -2.0
                and step["stockouts_aware"]
                <= step["stockouts_blind"])
    supported = mean_ab > 0 and pos >= 3 and ctrl <= 2.0
    verdict = ("COMPOSED_TRANSFER_SUPPORTED" if supported
               else "COMPOSED_TRANSFER_NOT_SUPPORTED")
    if misattr:
        verdict += "|MISATTRIBUTION_HARM:" + ",".join(misattr)
    if supported and not prudence:
        verdict += "|PRUDENCE_FAIL"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "mech_cells_pos": f"{pos}/4",
        "misattributed_harm_cells": misattr,
        "week_step_ab": round(step["mean_ab"], 2),
        "control_ab": round(report["cells"]["control_flat"]
                            ["mean_ab"], 2),
        "prudence": prudence,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
