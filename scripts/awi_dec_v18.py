"""awi-dec-v18: DECISION VALUE ON THE CONFOUNDED ONTOLOGY — does
acting on masked-adapter detections earn or harm in economy?

v28 measured ENDOGENOUS_MISATTRIBUTION on the naive proxy; v29
measured PARTIAL_DECONFOUNDED — the masked adapter (Delta
customers + action-week mask) detects the exogenous regime break
3/3 but keeps ~1/3 residual endogenous promotes, and the family
label is channel-dependent (regime reads threshold/adstock, not
time_step).

The open matrix cell: decision value. The aware arm runs the
masked-adapter scans at each episode boundary and tilts the
scripted_founder policy:

  dispatch:
    - any break-family promote AND measured flow direction
      (post-break vs pre-break Delta-customer level):
        rising  -> growth tilt: WAIT -> SPEND(0.12)
        falling -> conserve tilt: SPEND suppressed
    - adstock-only promote: steady channel -> WAIT -> SPEND(0.05)
      when cash > 8x burn
    - season promote + phase: spend boost in the fitted peak's
      2-month lead (unexercised on economy — season never detects;
      kept for parity with v16/v17 dispatch)
    - none: baseline

  The family label is NOT trusted (v29: attribution is
  channel-dependent) — the arm dispatches on (promoted?,
  direction) only.

Protocol (predeclared in RESEARCH_DECISION_LOG):
- cells x 3 seeds x 8 paired episodes (per-episode seeds keep the
  arm comparison paired on identical env draws), horizon 24,
  explore_frac 0.3.
Verdicts:
  DECISION_TRANSFER_SUPPORTED — pooled delta > 0, mech cell
      (regime_step_12) positive on >=2/3 seeds, control+confound
      cells >= -tol.
  DETECTION_WITHOUT_VALUE — detection survives (v29) but the
      tilt earns ~0.
  MISATTRIBUTION_HARM — the confound/control cells go materially
      negative (acting on endogenous promotes costs real money).
"""
import argparse
import json
import random
import time

from awi.collect import collect_records
from awi.funnel_scan import (scan_adstock_threshold,
                             scan_demand_break3,
                             scan_demand_season)
from env.economy import EconomyConfig
from env.trajectories import scripted_founder
from scripts.awi_mech_v29 import to_funnel_masked

PROTOCOL = "awi-dec-v18"
_POL_RNG = random.Random(4242)


def price_step_policy(env):
    if env.state.month == 12:
        return 0, [0.9, 0, 0, 0]
    return scripted_founder(env.state, _POL_RNG)


def _founder(env):
    return scripted_founder(env.state, _POL_RNG)


class AwareFounder:
    """scripted_founder + detection-driven tilts. Dispatch state is
    refreshed once per episode boundary from masked-adapter scans."""

    def __init__(self):
        self.rng = random.Random(777)
        self.dispatch = "none"          # regime_up|regime_dn|adstock|season|none
        self.period = None
        self.phase = None
        self.last_promote = None

    def update(self, recs):
        mapped = to_funnel_masked(recs)
        p_brk = scan_demand_break3(mapped)
        p_ads = scan_adstock_threshold(mapped)
        p_sea = scan_demand_season(mapped)
        self.last_promote = {
            "break3": (p_brk.kind if p_brk.decided == "promote"
                       else None),
            "adstock": (p_ads.decided == "promote"),
            "season": (p_sea.kind if p_sea.decided == "promote"
                       else None),
            "break_at": p_brk.break_at}
        if p_brk.decided == "promote":
            # direction from the flow channel itself — mean
            # Delta-customers post-break vs pre-break on the last
            # episode's records
            last_start = max(i for i, r in enumerate(recs)
                             if r["t"] == 0)
            cust = [r["feat"][12] * 5.0 for r in recs[last_start:]]
            if len(cust) >= 8 and p_brk.break_at is not None:
                bk = max(2, min(len(cust) - 2,
                                int(round(p_brk.break_at))))
                pre = (cust[bk - 1] - cust[max(0, bk - 3)]) / max(
                    1, bk - 1 - max(0, bk - 3))
                post = (cust[-1] - cust[bk]) / max(
                    1, len(cust) - 1 - bk)
                self.dispatch = ("regime_up" if post > pre
                                 else "regime_dn")
            else:
                self.dispatch = "regime_up"
        elif p_ads.decided == "promote":
            self.dispatch = "adstock"
        elif p_sea.decided == "promote":
            self.dispatch = "season"
            self.period = p_sea.per_episode.get("period_star")
            self.phase = p_sea.per_episode.get("phi_hat")
        else:
            self.dispatch = "none"

    def policy(self, env):
        a, p = scripted_founder(env.state, self.rng)
        s = env.state
        if self.dispatch == "regime_up" and a == 10:
            a, p = 6, [0.12, 0, 0, 0]          # WAIT -> SPEND
        elif self.dispatch == "regime_dn" and a == 6:
            a, p = 10, [0.0, 0, 0, 0]          # suppress spend
        elif self.dispatch == "adstock" and a == 10 \
                and s.cash > s.burn * 8:
            a, p = 6, [0.05, 0, 0, 0]          # steady channel
        elif self.dispatch == "season" and self.period and a == 10:
            lead = ((self.phase or 0.0) - s.month) % self.period
            if lead <= 2:
                a, p = 6, [0.12, 0, 0, 0]
        return a, p


CELLS = {
    "regime_step_12": (dict(regime_step_month=12,
                           regime_step_to=2), None),
    "season_p6_a05":  (dict(demand_season_period=6.0,
                           demand_season_amp=0.5), None),
    "price_step_m12": ({}, price_step_policy),
    "control_flat":   ({}, None),
}
MECH = ["regime_step_12"]
PRUDENCE = ["price_step_m12", "control_flat", "season_p6_a05"]


def run_cell(label, seed, n_eps, horizon, aware):
    over, base_pol = CELLS[label]
    af = AwareFounder() if aware else None
    recs, ep_scores = [], []
    for ep in range(n_eps):
        ep_seed = seed * 1000 + ep
        cfg = EconomyConfig(horizon_months=horizon,
                            seed=ep_seed, **over)
        pol = (af.policy if aware else
               (base_pol or _founder))
        rr = collect_records(1, seed=ep_seed, horizon=horizon,
                             cfg=cfg, policy_fn=pol,
                             explore_frac=0.3)
        ep_scores.append(sum(r["reward"] for r in rr))
        recs += rr
        if aware:
            af.update(recs)
    return sum(ep_scores) / len(ep_scores), \
        (af.dispatch, af.last_promote) if aware else (None, None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[41, 42, 43])
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [41], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args),
              "cells": {}}
    for lab in CELLS:
        cell = {"seeds": {}}
        deltas = []
        for s in args.seeds:
            blind, _ = run_cell(lab, s, args.episodes,
                                args.horizon, aware=False)
            aware, (disp, prom) = run_cell(
                lab, s, args.episodes, args.horizon, aware=True)
            d = aware - blind
            deltas.append(d)
            cell["seeds"][s] = {"blind": round(blind, 2),
                                "aware": round(aware, 2),
                                "delta": round(d, 2),
                                "dispatch": disp,
                                "promote": prom}
            print(f"[{lab} s{s}] blind={blind:.2f} "
                  f"aware={aware:.2f} d={d:+.2f} "
                  f"dispatch={disp} promote={prom}", flush=True)
        cell["pooled_delta"] = round(sum(deltas) / len(deltas), 3)
        report["cells"][lab] = cell

    tol = 0.0
    blinds = [v["blind"] for c in report["cells"].values()
              for v in c["seeds"].values()]
    tol = max(1e-6, 0.02 * abs(sum(blinds) / len(blinds)))
    mech_ok = sum(
        1 for s in args.seeds
        if report["cells"]["regime_step_12"]["seeds"][s]["delta"]
        > -tol)
    pru_ok = all(
        report["cells"][lab]["seeds"][s]["delta"] >= -tol
        for lab in PRUDENCE for s in args.seeds)
    pooled = sum(c["pooled_delta"]
                 for c in report["cells"].values())
    mech_mean = report["cells"]["regime_step_12"]["pooled_delta"]
    if mech_mean > tol and mech_ok >= (len(args.seeds) * 2 + 2) // 3 \
            and pru_ok:
        verdict = "DECISION_TRANSFER_SUPPORTED"
    elif mech_mean > tol:
        verdict = "PARTIAL"
    elif not pru_ok:
        verdict = "MISATTRIBUTION_HARM"
    else:
        verdict = "DETECTION_WITHOUT_VALUE"
    report["verdict"] = {"verdict": verdict,
                         "pooled_all_cells": round(pooled, 3),
                         "mech_mean": mech_mean,
                         "prudence_tol": round(tol, 4),
                         "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_dec_v18.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
