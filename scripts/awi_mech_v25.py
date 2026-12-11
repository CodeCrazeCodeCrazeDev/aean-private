"""awi-mech-v25: THRESHOLD fingerprint — a new mechanism class.

The awi-mech arc (v1-v24) mapped one fingerprint family: transport
lag (arrived_t = flow_{t-D}) across warehouse and economy. This is
the first probe of a second class: a REGIME threshold — demand
capacity switches mu_lo -> mu_hi once hidden installed base crosses
K (reputation cliff). Detector: awi.funnel_scan.scan_demand_break —
pooled two-segment existence test + paired per-episode vote between
the customers-axis and week-axis breaks.

The confound is identifiability: under affine customer growth,
customers ~ a*week, so a reputation cliff and a calendar demand
step are the same picture on one episode. They separate only across
episodes with spend-rate variation — the probe uses a per-episode
constant rate drawn per episode so crossing weeks disperse while
the customers-axis break stays at K.

Protocol (predeclared in RESEARCH_DECISION_LOG):
- 7 cells x 3 seeds x 8 episodes, horizon 30, funnel ontology.
- Cells: control_flat | threshold_k40 | threshold_k60 |
  threshold_noisy | threshold_weak | week_step_10 | week_step_16.
Verdicts:
  THRESHOLD_DETECTABLE — >=3 of 4 threshold cells promote
      kind="threshold" on >=2/3 seeds; control_flat never
      promotes; no week_step cell ever promotes "threshold".
  MISATTRIBUTED — any week_step cell promotes "threshold" on
      >=2/3 seeds (the causal-axis test fails).
  NOT_DETECTABLE — otherwise (threshold cells defer/reject or
      split ambiguous).
"""
import argparse
import json
import random
import time

from env.funnel import FunnelConfig, FunnelEnv
from awi.funnel_scan import scan_demand_break

PROTOCOL = "awi-mech-v25"
RATES = [4.0, 6.0, 9.0, 14.0, 20.0]

BASE = dict(demand_mu=12.0, demand_sd=2.0, pipeline_delay=2,
            lead_cost=2.0, signup_value=6.0, start_cash=400.0)

CELLS = {
    "control_flat":    {},
    "threshold_k40":   dict(demand_threshold=40.0, demand_mu_hi=30.0),
    "threshold_k60":   dict(demand_threshold=60.0, demand_mu_hi=26.0),
    "threshold_noisy": dict(demand_threshold=40.0, demand_mu_hi=30.0,
                            demand_sd=5.0),
    "threshold_weak":  dict(demand_threshold=40.0, demand_mu_hi=18.0),
    "week_step_10":    dict(demand_step_week=10, demand_step_mu=30.0),
    "week_step_16":    dict(demand_step_week=16, demand_step_mu=28.0),
}
THRESHOLD_CELLS = ["threshold_k40", "threshold_k60",
                   "threshold_noisy", "threshold_weak"]
STEP_CELLS = ["week_step_10", "week_step_16"]


def collect(cfg, episodes, seed):
    """Per-episode constant spend rate (decorrelates crossing week
    from customers across episodes)."""
    recs = []
    for e in range(episodes):
        env = FunnelEnv(FunnelConfig(
            **{**cfg.__dict__, "seed": cfg.seed + e}))
        rate = random.Random(seed * 100 + e).choice(RATES)
        env.reset()
        while True:
            _, _, done, rec = env.step(rate)
            recs.append(dict(rec, episode=e))
            if done:
                break
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=30)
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
            cfg = FunnelConfig(seed=s, weeks=args.horizon,
                               **{**BASE, **over})
            recs = collect(cfg, args.episodes, s)
            p = scan_demand_break(recs)
            rows[lab] = {
                "kind": p.kind, "decided": p.decided,
                "break_at": p.break_at, "axis": p.axis,
                "gain": round(p.gain, 4),
                "gain_other": round(p.gain_other, 4),
                "votes": [p.spread, p.spread_other],
                "err": round(p.err, 2), "err0": round(p.err0, 2)}
            print(f"[s{s} {lab}] {p.kind}/{p.decided} "
                  f"break={p.break_at} gain={p.gain:.3f} "
                  f"votes={p.spread:.0f}v{p.spread_other:.0f}")
        report["seeds"][s] = rows

    def promotes(s, lab, kinds):
        r = report["seeds"][s][lab]
        return r["decided"] == "promote" and r["kind"] in kinds

    # verdict accounting
    n_seeds = len(args.seeds)
    need = (n_seeds * 2 + 2) // 3          # >=2/3 of seeds
    thr_ok = sum(
        1 for lab in THRESHOLD_CELLS
        if sum(promotes(s, lab, ("threshold",))
               for s in args.seeds) >= need)
    ctrl_bad = sum(promotes(s, "control_flat",
                            ("threshold", "time_step"))
                   for s in args.seeds)
    step_misattr = sum(
        1 for lab in STEP_CELLS
        if sum(promotes(s, lab, ("threshold",))
               for s in args.seeds) >= need)
    if step_misattr:
        verdict = "MISATTRIBUTED"
    elif thr_ok >= 3 and ctrl_bad == 0:
        verdict = "THRESHOLD_DETECTABLE"
    else:
        verdict = "NOT_DETECTABLE"
    report["verdict"] = {
        "verdict": verdict,
        "threshold_cells_promoted": f"{thr_ok}/4",
        "control_false_promotes": ctrl_bad,
        "step_cells_misattributed": step_misattr,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_mech_v25.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
