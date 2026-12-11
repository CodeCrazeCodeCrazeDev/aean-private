"""awi-mech-v26: SEASONAL fingerprint — a third mechanism class.

After the lag family (v1-v24) and the threshold family (v25,
dec-v11..v14), this probes a structurally different fingerprint:
PERIODIC demand — mu_t = mu*(1 + amp*sin(2*pi*(t+phi)/P)). The
signature is multi-modal on the calendar axis, which a single
break cannot fit; the confound direction inverts too — here it is
the APERIODIC calendar events (step, threshold ramp) that could
masquerade as low-frequency power.

Detector: awi.funnel_scan.scan_demand_season — per-period linear
fit of (a, b*sin(wt), c*cos(wt)) pooled across episodes
(phase-free via the quadrature pair); the best period must beat
flat AND the best week-break by a margin. Returns amp/phi/mu
estimates for the decision transform (order for next-week
forecast demand through the pipeline delay).

Protocol (predeclared in RESEARCH_DECISION_LOG):
- 8 cells x 3 seeds x 8 episodes, horizon 30, funnel ontology.
- Cells: control_flat | season_p8_a05 | season_p8_a02 (weak) |
  season_p12_a04 | season_p16_a04 (only ~2 cycles in 30wk — edge
  of detectability) | week_step_10 | week_step_16 (aperiodic
  confounds) | threshold_k40 (state-axis confound).
Verdicts:
  SEASON_DETECTABLE — >=3 of 4 season cells promote kind="season"
      on >=2/3 seeds; control_flat never promotes; no confound
      cell promotes "season" on >=2/3 seeds.
  MISATTRIBUTED — any confound cell promotes "season" on >=2/3
      seeds.
  NOT_DETECTABLE — otherwise.
"""
import argparse
import json
import random
import time

from env.funnel import FunnelConfig, FunnelEnv
from awi.funnel_scan import scan_demand_season

PROTOCOL = "awi-mech-v26"
RATES = [4.0, 6.0, 9.0, 14.0, 20.0]

BASE = dict(demand_mu=20.0, demand_sd=2.0, pipeline_delay=2,
            lead_cost=2.0, signup_value=6.0, start_cash=1e6)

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
    "week_step_10":    dict(demand_step_week=10, demand_step_mu=30.0),
    "week_step_16":    dict(demand_step_week=16, demand_step_mu=28.0),
    "threshold_k40":   dict(demand_threshold=40.0, demand_mu_hi=30.0),
}
SEASON_CELLS = ["season_p8_a05", "season_p8_a02",
                "season_p12_a04", "season_p16_a04"]
CONFOUND_CELLS = ["week_step_10", "week_step_16", "threshold_k40"]


def collect(cfg, episodes, seed):
    """Per-episode constant spend rate (same probe convention as
    v25 — demand here is exogenous so any rate works; keeps the
    record shape identical across the program)."""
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
            p = scan_demand_season(recs)
            ex = p.per_episode
            rows[lab] = {
                "kind": p.kind, "decided": p.decided,
                "period_star": ex.get("period_star"),
                "gain": round(p.gain, 4),
                "gain_week": round(p.gain_other, 4),
                "amp_hat": ex.get("amp_hat"),
                "phi_hat": ex.get("phi_hat"),
                "mu_hat": ex.get("mu_hat")}
            print(f"[s{s} {lab}] {p.kind}/{p.decided} "
                  f"P*={ex.get('period_star')} "
                  f"gain={p.gain:.3f} amp={ex.get('amp_hat')}",
                  flush=True)
        report["seeds"][s] = rows

    def promotes(s, lab):
        r = report["seeds"][s][lab]
        return r["decided"] == "promote" and r["kind"] == "season"

    n_seeds = len(args.seeds)
    need = (n_seeds * 2 + 2) // 3          # >=2/3 of seeds
    sea_ok = sum(
        1 for lab in SEASON_CELLS
        if sum(promotes(s, lab) for s in args.seeds) >= need)
    ctrl_bad = sum(promotes(s, "control_flat") for s in args.seeds)
    conf_misattr = sum(
        1 for lab in CONFOUND_CELLS
        if sum(promotes(s, lab) for s in args.seeds) >= need)
    if conf_misattr:
        verdict = "MISATTRIBUTED"
    elif sea_ok >= 3 and ctrl_bad == 0:
        verdict = "SEASON_DETECTABLE"
    else:
        verdict = "NOT_DETECTABLE"
    report["verdict"] = {
        "verdict": verdict,
        "season_cells_promoted": f"{sea_ok}/4",
        "control_false_promotes": ctrl_bad,
        "confound_cells_misattributed": conf_misattr,
        "runtime_s": round(time.time() - t0, 1)}
    print(json.dumps(report["verdict"], indent=2))
    with open("data/awi_mech_v26.json", "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
