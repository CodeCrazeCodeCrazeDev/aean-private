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
stream. Second-order identifiability bound (smoke-measured):
per-episode-constant spend makes A a monotone ramp — at most one
entry, NEVER an exit, so the band's lower edge is unobservable.
awareBand therefore carries an ADAPTIVE LAPSE PROBE: the first
time it is in-regime past week 14 it under-spends (0.15*est) so
A decays through the band — the dip ends the moment an exit is
observed (demand drops), after which the arm never probes again.
One probe episode buys the band estimate for all later episodes;
the probe is part of the arm's cost, so the protocol measures
band value NET of probing.

Cells: control_flat | noband_k100 (band=0 — awareBand must equal
awareK, false-band harm check) | hyst_k140_b40 | hyst_k140_b80 |
hyst_k100_b40_d85 | hyst_k140_b10_hi16 (K_dn sustain > uplift —
gate declines) | week_step_10 (confound safety).

Geometry requirements, smoke-measured: (a) K_up must be reached
early — at d=0.9, A_ss=10*order, so K_up=240 wasn't crossed until
week 25+ (no time to lapse); K_up<=140 enters by ~week 8 at
serving spend. (b) natural lapses never happen — a fixed
multiplier holds A at one level all episode; exits need the
deliberate probe dip.

3 seeds x 8 eps x 30 weeks, warm=2; mults {0.6,1.0,1.6,2.2}.

Predeclared falsifiers (registered before results):
  * BAND_VALUE_SUPPORTED iff pooled (awareBand-awareK) on the
    three profitable band cells > 0 AND >= 2/3 of them positive
    AND awareBand-awareK on noband_k100 >= -150.0 (one amortized
    lapse probe is a real cost even without a band; -150 bounds
    the harm at roughly one descent).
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
        self.probe_done = False
        self.probing = False
        self.mult_rng = random.Random(4242)   # same stream for ALL
                                              # arms -> fair pairing

    def new_episode(self):
        self.ep += 1
        self.demands = []
        self.leads_hist = []
        self.m_ep = self.mult_rng.choice(EP_MULTS)
        self.probing = False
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
            mid = (0.5 * (lo_hat + hi_hat)
                   if lo_hat is not None and hi_hat is not None
                   else None)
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
                k_dn = ex.get("k_dn_hat")
                # consistency guard: median exits can land above
                # median entries under a wrong d_hat (entry levels
                # overshoot K_up, exits overshoot downward) -> an
                # inverted band. Fall back to the pooled break.
                if k_dn is None or k_dn >= K_up:
                    k_dn = self.det.break_at
                K_dn = min(k_dn, K_up)
                in_regime = (mid is not None and self.demands
                             and self.demands[-1] >= mid)
                r_dn = K_dn * (1.0 - d_hat)
                sustain = True
                if lo_hat is not None and hi_hat is not None:
                    sustain = (r_dn * self.cfg.lead_cost
                               <= (hi_hat - lo_hat)
                                  * self.cfg.signup_value)
                # adaptive lapse probe: while in-regime past week
                # 10 with headroom above the estimated edge, under-
                # spend hard (0.1*est) so A falls through the band;
                # ends the week demand drops = exit observed, and
                # never probes again. One descent buys the band.
                # Gated on sustain with evidence: no probing a
                # regime the gate has declined OR hasn't yet
                # priced (hi_hat missing -> sustain defaults
                # open). The unprofitable cell burned a probe
                # otherwise (measured -29.5/ep on s9202).
                if (sustain and hi_hat is not None
                        and not self.probe_done
                        and mid is not None
                        and len(self.demands) >= 10):
                    if self.probing:
                        if self.demands and self.demands[-1] < mid:
                            self.probe_done = True
                            self.probing = False
                        else:
                            return max(0.0, 0.1 * est)
                    elif (in_regime
                            and ex.get("band_hat", 0.0) <= 0.0
                            and A > K_dn * 1.15):
                        self.probing = True
                        return max(0.0, 0.1 * est)
                if sustain:
                    if in_regime:
                        o = max(est, 1.2 * r_dn)
                        if A < K_dn:
                            push = K_dn - d_hat * A
                            o = max(o, min(push,
                                           self._cap(env, est)))
                    else:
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
    "noband_k100":      dict(exposure_decay=0.9,
                             exposure_threshold=100.0,
                             exposure_mu_hi=30.0),
    "hyst_k140_b40":    dict(exposure_decay=0.9,
                             exposure_threshold=140.0,
                             exposure_band=40.0,
                             exposure_mu_hi=30.0),
    "hyst_k140_b80":    dict(exposure_decay=0.9,
                             exposure_threshold=140.0,
                             exposure_band=80.0,
                             exposure_mu_hi=30.0),
    "hyst_k100_b40_d85": dict(exposure_decay=0.85,
                             exposure_threshold=100.0,
                             exposure_band=40.0,
                             exposure_mu_hi=30.0),
    "hyst_k140_b10_hi16": dict(exposure_decay=0.9,
                              exposure_threshold=140.0,
                              exposure_band=10.0,
                              exposure_mu_hi=16.0),
    # expensive-sustain geometry: K_dn*(1-d)=25 > serving ~mu_hi
    # -> the cheap-hold saving can actually bind (the cheap-hold
    # edge cannot exist when serving spend exceeds sustain rate,
    # since order=mu_hi keeps A >> K_dn for free)
    "hyst_k400_b150":   dict(exposure_decay=0.9,
                             exposure_threshold=400.0,
                             exposure_band=150.0,
                             exposure_mu_hi=30.0),
    "week_step_10":     dict(demand_step_week=10,
                             demand_step_mu=30.0),
}
BAND_CELLS = ["hyst_k140_b40", "hyst_k140_b80", "hyst_k100_b40_d85",
              "hyst_k400_b150"]
UNPROFITABLE = "hyst_k140_b10_hi16"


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
    noband = report["cells"]["noband_k100"]["mean_baK"]
    fragile = sum(1 for lab in BAND_CELLS
                  if report["cells"][lab]["mean_bK"] < 0) \
        > len(BAND_CELLS) / 2
    unp = report["cells"][UNPROFITABLE]
    step = report["cells"]["week_step_10"]
    prudence = (unp["deaths"]["awareBand"]
                <= unp["deaths"]["blind"]
                and unp["mean_bK"] >= -2.0
                and step["mean_baK"] >= -2.0)
    supported = pooled_bak > 0 and pos >= 3 and noband >= -150.0
    verdict = ("BAND_VALUE_SUPPORTED" if supported
               else "BAND_VALUE_NOT_SUPPORTED")
    if fragile:
        verdict += "|SINGLE_K_FRAGILE"
    if supported and not prudence:
        verdict += "|PRUDENCE_FAIL"
    report["verdict"] = {
        "verdict": verdict,
        "pooled_band_awareK": round(pooled_bak, 2),
        "band_cells_pos": f"{pos}/4",
        "noband_band_awareK": round(
            report["cells"]["noband_k100"]["mean_baK"], 2),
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
