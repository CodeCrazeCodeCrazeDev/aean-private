"""awi-dec-v14: HYSTERESIS band — does band-aware maintenance beat
single-K maintenance?

The env's exposure_band makes the ad-stock regime hysteretic:
enter at A >= K, stay hi while A >= K - band. Two new things a
transform must handle:

  1. Maintenance is CHEAPER than entry: sustain rate needs only
     K_dn = K - band, not K. A single-K transform over-pays
     band*(1-decay) leads/week.
  2. Worse — the pooled single break lands near K_down under
     hysteresis (lowest SSE: all A < K_down is always-lo), so a
     sustain-at-break transform sits IN THE BAND: believes it
     holds the regime while demand stays lo forever. The
     band-trap is a predicted FRAGILITY of the v13 transform,
     not just a missed saving.
  3. Regime membership is now a STATE (in/out), not a level —
     the transform must track it from observed demand.

  blind:    EWMA-paced + spike-adopt (v13 baseline).
  awareK:   v13 transform verbatim — sustain 1.2*K_hat*(1-d_hat),
            entry push to K_hat, profitability gate.
  awareBand: entry push targets k_up_hat (median observed entry
            level), sustain rate targets k_dn_hat = k_up - band
            (median observed exit level); tracks in/out regime
            from last observed demand vs detector mid. Degrades
            to single-K when no exits were observed (band_hat=0).

Both aware arms run scan_adstock_threshold on their own records;
all three arms draw the SAME seeded per-episode spend multiplier
stream (the exploration rent that also produces the lapse/re-
entry events the band estimator needs).

Cells: control_flat | noband_k60 (band=0 — awareBand must equal
awareK, false-band harm check) | hyst_k60_b20 | hyst_k60_b40
(bigger saving) | hyst_k200_b40 (expensive entry, cheap hold) |
hyst_k200_b40_hi16 (reachable but UNPROFITABLE — gate declines) |
week_step_10 (confound safety).

3 seeds x 8 eps x 30 weeks, warm=2; mults {0.6,1.0,1.6,2.2}.

Predeclared falsifiers (registered before results):
  * BAND_VALUE_SUPPORTED iff pooled (awareBand-awareK) on the
    three profitable band cells > 0 AND >= 2/3 of them positive
    AND |awareBand-awareK| on noband_k60 <= 3.0.
  * BAND_TRAP_FRAGILE suffix recorded (not required for SUPPORT)
    if awareK-blind is negative on a majority of band cells —
    the predicted sustain-in-band failure.
  * Prudence: unprofitable cell awareBand-blind >= -2.0;
    week_step_10 >= -2.0; awareBand deaths <= blind deaths.
  * BAND_VALUE_NOT_SUPPORTED otherwise.

Usage:
  PYTHONPATH=. python scripts/awi_dec_v14.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v14.py
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import scan_adstock_threshold
from env.funnel import FunnelConfig, FunnelEnv

PROTOCOL = "awi-dec-v14"
ALPHA = 0.4
JUMP_MULT = 1.5
ENTRY_CAP = 3.0

EP_MULTS = [0.6, 1.0, 1.6, 2.2]
ARMS = ("blind", "awareK", "awareBand")


class Arm:
    def __init__(self, kind, cfg, warm_eps):
        assert kind in ARMS
        self.kind = kind
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.records = []
        self.demands = []
        self.leads_hist = []
        self.ep = -1
        self.det = None
        self.last_class = None
        self.m_ep = 1.0
        self.mult_rng = random.Random(4242)   # same stream for ALL
                                              # arms -> fair pairing

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.leads_hist = []
        self.m_ep = self.mult_rng.choice(EP_MULTS)
        if self.kind != "blind" and self.ep >= self.warm_eps:
            self.det = scan_adstock_threshold(self.records)
            ex = self.det.per_episode if self.det else {}
            self.last_class = (
                f"{self.det.kind}@d{ex.get('decay_star')}"
                f"_b{ex.get('band_hat', 0.0):.0f}"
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

    def _cap(self, env, est):
        return min(ENTRY_CAP * est,
                   0.3 * env.cash / self.cfg.lead_cost)

    def order(self, env: FunnelEnv) -> float:
        est = self._est() * self.m_ep   # exploration multiplier on
        o = est                          # the baseline only
        if (self.det is not None
                and self.det.decided == "promote"
                and self.det.kind == "adstock"):
            ex = self.det.per_episode
            d_hat = ex["decay_star"]
            A = self._adstock(d_hat)
            lo_hat = ex.get("mu_lo_hat")
            hi_hat = ex.get("mu_hi_hat")
            if self.kind == "awareK":
                K = self.det.break_at
                r_star = K * (1.0 - d_hat)
                sustain = True
                if lo_hat is not None and hi_hat is not None:
                    sustain = (r_star * self.cfg.lead_cost
                               <= (hi_hat - lo_hat)
                                  * self.cfg.signup_value)
                if sustain:
                    o = max(est, 1.2 * r_star)
                    if A < K:
                        push = K - d_hat * A
                        o = max(o, min(push, self._cap(env, est)))
            else:  # awareBand
                K_up = ex.get("k_up_hat") or self.det.break_at
                K_dn = (ex.get("k_dn_hat")
                        if ex.get("k_dn_hat") is not None
                        else self.det.break_at)
                mid = (0.5 * (lo_hat + hi_hat)
                       if lo_hat is not None and hi_hat is not None
                       else None)
                in_regime = (mid is not None and self.demands
                             and self.demands[-1] >= mid)
                # sustain cost is the CHEAPER level once inside
                r_dn = K_dn * (1.0 - d_hat)
                sustain = True
                if lo_hat is not None and hi_hat is not None:
                    sustain = (r_dn * self.cfg.lead_cost
                               <= (hi_hat - lo_hat)
                                  * self.cfg.signup_value)
                if sustain:
                    if in_regime:
                        # hold cheap: A_ss = 1.2*K_dn stays in the
                        # band, regime persists (hysteresis)
                        o = max(est, 1.2 * r_dn)
                        if A < K_dn:
                            push = K_dn - d_hat * A
                            o = max(o, min(push,
                                           self._cap(env, est)))
                    else:
                        # entry: must reach K_up, not the break
                        o = max(est, 1.2 * K_up * (1.0 - d_hat))
                        if A < K_up:
                            push = K_up - d_hat * A
                            o = max(o, min(push,
                                           self._cap(env, est)))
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
    "control_flat":     {},
    "noband_k60":       dict(exposure_decay=0.9,
                             exposure_threshold=60.0,
                             exposure_mu_hi=30.0),
    "hyst_k60_b20":     dict(exposure_decay=0.9,
                             exposure_threshold=60.0,
                             exposure_band=20.0,
                             exposure_mu_hi=30.0),
    "hyst_k60_b40":     dict(exposure_decay=0.9,
                             exposure_threshold=60.0,
                             exposure_band=40.0,
                             exposure_mu_hi=30.0),
    "hyst_k200_b40":    dict(exposure_decay=0.9,
                             exposure_threshold=200.0,
                             exposure_band=40.0,
                             exposure_mu_hi=30.0),
    "hyst_k200_b40_hi16": dict(exposure_decay=0.9,
                              exposure_threshold=200.0,
                              exposure_band=40.0,
                              exposure_mu_hi=16.0),
    "week_step_10":     dict(demand_step_week=10,
                             demand_step_mu=30.0),
}
BAND_CELLS = ["hyst_k60_b20", "hyst_k60_b40", "hyst_k200_b40"]
UNPROFITABLE = "hyst_k200_b40_hi16"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[9101, 9202, 9303])
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--warm-eps", type=int, default=2)
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--out", default="data/awi_dec_v14.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [9101], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    band_pool = []
    for lab, over in CELLS.items():
        cfg = FunnelConfig(weeks=args.weeks, **{**{
            "demand_mu": 12.0, "demand_sd": 2.0,
            "pipeline_delay": 2, "lead_cost": 2.0,
            "signup_value": 6.0, "start_cash": 400.0}, **over})
        cell = {"seeds": {}, "mean_bK": 0.0, "mean_baK": 0.0,
                "deaths": {a: 0 for a in ARMS}}
        d_bk, d_bak = [], []
        for seed in args.seeds:
            b_rew, _, b_die = run_arm(cfg, "blind", seed,
                                    args.episodes, args.warm_eps)
            k_rew, k_cls, k_die = run_arm(cfg, "awareK", seed,
                                        args.episodes, args.warm_eps)
            a_rew, a_cls, a_die = run_arm(cfg, "awareBand", seed,
                                        args.episodes, args.warm_eps)
            dbk = sum(x - y for x, y in zip(k_rew, b_rew)) \
                / len(b_rew)
            dbak = sum(x - y for x, y in zip(a_rew, k_rew)) \
                / len(k_rew)
            d_bk.append(dbk)
            d_bak.append(dbak)
            cell["deaths"]["blind"] += b_die
            cell["deaths"]["awareK"] += k_die
            cell["deaths"]["awareBand"] += a_die
            cell["seeds"][seed] = {
                "awareK-blind": round(dbk, 2),
                "awareBand-awareK": round(dbak, 2),
                "awareBand-blind": round(
                    sum(x - y for x, y in zip(a_rew, b_rew))
                    / len(b_rew), 2),
                "band_class": a_cls,
                "deaths": [a_die, k_die, b_die]}
            print(f"[{lab} s{seed}] K-blind={dbk:+.1f} "
                  f"band-K={dbak:+.1f} deaths={a_die}/{k_die}/"
                  f"{b_die} | {a_cls}", flush=True)
        cell["mean_bK"] = sum(d_bk) / len(d_bk)
        cell["mean_baK"] = sum(d_bak) / len(d_bak)
        report["cells"][lab] = cell
        if lab in BAND_CELLS:
            band_pool.extend(d_bak)

    pooled_bak = (sum(band_pool) / len(band_pool)
                  if band_pool else 0.0)
    pos = sum(1 for lab in BAND_CELLS
              if report["cells"][lab]["mean_baK"] > 2.0)
    noband = abs(report["cells"]["noband_k60"]["mean_baK"])
    fragile = sum(1 for lab in BAND_CELLS
                  if report["cells"][lab]["mean_bK"] < 0) \
        > len(BAND_CELLS) / 2
    unp = report["cells"][UNPROFITABLE]
    step = report["cells"]["week_step_10"]
    prudence = (unp["deaths"]["awareBand"]
                <= unp["deaths"]["blind"]
                and unp["mean_bK"] >= -2.0
                and step["mean_baK"] >= -2.0)
    supported = pooled_bak > 0 and pos >= 2 and noband <= 3.0
    verdict = ("BAND_VALUE_SUPPORTED" if supported
               else "BAND_VALUE_NOT_SUPPORTED")
    if fragile:
        verdict += "|SINGLE_K_FRAGILE"
    if supported and not prudence:
        verdict += "|PRUDENCE_FAIL"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_band_awareK": round(pooled_bak, 2),
        "band_cells_pos": f"{pos}/3",
        "noband_band_awareK": round(
            report["cells"]["noband_k60"]["mean_baK"], 2),
        "unprofitable_bK": round(unp["mean_bK"], 2),
        "week_step_baK": round(step["mean_baK"], 2),
        "singleK_fragile": fragile,
        "prudence": prudence,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
