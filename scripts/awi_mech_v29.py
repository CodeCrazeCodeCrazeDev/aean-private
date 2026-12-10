"""awi-mech-v29: SELF-KNOWLEDGE DECONFOUNDING — can the agent
repair the confounded channel by masking its own actions?

v28 measured the confounded-channel bound (economy): the naive
proxy demand<-revenue promotes the agent's own causal footprint
(control_flat -> 'adstock' 2/3; price actions -> mechanisms).
But the agent KNOWS its own actions — the repair is two-part:

  1. demand <- DELTA(customers): the acquisition FLOW, not the
     price-multiplied level — removes the price multiplier
     (feat[12] = sum(customers)/5 is a real observable).
  2. ACTION MASK: weeks where the agent took a demand-moving
     action (PRICE/BUILD/BUY/HIRE/SPEND) get their demand
     replaced by interpolation over unmasked weeks — the
     agent's fingerprint is deleted from the channel. (The v23
     validity-mask idea, now for confounding not completeness.)

Known bound: masking removes TRANSIENT endogenous noise
(marketing decays x0.5/mo); a PERSISTENT repricing shifts the
share permanently — can't be masked without losing the whole
tail. price_probe_every3 tests where that bound lands.

Protocol (predeclared in RESEARCH_DECISION_LOG):
- same 5 cells as v28 x 3 seeds x 8 episodes, horizon 24.
- TWO adapters on identical records: 'raw' (v28's revenue
  proxy) vs 'masked' (Delta customers + action mask).
Verdicts:
  DECONFOUNDED — on the masked adapter: exogenous cells
      (season, regime) promote on >=2/3 seeds AND endogenous
      cells (control + price confounds) do NOT promote on >=2/3.
  PARTIAL — one side only.
  NOT_REPAIRED — masked still promotes endogenous, or masking
      kills exogenous detection too.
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
from env.trajectories import scripted_founder

PROTOCOL = "awi-mech-v29"
MOVING_ACTIONS = {0, 1, 2, 3, 6}     # PRICE/BUILD/BUY/HIRE/SPEND
MASK_TAIL = 1                      # mask action week + next


def _episodes(recs):
    eps, cur = [], []
    for r in recs:
        if r["t"] == 0 and cur:
            eps.append(cur)
            cur = []
        cur.append(r)
    if cur:
        eps.append(cur)
    return eps


def _interp(series, mask):
    """Replace masked positions by nearest-neighbor interp within
    the episode (action-week demand treated as unobserved)."""
    n = len(series)
    known = [i for i in range(n) if not mask[i]]
    if not known:
        return series
    out = list(series)
    for i in range(n):
        if not mask[i]:
            continue
        lo = max((k for k in known if k < i), default=known[0])
        hi = min((k for k in known if k > i), default=known[-1])
        out[i] = (series[lo] + series[hi]) / 2.0
    return out


def to_funnel_masked(recs):
    """Masked adapter: demand <- Delta(sum_customers) with
    action-week demand interpolated; leads <- spend (the agent's
    instrument stays observable — adstock needs it)."""
    out = []
    for ep in _episodes(recs):
        cust = [r["feat"][12] * 5.0 for r in ep]
        mask = [False] * len(ep)
        for i, r in enumerate(ep):
            if r["action"] in MOVING_ACTIONS and not r["gated"]:
                for j in range(i, min(len(ep), i + MASK_TAIL + 1)):
                    mask[j] = True
        demand = []
        for i in range(len(ep)):
            d = (cust[i + 1] - cust[i] if i + 1 < len(ep)
                 else (cust[i] - cust[i - 1] if i else 0.0))
            demand.append(d)
        demand = _interp(demand, mask)
        cum_rev, cum_spend = 0.0, 0.0
        for i, r in enumerate(ep):
            cum_rev += r["rev_seq"][r["t"]]
            cum_spend += r["spend"]
            out.append({"week": r["t"], "demand": demand[i],
                        "customers": cust[i],
                        "exposure": cum_spend,
                        "leads": r["spend"]})
    return out


def to_funnel_raw(recs):
    """v28's confounded proxy — the baseline being repaired."""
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


_POL_RNG = random.Random(123)


def price_step_policy(env):
    if env.state.month == 12:
        return 0, [0.9, 0, 0, 0]
    return scripted_founder(env.state, _POL_RNG)


def price_probe_policy(env):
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
EXOGENOUS = ["season_p6_a05", "regime_step_12"]
ENDOGENOUS = ["control_flat", "price_step_m12",
              "price_probe_every3"]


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
                                   policy_fn=pol, explore_frac=0.3)
            row = {}
            for arm, fn in (("raw", to_funnel_raw),
                            ("masked", to_funnel_masked)):
                mapped = fn(recs)
                p_sea = scan_demand_season(mapped)
                p_brk = scan_demand_break3(mapped)
                p_ads = scan_adstock_threshold(mapped)
                row[arm] = {
                    "season": {"kind": p_sea.kind,
                               "decided": p_sea.decided,
                               "period_star":
                                   p_sea.per_episode.get(
                                       "period_star")},
                    "break3": {"kind": p_brk.kind,
                               "decided": p_brk.decided,
                               "break_at": p_brk.break_at},
                    "adstock": {"kind": p_ads.kind,
                                "decided": p_ads.decided}}
            print(f"[s{s} {lab}] "
                  f"raw: {row['raw']['season']['kind']}/"
                  f"{row['raw']['season']['decided']} "
                  f"{row['raw']['break3']['kind']}/"
                  f"{row['raw']['break3']['decided']} "
                  f"{row['raw']['adstock']['kind']}/"
                  f"{row['raw']['adstock']['decided']} | "
                  f"masked: {row['masked']['season']['kind']}/"
                  f"{row['masked']['season']['decided']} "
                  f"{row['masked']['break3']['kind']}/"
                  f"{row['masked']['break3']['decided']} "
                  f"{row['masked']['adstock']['kind']}/"
                  f"{row['masked']['adstock']['decided']}",
                  flush=True)
            rows[lab] = row
        report["seeds"][s] = rows

    def any_promote(row, scan_kinds=("season", "break3",
                                     "adstock")):
        return any(row[s]["decided"] == "promote"
                   for s in scan_kinds)

    n_seeds = len(args.seeds)
    need = (n_seeds * 2 + 2) // 3
    exo_det = {lab: sum(
        1 for s in args.seeds
        if any_promote(report["seeds"][s][lab]["masked"]))
        for lab in EXOGENOUS}
    endo_prom = {lab: sum(
        1 for s in args.seeds
        if any_promote(report["seeds"][s][lab]["masked"]))
        for lab in ENDOGENOUS}
    exo_ok = sum(1 for lab in EXOGENOUS if exo_det[lab] >= need)
    endo_ok = sum(1 for lab in ENDOGENOUS
                  if endo_prom[lab] < need)
    if exo_ok >= 1 and endo_ok == len(ENDOGENOUS):
        verdict = "DECONFOUNDED"
    elif exo_ok >= 1 or endo_ok >= len(ENDOGENOUS):
        verdict = "PARTIAL_DECONFOUNDED"
    else:
        verdict = "NOT_REPAIRED"
    report["verdict"] = {
        "verdict": verdict,
        "masked_exogenous_detected": exo_det,
        "masked_endogenous_promoted": endo_prom,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_mech_v29.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
