"""awi-mech-v28: the CONFOUNDED-CHANNEL tier of transfer —
economy ontology.

Three transfer tiers now exist:
  1. free rename          (v27 warehouse: demand/week direct)
  2. channel-quality gate (v23/v24 lag: per-order vs per-month)
  3. CONFOUNDED proxy     (this protocol): the economy has NO
     clean demand observable — revenue = demand x price x share,
     and the agent's OWN price actions move the channel. The
     measured question is twofold:
       (a) does an exogenous mechanism (seasonal demand_shock,
           regime step) survive the confounded proxy at all?
       (b) does an ENDOGENOUS break (the agent's own price
           change) promote as an environmental mechanism — the
           "the agent IS the mechanism" bound? Detection of a
           real break would be correct; the family attribution
           would be wrong-cause — and for a mechanism-aware arm
           that is exactly the harmful kind of error.

Adapter (this file): demand <- rev_seq[t] (month's billed
revenue), week <- t, customers <- cumulative revenue,
exposure <- cumulative spend, leads <- spend.

Protocol (predeclared in RESEARCH_DECISION_LOG):
- 5 cells x 3 seeds x 8 episodes, horizon 24.
- Cells: control_flat | season_p6_a05 (demand_shock sinusoid) |
  regime_step_12 (REGIME_GROWTH break +2% — subtle, may honestly
  reject below detectability) | price_step_m12 (deterministic
  PRICE action at month 12 — endogenous confound) |
  price_probe_every3 (repeated random price moves — chronic
  endogenous noise).
Verdicts:
  CONFOUNDED_DETECTABLE — season promotes "season" on >=2/3
      seeds AND control stays clean on >=2/3.
  ENDOGENOUS_MISATTRIBUTION — a price-confound cell promotes a
      mechanism kind on >=2/3 seeds (a real break detected,
      cause unattributable — recorded as a bound, not a bug).
  NOT_DETECTABLE — otherwise.
"""
import argparse
import json
import math
import random
import time

from awi.collect import collect_records
from awi.funnel_scan import (scan_adstock_threshold,
                             scan_demand_break3,
                             scan_demand_season)
from env.economy import EconomyConfig
from env.generation import sample_axes
from env.trajectories import scripted_founder

PROTOCOL = "awi-mech-v28"


def to_funnel(recs):
    """Economy -> detector-schema adapter: the confounded proxy.
    revenue is demand x price x share — the agent's own actions
    contaminate the channel."""
    out, cum_rev, cum_spend = [], 0.0, 0.0
    for r in recs:
        rev = r["rev_seq"][r["t"]]
        cum_rev += rev
        cum_spend += r["spend"]
        out.append({"week": r["t"], "demand": rev,
                    "customers": cum_rev,
                    "exposure": cum_spend,
                    "leads": r["spend"]})
    return out


_POL_RNG = random.Random(123)   # policies get their own stream
                                # so policy draws don't perturb
                                # the env's stochastic stream


def price_step_policy(env):
    """scripted_founder + ONE deterministic price step at month
    12 (price * 1.4 -> revenue jump is the agent's own action)."""
    if env.state.month == 12:
        return 0, [0.9, 0, 0, 0]          # PRICE: * (0.5+0.9)
    return scripted_founder(env.state, _POL_RNG)


def price_probe_policy(env):
    """A price change every 3 months — chronic endogenous noise."""
    if env.state.month % 3 == 1:
        return 0, [_POL_RNG.random() * 0.8, 0, 0, 0]
    return scripted_founder(env.state, _POL_RNG)


def _founder(env):
    return scripted_founder(env.state, _POL_RNG)


CELLS = {
    "control_flat":       ({}, _founder),
    "season_p6_a05":      (dict(demand_season_period=6.0,
                               demand_season_amp=0.5),
                           _founder),
    "regime_step_12":     (dict(regime_step_month=12,
                               regime_step_to=2),
                           _founder),
    "price_step_m12":     ({}, price_step_policy),
    "price_probe_every3": ({}, price_probe_policy),
}
CONFOUNDS = ["price_step_m12", "price_probe_every3"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[30, 31, 32])
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [30], 4

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    for s in args.seeds:
        rows = {}
        for lab, (over, pol) in CELLS.items():
            cfg = EconomyConfig(horizon_months=args.horizon,
                                seed=s, **over)
            recs = collect_records(args.episodes, seed=s,
                                   horizon=args.horizon, cfg=cfg,
                                   policy_fn=pol,
                                   explore_frac=0.3)
            mapped = to_funnel(recs)
            p_sea = scan_demand_season(mapped)
            p_brk = scan_demand_break3(mapped)
            p_ads = scan_adstock_threshold(mapped)
            rows[lab] = {
                "season": {"kind": p_sea.kind,
                           "decided": p_sea.decided,
                           "period_star":
                               p_sea.per_episode.get("period_star"),
                           "gain": round(p_sea.gain, 4)},
                "break3": {"kind": p_brk.kind,
                           "decided": p_brk.decided,
                           "break_at": p_brk.break_at,
                           "gain": round(p_brk.gain, 4)},
                "adstock": {"kind": p_ads.kind,
                            "decided": p_ads.decided,
                            "gain": round(p_ads.gain, 4)}}
            print(f"[s{s} {lab}] season={p_sea.kind}/"
                  f"{p_sea.decided} "
                  f"P={p_sea.per_episode.get('period_star')} | "
                  f"break3={p_brk.kind}/{p_brk.decided} | "
                  f"adstock={p_ads.kind}/{p_ads.decided}",
                  flush=True)
        report["seeds"][s] = rows

    def promotes(s, lab, scan):
        r = report["seeds"][s][lab][scan]
        return r["decided"] == "promote"

    n_seeds = len(args.seeds)
    need = (n_seeds * 2 + 2) // 3
    sea_ok = sum(promotes(s, "season_p6_a05", "season")
                 and report["seeds"][s]["season_p6_a05"]["season"]
                 ["kind"] == "season" for s in args.seeds)
    reg_ok = sum(promotes(s, "regime_step_12", "break3")
                 for s in args.seeds)
    ctrl_clean = sum(
        1 for s in args.seeds
        if not any(promotes(s, "control_flat", scan)
                   for scan in ("season", "break3", "adstock")))
    endo = sum(
        1 for lab in CONFOUNDS
        if sum(any(promotes(s, lab, scan)
                   for scan in ("season", "break3", "adstock"))
               for s in args.seeds) >= need)
    if endo:
        verdict = "ENDOGENOUS_MISATTRIBUTION"
    elif sea_ok >= need and ctrl_clean >= need:
        verdict = "CONFOUNDED_DETECTABLE"
    else:
        verdict = "NOT_DETECTABLE"
    report["verdict"] = {
        "verdict": verdict,
        "season_promoted_seeds": f"{sea_ok}/{n_seeds}",
        "regime_break_promoted_seeds": f"{reg_ok}/{n_seeds}",
        "control_clean_seeds": f"{ctrl_clean}/{n_seeds}",
        "endogenous_confound_promoted_cells": endo,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_mech_v28.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
