"""awi-dec-v13: REVERSIBLE regime — the maintenance transform.

Every threshold tested so far (v11/v12) was permanent — the paying
transform was crossing anticipation. A decayed ad-stock regime is
different: A_t = decay*A_{t-1} + leads_t flips demand to mu_hi
while A >= K and REVERTS when spend stops. The decision is now
whether to SUSTAIN: holding the regime costs r* = K*(1-decay)
leads/week, profitable iff r* * lead_cost < (mu_hi-mu_lo) *
signup_value roughly. With K > A* at demand-serving spend, the
regime is transient — you must overspend to keep it.

  blind: EWMA-paced + spike-adopt. It chases the regime: underspends
         entering (EWMA lag), overspends exiting (demand drop seen
         only after it happens), and flickers the regime whenever
         its spend rate dips below K*(1-decay).
  aware: runs scan_adstock_threshold on its own records at episode
         boundaries (warm=2). On promote (d_hat, K_hat):
           - reconstructs A_hat from its own leads history
           - while A_hat < K_hat and regime profitable-looking:
             order = max(est, K_hat - decay*A_hat)  -> land at K
             next week (bounded entry push)
           - while predicted-hi: order = max(est, r*) to hold the
             regime, where r* = K_hat*(1-d_hat); the hi-demand
             estimate comes from observed demand while hi
           - the entry/exit asymmetry is the channel: it cuts
             spend when A_hat < K_hat BEFORE demand reverts,
             not after

Cells: control_flat | decay90_k60 (A* at mu=12 spend is 120 > K:
regime sustainable at serving spend) | decay90_k300 (marginal:
maintain 30/wk ~ demand) | decay90_k600 (unsustainable:
maintain 60/wk > mu_hi — should let it flicker) | decay85_k40 |
week_step_10 (confound). 3 seeds x 8 eps x 30 weeks, warm=2.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled aware-blind > 0 AND > +2.0 on >= 3/5
    non-control cells AND |control| <= 2.0.
  * UNSUSTAINABLE_PRUDENCE: on decay90_k600 the aware arm must
    NOT die more often than blind (solvency check on the
    maintenance transform).
  * DECISION_VALUE_NOT_SUPPORTED otherwise.

Usage:
  PYTHONPATH=. python scripts/awi_dec_v13.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v13.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import scan_adstock_threshold
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v13"
ALPHA = 0.4
JUMP_MULT = 1.5
ENTRY_CAP = 3.0     # entry push bounded at 3x est


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ("blind", "aware")
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.leads_hist = []
        self.ep = -1
        self.det = None
        self.last_class = None

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.leads_hist = []
        if self.kind == "aware" and self.ep >= self.warm_eps:
            self.det = scan_adstock_threshold(self.records)
            self.last_class = (
                f"{self.det.kind}@d{self.det.per_episode.get('decay_star')}"
                if self.det else "none")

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
        est = self._est()
        o = est
        if (self.kind == "aware" and self.det is not None
                and self.det.decided == "promote"
                and self.det.kind == "adstock"):
            d_hat = self.det.per_episode["decay_star"]
            K = self.det.break_at
            A = self._adstock(d_hat)
            r_star = K * (1.0 - d_hat)
            if A >= K:
                # predicted-hi: hold the regime at maintenance rate,
                # plus whatever the observed hi demand needs
                o = max(est, r_star)
            else:
                # entry push: land A at K next week, capped
                push = K - d_hat * A
                o = max(est, min(push, ENTRY_CAP * est))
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
        self.leads_hist.append(rec["leads"])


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
    "control_flat":   {},
    "decay90_k60":    dict(exposure_decay=0.9,
                           exposure_threshold=60.0,
                           exposure_mu_hi=30.0),
    "decay90_k300":   dict(exposure_decay=0.9,
                           exposure_threshold=300.0,
                           exposure_mu_hi=30.0),
    "decay90_k600":   dict(exposure_decay=0.9,
                           exposure_threshold=600.0,
                           exposure_mu_hi=30.0),
    "decay85_k40":    dict(exposure_decay=0.85,
                           exposure_threshold=40.0,
                           exposure_mu_hi=30.0),
    "week_step_10":   dict(demand_step_week=10,
                           demand_step_mu=30.0),
}
SCORED = ["decay90_k60", "decay90_k300", "decay90_k600",
          "decay85_k40", "week_step_10"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[9101, 9202, 9303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v13.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [9101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    pooled = []
    for lab, over in CELLS.items():
        cfg = FunnelConfig(weeks=args.weeks, **{**{
            "demand_mu": 12.0, "demand_sd": 2.0,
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
    pos = sum(1 for lab in SCORED
              if report["cells"][lab]["mean_ab"] > 2.0)
    ctrl = abs(report["cells"]["control_flat"]["mean_ab"])
    k600 = report["cells"]["decay90_k600"]
    prudence = k600["deaths_aware"] <= k600["deaths_blind"]
    supported = mean_ab > 0 and pos >= 3 and ctrl <= 2.0
    verdict = ("SUPPORTED" if supported
               else "DECISION_VALUE_NOT_SUPPORTED")
    if supported and not prudence:
        verdict += "_UNSAFE_ON_UNSUSTAINABLE"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_aware_blind": round(mean_ab, 2),
        "scored_cells_pos": f"{pos}/5",
        "control_ab": round(report["cells"]["control_flat"]
                            ["mean_ab"], 2),
        "k600_deaths_aware_vs_blind":
            [k600["deaths_aware"], k600["deaths_blind"]],
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
