"""awi-mech-v27: CROSS-ONTOLOGY TRANSFER of the new detector
families — warehouse ontology.

v23/v24 measured lag-detector transfer as channel-quality-gated
(settle identity needs ordered/arrived; per-order attribution
needed more completeness than per-month scoring). The threshold
and season families have only ever run on the funnel ontology.
The question: do they transfer via a field-rename adapter
(awi/warehouse_scan.to_funnel_records), or does the ontology's
axis vocabulary gate them?

  customers <- cum_sales    (installed-base analog)
  exposure  <- cum_ordered  (agent-controlled exposure analog)
  leads     <- ordered      (weekly spend analog)

Warehouse demand is exogenous to ordering — like funnel demand,
the week axis is causal for season; for thresholds the crossing
position disperses with the probe trajectory.

Protocol (predeclared in RESEARCH_DECISION_LOG):
- 8 cells x 3 seeds x 8 episodes, horizon 26, warehouse ontology.
- Detector suite on every cell: scan_demand_season,
  scan_demand_break3, scan_adstock_threshold.
- Cells: control_flat | season_p8_a04 | season_p8_a02 |
  season_p12_a04 | thr_sales_k120 | thr_sales_k150 |
  thr_orders_k200 (exposure axis) | week_step_12 (calendar
  confound) | delay_step_w10 (lag-family confound — demand is
  flat, should reject all demand families).
Verdicts:
  TRANSFER_DETECTABLE — >=2 of 3 season cells promote "season"
      on >=2/3 seeds AND >=2 of 3 threshold cells promote
      "threshold" on >=2/3 seeds; control never promotes;
      no confound promotes a wrong family on >=2/3 seeds.
  SCHEMA_GATED — detectors reject/defer universally (the
      adapter's channel names do not carry the evidence).
  MISATTRIBUTED — a confound cell promotes a wrong family.
  NOT_DETECTABLE — otherwise.
"""
import argparse
import json
import random
import time

from awi.funnel_scan import (scan_adstock_threshold,
                             scan_demand_break3,
                             scan_demand_season)
from awi.warehouse_scan import to_funnel_records
from env.warehouse import (WarehouseConfig,
                           collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v27"

BASE = dict(demand_mu=14.0, demand_sd=2.0, pipeline_delay=1)

CELLS = {
    "control_flat":   {},
    "season_p8_a04":  dict(demand_season_period=8.0,
                           demand_season_amp=0.4),
    "season_p8_a02":  dict(demand_season_period=8.0,
                           demand_season_amp=0.2),
    "season_p12_a04": dict(demand_season_period=12.0,
                           demand_season_amp=0.4),
    "thr_sales_k120": dict(demand_threshold=120.0,
                           demand_mu_hi=28.0),
    "thr_sales_k150": dict(demand_threshold=150.0,
                           demand_mu_hi=28.0),
    "thr_orders_k200": dict(order_threshold=200.0,
                            demand_mu_hi=28.0),
    "week_step_12":   dict(demand_step_week=12,
                           demand_step_mu=28.0),
    "delay_step_w10": dict(delay_step_week=10, delay_step_to=4),
}
SEASON_CELLS = ["season_p8_a04", "season_p8_a02", "season_p12_a04"]
THR_CELLS = ["thr_sales_k120", "thr_sales_k150", "thr_orders_k200"]
CONFOUND_CELLS = ["week_step_12", "delay_step_w10"]


def collect(cfg, episodes, seed):
    rng = random.Random(seed)
    recs = collect_warehouse_records(
        episodes, seed, cfg,
        policy_fn=order_probe_policy(rng, every=3),
        explore_frac=0.4)
    return to_funnel_records(recs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=26)
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[20, 21, 22])
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes = [20], 6

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    for s in args.seeds:
        rows = {}
        for lab, over in CELLS.items():
            cfg = WarehouseConfig(seed=s, weeks=args.horizon,
                                  **{**BASE, **over})
            recs = collect(cfg, args.episodes, s)
            p_sea = scan_demand_season(recs)
            p_brk = scan_demand_break3(recs)
            p_ads = scan_adstock_threshold(recs)
            sea_ex = p_sea.per_episode
            rows[lab] = {
                "season": {"kind": p_sea.kind,
                           "decided": p_sea.decided,
                           "period_star": sea_ex.get("period_star"),
                           "amp_hat": sea_ex.get("amp_hat"),
                           "gain": round(p_sea.gain, 4)},
                "break3": {"kind": p_brk.kind,
                           "decided": p_brk.decided,
                           "break_at": p_brk.break_at,
                           "gain": round(p_brk.gain, 4)},
                "adstock": {"kind": p_ads.kind,
                            "decided": p_ads.decided,
                            "decay": p_ads.per_episode.get(
                                "decay_star"),
                            "gain": round(p_ads.gain, 4)}}
            print(f"[s{s} {lab}] season={p_sea.kind}/"
                  f"{p_sea.decided} "
                  f"P={sea_ex.get('period_star')} | "
                  f"break3={p_brk.kind}/{p_brk.decided}@"
                  f"{p_brk.break_at} | adstock={p_ads.kind}/"
                  f"{p_ads.decided}", flush=True)
        report["seeds"][s] = rows

    def promotes(s, lab, scan, kind):
        r = report["seeds"][s][lab][scan]
        return r["decided"] == "promote" and r["kind"] == kind

    n_seeds = len(args.seeds)
    need = (n_seeds * 2 + 2) // 3          # >=2/3 of seeds
    sea_ok = sum(
        1 for lab in SEASON_CELLS
        if sum(promotes(s, lab, "season", "season")
               for s in args.seeds) >= need)
    thr_ok = sum(
        1 for lab in THR_CELLS
        if sum(promotes(s, lab, "break3", "threshold")
               for s in args.seeds) >= need)
    # confound misattribution: promotes a demand family WRONGLY
    conf_misattr = 0
    for lab in CONFOUND_CELLS:
        for scan, kind in (("season", "season"),
                           ("break3", "threshold"),
                           ("adstock", "adstock")):
            if sum(promotes(s, lab, scan, kind)
                   for s in args.seeds) >= need:
                conf_misattr += 1
                break
    ctrl_bad = sum(
        promotes(s, "control_flat", scan, kind)
        for s in args.seeds
        for scan, kind in (("season", "season"),
                           ("break3", "threshold"),
                           ("adstock", "adstock")))
    all_reject = (sea_ok == 0 and thr_ok == 0
                  and conf_misattr == 0 and ctrl_bad == 0)
    if conf_misattr:
        verdict = "MISATTRIBUTED"
    elif all_reject:
        verdict = "SCHEMA_GATED"
    elif sea_ok >= 2 and thr_ok >= 2 and ctrl_bad == 0:
        verdict = "TRANSFER_DETECTABLE"
    else:
        verdict = "NOT_DETECTABLE"
    report["verdict"] = {
        "verdict": verdict,
        "season_cells_promoted": f"{sea_ok}/3",
        "threshold_cells_promoted": f"{thr_ok}/3",
        "control_false_promotes": ctrl_bad,
        "confound_cells_misattributed": conf_misattr,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_mech_v27.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
