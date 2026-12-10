"""awi-dec-v16: the COMPOSED mechanism-aware arm.

Every prior protocol tested one detector+transform pair in
isolation. The program's real claim is a mechanism-aware POLICY:
one arm that runs the whole detector suite on its own records and
picks the transform by detected class. The failure mode this
protocol measures is CROSS-FAMILY misattribution — a detector
firing on another family's cell and applying the wrong transform
(a half-cycle looks like a step to the break scan; a saturating
ramp could pass a long-period sinusoid check).

  blind: EWMA-paced + spike-adopt (standard reactive baseline).
  aware: at each episode boundary runs FOUR scans on its own
         records and dispatches on the FIRST promote, in
         precedence order (most distinctive signature first):
           season  (scan_demand_season)    -> phase anticipation
           adstock (scan_adstock_threshold)-> maintenance + gate
           threshold/time_step
                   (scan_demand_break3)   -> crossing overbook
           lag     (classify_delivery)    -> paced ordering
           none                           -> reactive baseline
         A half-cycle CAN look like a step to the break scan, so
         season outranks break; adstock outranks break because its
         reconstruction subsumes the plain exposure axis.

Cells (one per family + confounds): control_flat | lag_d5
(pipeline_delay=5 bullwhip) | threshold_k40 (customers-axis) |
decay90_k200 (ad-stock maintenance) | season_p8_a05 |
week_step_10 (must defer -> baseline).

Per-episode spend multipliers {0.6,1.0,1.6,2.2} shared seeded
across arms — the threshold/adstock detectors' exploration rent;
season needs none but is unaffected; lag detection uses the
ordered/arrived channel regardless.

Amendment (recorded after first smoke/full run, before
acceptance): two cells were structurally unscorable —
  * lag_d5 is ~0 BY CONSTRUCTION: the paced-ordering transform
    IS the EWMA-paced blind baseline (v6's lag value was vs a
    reactive baseline). Kept for family coverage/no-harm, but
    excluded from the scored set.
  * decay90_k60 is ~0 BY THE V14 BOUND: at mu=20, serving
    (order~20) holds A*=200 >> 60 — the regime is entered and
    sustained for free, so maintenance can never bind. Recalled
    to decay90_k200 where entry genuinely requires the push
    (A*=10*est ~ 200 marginal).
Scored mechanism cells: threshold_k40, decay90_k200,
season_p8_a05. Unscored coverage: lag_d5 (dispatch correct,
unharmed), week_step_10, control_flat.

Predeclared falsifiers (registered before results):
  * COMPOSED_SUPPORTED iff pooled aware-blind > 0 AND all 3
    scored mechanism cells positive AND |control| <= 2.0.
  * MISATTRIBUTION_HARM suffix: flag when the WRONG family wins
    dispatch on a cell (e.g. season on a threshold cell) AND
    that cell's delta < -2.0.
  * PRUDENCE: week_step_10 >= -2.0 AND lag_d5 >= -2.0;
    aware deaths <= blind deaths.
  * COMPOSED_NOT_SUPPORTED otherwise.

Usage:
  PYTHONPATH=. python scripts/awi_dec_v16.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v16.py
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import (MIN_OBS, PROMOTE_GAIN,
                             _best_break, _episodes, _flat_sse,
                             scan_adstock_threshold,
                             scan_demand_break3,
                             scan_demand_season)
from awi.pipeline import classify_delivery
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v16"
ALPHA = 0.4
JUMP_MULT = 1.5
OVERBOOK = 2.0
ENTRY_CAP = 3.0
HEDGE_SD = 0.6
THR = 20.0

EP_MULTS = [0.6, 1.0, 1.6, 2.2]


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ("blind", "aware")
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.leads_hist = []
        self.signups_prev = 0.0
        self.ep = -1
        self.m_ep = 1.0
        self.mult_rng = random.Random(4242)
        self.family = "none"
        self.season = None          # (mu, amp, phi, P)
        self.adstock = None         # (d_hat, K, r_star, sustain)
        self.break_det = None       # (kind, K, w_star)
        self.L = 0.0
        self.last_class = "none"

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.leads_hist = []
        self.signups_prev = 0.0
        self.m_ep = self.mult_rng.choice(EP_MULTS)
        if self.kind == "aware" and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        det_season = scan_demand_season(self.records)
        det_ad = scan_adstock_threshold(self.records)
        det_br = scan_demand_break3(self.records)
        lag = classify_delivery(self.records, thr=THR,
                                split_week=15)
        w = lag["detail"].get("window") or {}
        self.L = (float(w.get("d", 0)) + float(w.get("j", 0))
                  if w.get("decided") != "reject" else 0.0)
        self.family = "none"
        if (det_season.decided == "promote"
                and det_season.kind == "season"):
            ex = det_season.per_episode
            self.season = (ex["mu_hat"], ex["amp_hat"],
                           ex["phi_hat"], ex["period_star"])
            self.family = "season"
        elif (det_ad.decided == "promote"
              and det_ad.kind == "adstock"):
            ex = det_ad.per_episode
            d_hat, K = ex["decay_star"], det_ad.break_at
            lo_hat, hi_hat = ex.get("mu_lo_hat"), ex.get("mu_hi_hat")
            sustain = True
            r_star = K * (1.0 - d_hat)
            if lo_hat is not None and hi_hat is not None:
                sustain = (r_star * self.cfg.lead_cost
                           <= (hi_hat - lo_hat)
                              * self.cfg.signup_value)
            self.adstock = (d_hat, K, r_star, sustain)
            self.family = "adstock"
        elif (det_br.decided == "promote"
              and det_br.kind in ("threshold", "time_step")):
            kind, b = det_br.kind, det_br.break_at
            # forecast level past the break (winning axis): the
            # overbook must be sized to the uplift — a fixed
            # multiplier overshoots (measured: -62/ep on
            # week_step_10 with a 20->30 step at 2x est)
            hi = [r["demand"] for r in self.records
                  if (r["week"] > b if kind == "time_step"
                      else r["customers"] >= b)]
            mu_hi_hat = (sum(hi) / len(hi)) if hi else None
            # runner-up-axis hedge: a customers break under a
            # time_step dispatch still gives an adopt clock that
            # costs nothing when the axis call was wrong
            b_c = None
            if kind == "time_step":
                eps = _episodes(self.records)
                xc = [r["customers"] for ep in eps for r in ep]
                yd = [r["demand"] for ep in eps for r in ep]
                flat = _flat_sse(yd)
                bb, ss = _best_break(xc, yd, MIN_OBS)
                if flat > 0 and 1.0 - ss / flat >= PROMOTE_GAIN:
                    b_c = bb
            self.break_det = (kind, b, b_c, mu_hi_hat)
            self.family = det_br.kind
        elif self.L >= 2.0:
            self.family = "lag"
        self.last_class = (
            f"{self.family}|"
            f"s:{det_season.kind} a:{det_ad.kind} "
            f"b:{det_br.kind} l:{self.L:.0f}")

    def _est(self):
        n = len(self.demands)
        if n == 0:
            return self.cfg.demand_mu
        ew = self.demands[0]
        for d in self.demands[1:]:
            ew = ALPHA * d + (1 - ALPHA) * ew
        return ew

    def _adstock(self, decay):
        a = 0.0
        for u in self.leads_hist:
            a = decay * a + u
        return a

    def order(self, env: FunnelEnv) -> float:
        est = self._est() * self.m_ep
        o = est
        if self.family == "season" and self.season:
            mu, amp, phi, p = self.season
            f = mu * (1.0 + amp * math.sin(
                2.0 * math.pi
                * (env.week + self.cfg.pipeline_delay + phi) / p))
            o = max(est * 0.5, f + HEDGE_SD * self.cfg.demand_sd)
        elif self.family == "adstock" and self.adstock:
            d_hat, K, r_star, sustain = self.adstock
            if sustain:
                A = self._adstock(d_hat)
                o = max(est, 1.2 * r_star)
                if A < K:
                    push = K - d_hat * A
                    cap = min(ENTRY_CAP * est,
                              0.3 * env.cash / self.cfg.lead_cost)
                    o = max(o, min(push, cap))
        elif self.family in ("threshold", "time_step") \
                and self.break_det:
            kind, b, b_c, mu_hi_hat = self.break_det
            K, w_star = None, None
            if kind == "threshold":
                K = b
            else:
                K, w_star = b_c, float(b)
            if K is not None:
                if env.customers >= K:
                    o = max(o, env.demand or est)
                elif env.week >= 1:
                    rate = env.customers / env.week
                    if rate > 0:
                        w_star = env.week + math.ceil(
                            (K - env.customers) / rate)
            if w_star is not None:
                lead = max(1, int(round(self.L)))
                if w_star - lead <= env.week <= w_star:
                    o = max(o, (mu_hi_hat + HEDGE_SD
                                * self.cfg.demand_sd)
                            if mu_hi_hat else OVERBOOK * est)
        elif self.family == "lag":
            o = est          # paced ordering: current signups are
                             # not your orders — keep ordering
        if self.demands and self.demands[-1] > JUMP_MULT * est:
            o = max(o, self.demands[-1])
        return max(0.0, o)

    def observe(self, rec):
        self.records.append({"week": rec["week"],
                             "leads": rec["leads"],
                             "ordered": rec["leads"],
                             "arrived": rec.get("arrivals", 0.0),
                             "demand": rec["demand"],
                             "customers": rec["customers"],
                             "exposure": rec["exposure"]})
        self.demands.append(rec["demand"])
        self.leads_hist.append(rec["leads"])
        self.signups_prev = rec["signups"]


def run_arm(cfg, kind, seed, episodes, warm_eps):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    arm = Arm(kind, cfg, warm_eps)
    rewards, deaths = [], 0
    for _ in range(episodes):
        env.reset()
        arm.new_episode()
        total = 0.0
        for _ in range(cfg.weeks):
            _, r, done, rec = env.step(arm.order(env))
            arm.observe(rec)
            total += r
            if done:
                if env.cash <= 0:
                    deaths += 1
                break
        rewards.append(total)
    return rewards, arm.last_class, deaths


CELLS = {
    "control_flat":  {},
    "lag_d5":        dict(pipeline_delay=5),
    "threshold_k40": dict(demand_mu=12.0,
                          demand_threshold=40.0,
                          demand_mu_hi=30.0),
    "decay90_k200":  dict(demand_mu=12.0,
                          exposure_decay=0.9,
                          exposure_threshold=200.0,
                          exposure_mu_hi=30.0),
    "season_p8_a05": dict(demand_season_amp=0.5,
                          demand_season_period=8.0),
    "week_step_10":  dict(demand_step_week=10,
                          demand_step_mu=30.0),
}
MECH_CELLS = ["threshold_k40", "decay90_k200", "season_p8_a05"]
FAMILY_EXPECT = {"lag_d5": "lag", "threshold_k40": "threshold",
                 "decay90_k200": "adstock", "season_p8_a05": "season",
                 "week_step_10": "none", "control_flat": "none"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[9101, 9202, 9303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v16.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [9101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    pooled = []
    for lab, over in CELLS.items():
        cfg = FunnelConfig(weeks=args.weeks, **{**{
            "demand_mu": 20.0, "demand_sd": 2.0,
            "pipeline_delay": 2, "lead_cost": 2.0,
            "signup_value": 6.0, "start_cash": 400.0}, **over})
        cell = {"seeds": {}, "mean_ab": 0.0,
                "deaths_blind": 0, "deaths_aware": 0,
                "families": []}
        ds = []
        for seed in args.seeds:
            b_rew, _, b_die = run_arm(cfg, "blind", seed,
                                    args.episodes, args.warm_eps)
            a_rew, a_cls, a_die = run_arm(cfg, "aware", seed,
                                        args.episodes, args.warm_eps)
            d = sum(x - y for x, y in zip(a_rew, b_rew)) \
                / len(a_rew)
            ds.append(d)
            fam = a_cls.split("|")[0] if a_cls else "none"
            cell["families"].append(fam)
            cell["deaths_blind"] += b_die
            cell["deaths_aware"] += a_die
            cell["seeds"][seed] = {"aware-blind": round(d, 2),
                                   "aware_class": a_cls,
                                   "deaths": [a_die, b_die]}
            print(f"[{lab} s{seed}] aware-blind={d:+.1f} "
                  f"deaths={a_die}/{b_die} | {a_cls}", flush=True)
        cell["mean_ab"] = sum(ds) / len(ds)
        expect = FAMILY_EXPECT.get(lab, "none")
        cell["misattributed"] = any(
            f not in (expect, "none") for f in cell["families"])
        report["cells"][lab] = cell
        if lab != "control_flat":
            pooled.extend(ds)

    mean_ab = sum(pooled) / len(pooled)
    pos = sum(1 for lab in MECH_CELLS
              if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    step = report["cells"]["week_step_10"]
    misattr = [lab for lab in MECH_CELLS
               if report["cells"][lab]["misattributed"]
               and report["cells"][lab]["mean_ab"] < -2.0]
    lag = report["cells"]["lag_d5"]
    prudence = (step["mean_ab"] >= -2.0
                and lag["mean_ab"] >= -2.0
                and step["deaths_aware"] <= step["deaths_blind"]
                and lag["deaths_aware"] <= lag["deaths_blind"])
    supported = (mean_ab > 0 and pos >= len(MECH_CELLS)
                 and ctrl <= 2.0)
    verdict = ("COMPOSED_SUPPORTED" if supported
               else "COMPOSED_NOT_SUPPORTED")
    if misattr:
        verdict += "|MISATTRIBUTION_HARM:" + ",".join(misattr)
    if supported and not prudence:
        verdict += "|PRUDENCE_FAIL"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "mech_cells_pos": f"{pos}/{len(MECH_CELLS)}",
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
