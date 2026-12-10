"""awi-dec-v15: SEASONAL decision value — phase anticipation.

awi-mech-v26 measured the season fingerprint is detectable with
exact parameter recovery. The decision question: does ordering
for FORECAST demand beat pacing OBSERVED demand?

  blind: EWMA-paced + spike-adopt (the standard reactive baseline).
         Under a sinusoid, EWMA lags the wave ~quarter-period and
         the pipeline delay adds D more — orders land out of
         phase: underserve peaks, overshoot troughs.
  aware: runs scan_demand_season at episode boundaries (warm=2).
         On promote: order = forecast demand at week t+D,
             d_hat(t+D) = mu_hat*(1 + amp_hat*sin(2*pi*(t+D+phi_hat)/P*))
         — the sinusoid's own forecast through the pipeline delay.
         A noise hedge inflates the order slightly (undershoot
         loses signup_value - lead_cost per unit; overshoot wastes
         lead_cost — asymmetric => hedge up).
         On defer/reject: falls back to the same EWMA baseline.

The anticipation channel here is PERIODIC phase, unlike every
prior transform (lag: pipeline correction; threshold: crossing
anticipation; ad-stock: maintenance). If it pays, the detect->
decide claim extends to a third fingerprint class.

Cells: control_flat | season_p8_a05 | season_p8_a02 |
season_p12_a04 | season_p16_a04 | week_step_10 (confound safety).
3 seeds x 8 eps x 30 weeks, warm=2. No spend multipliers needed —
demand is exogenous to spend here (unlike the threshold class,
season detection does not need trajectory diversity: the week
axis IS the causal axis).

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled aware-blind > 0 AND > +2.0 on >= 3/4
    season cells AND |control| <= 2.0.
  * PRUDENCE: week_step_10 aware-blind >= -2.0 (deferral not
    punished); aware deaths <= blind deaths on every cell.
  * DECISION_VALUE_NOT_SUPPORTED otherwise; UNSAFE suffix if the
    prudence conditions fail.

Usage:
  PYTHONPATH=. python scripts/awi_dec_v15.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v15.py
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import scan_demand_season
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v15"
ALPHA = 0.4
JUMP_MULT = 1.5
HEDGE_SD = 0.6          # order = forecast + HEDGE_SD*demand_sd-ish


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ("blind", "aware")
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.ep = -1
        self.det = None
        self.last_class = None

    def new_episode(self):
        self.ep += 1
        self.demands = []
        if self.kind == "aware" and self.ep >= self.warm_eps:
            self.det = scan_demand_season(self.records)
            ex = self.det.per_episode if self.det else {}
            self.last_class = (
                f"{self.det.kind}@P{ex.get('period_star')}"
                f"_a{ex.get('amp_hat')}"
                if self.det else "none")

    def _est(self):
        n = len(self.demands)
        if n == 0:
            return self.cfg.demand_mu
        ew = self.demands[0]
        for d in self.demands[1:]:
            ew = ALPHA * d + (1 - ALPHA) * ew
        return ew

    def _forecast(self, week_t):
        """Predicted demand at week_t under the detected sinusoid."""
        ex = self.det.per_episode
        mu, amp, phi, p = (ex.get("mu_hat"), ex.get("amp_hat"),
                           ex.get("phi_hat"),
                           ex.get("period_star"))
        if mu is None or amp is None or phi is None or p is None:
            return None
        return mu * (1.0 + amp * math.sin(
            2.0 * math.pi * (week_t + phi) / p))

    def order(self, env: FunnelEnv) -> float:
        est = self._est()
        o = est
        if (self.kind == "aware" and self.det is not None
                and self.det.decided == "promote"
                and self.det.kind == "season"):
            # arrivals from this week's order land at t+D — order
            # for the forecast demand THERE, not for the demand
            # currently observed
            f = self._forecast(env.week + self.cfg.pipeline_delay)
            if f is not None:
                o = max(est * 0.5,
                        f + HEDGE_SD * self.cfg.demand_sd)
        if self.demands and self.demands[-1] > JUMP_MULT * est:
            o = max(o, self.demands[-1])
        return max(0.0, o)

    def observe(self, rec):
        self.records.append({"week": rec["week"],
                             "leads": rec["leads"],
                             "demand": rec["demand"],
                             "customers": rec["customers"],
                             "exposure": rec["exposure"]})
        self.demands.append(rec["demand"])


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
    "control_flat":    {},
    "season_p8_a05":   dict(demand_season_amp=0.5,
                            demand_season_period=8.0),
    "season_p8_a02":   dict(demand_season_amp=0.2,
                            demand_season_period=8.0),
    "season_p12_a04":  dict(demand_season_amp=0.4,
                            demand_season_period=12.0),
    "season_p16_a04":  dict(demand_season_amp=0.4,
                            demand_season_period=16.0),
    "week_step_10":    dict(demand_step_week=10,
                            demand_step_mu=30.0),
}
SEASON_CELLS = ["season_p8_a05", "season_p8_a02",
                "season_p12_a04", "season_p16_a04"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[9101, 9202, 9303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v15.json")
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
                "deaths_blind": 0, "deaths_aware": 0}
        ds = []
        for seed in args.seeds:
            b_rew, _, b_die = run_arm(cfg, "blind", seed,
                                    args.episodes, args.warm_eps)
            a_rew, a_cls, a_die = run_arm(cfg, "aware", seed,
                                        args.episodes, args.warm_eps)
            d = sum(x - y for x, y in zip(a_rew, b_rew)) \
                / len(a_rew)
            ds.append(d)
            cell["deaths_blind"] += b_die
            cell["deaths_aware"] += a_die
            cell["seeds"][seed] = {"aware-blind": round(d, 2),
                                   "aware_class": a_cls,
                                   "deaths": [a_die, b_die]}
            print(f"[{lab} s{seed}] aware-blind={d:+.1f} "
                  f"deaths={a_die}/{b_die} | {a_cls}", flush=True)
        cell["mean_ab"] = sum(ds) / len(ds)
        report["cells"][lab] = cell
        if lab != "control_flat":
            pooled.extend(ds)

    mean_ab = sum(pooled) / len(pooled)
    pos = sum(1 for lab in SEASON_CELLS
              if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    step = report["cells"]["week_step_10"]
    prudence = (step["mean_ab"] >= -2.0
                and step["deaths_aware"] <= step["deaths_blind"])
    supported = mean_ab > 0 and pos >= 3 and ctrl <= 2.0
    verdict = ("SUPPORTED" if supported
               else "DECISION_VALUE_NOT_SUPPORTED")
    if supported and not prudence:
        verdict += "_UNSAFE"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "season_cells_pos": f"{pos}/4",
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
