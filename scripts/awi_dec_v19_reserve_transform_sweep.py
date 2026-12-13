"""awi-dec-v19-reserve-transform-sweep.

Frozen development/holdout sweep of the economy settle-lag reserve
transform. The detector is not the object of this experiment; the open
question from awi-dec-v4/v5/v8 is whether any deterministic promote-gated
reserve rule generalizes across disjoint seeds without post-hoc tuning.

Transform under test:
    engage only on promoted scan_settle_lag detections
    reserve = (fraction * effective_lag + runway_floor) * burn
    effective_lag = D_hat                    when clip_mode == "none"
                    min(D_hat, months_left)  when clip_mode == "horizon"

The grid, seeds, selection rule and confirmation gates are predeclared in
NEURAL_ARCHITECTURE_RESEARCH/EXPERIMENT_MANIFEST.json. Synthetic diagnostic
only; a passing deterministic transform is a stronger baseline, not neural
or real-world economic evidence.
"""
import argparse
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import awi_dec_v2 as v2
import awi_dec_v4 as v4
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes

PROTOCOL = "awi-dec-v19-reserve-transform-sweep"
SPEND_ACTIONS = v2.SPEND_ACTIONS
FRACTIONS = [0.0, 0.25, 0.5, 0.75, 1.0]
CLIP_MODES = ["none", "horizon"]
DEV_SEEDS = [5101, 5202, 5303, 5404]
HOLDOUT_SEEDS = [8101, 8202, 8303, 8404]
CELLS = {"control_d0": 0, "d4": 4, "d6": 6}
WARMS = [1, 3]
NONCONTROL_KEYS = ["d4/warm1", "d4/warm3", "d6/warm1", "d6/warm3"]
CONTROL_KEYS = ["control_d0/warm1", "control_d0/warm3"]
MIN_DELTA_BAR = -0.02
CONTROL_BAR = 0.05
DETECTOR_EXACT_RATE_BAR = 0.75


class ArmReserveSweep(v4.ArmV4):
    """Promote-gated reserve with frozen fraction/clip parameters."""

    def __init__(self, cfg, warm_eps, pol_seed, fraction, clip_mode):
        super().__init__("sweep", cfg, warm_eps, pol_seed)
        self.fraction = fraction
        self.clip_mode = clip_mode
        self.months_left = 0

    def _reserve(self, s) -> float:
        d = self.d_hat if getattr(self, "_promoted", False) else 0
        if self.clip_mode == "horizon":
            d = min(d, self.months_left)
        return (self.fraction * d + self.cfg.runway_floor_months) * max(
            s.burn, 1e-3)

    def decide(self, env):
        self.months_left = max(0, self.cfg.horizon_months - env.state.month)
        return super().decide(env)


def arm_id(fraction, clip_mode):
    return f"f{fraction:g}_{clip_mode}"


def run_arm_sweep(cfg, seed, episodes, warm_eps, fraction, clip_mode):
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    arm = ArmReserveSweep(cfg, warm_eps, pol_seed=seed * 31 + 7,
                          fraction=fraction, clip_mode=clip_mode)
    axes_rng = random.Random(seed)
    totals = []
    deaths = 0
    for _ in range(episodes):
        env.reset(axes=sample_axes(axes_rng))
        arm.new_episode()
        total = 0.0
        for t in range(cfg.horizon_months):
            a, p = arm.decide(env)
            cash_t = env.state.cash
            _, r, done, info = env.step(a, p)
            arm.observe({
                "t": t, "revenue": env.state.revenue,
                "cash_t": cash_t, "cash_next": env.state.cash,
                "burn_next": env.state.burn,
                "spend": (cash_t * p[0] if a in SPEND_ACTIONS
                          and not info.get("gated") else 0.0),
                "action": a, "gated": bool(info.get("gated"))})
            total += r
            if done:
                break
        deaths += int(env.state.cash <= 0)
        totals.append(total)
    gated_rate = (arm.n_gated / arm.n_spend) if arm.n_spend else 0.0
    return {"rewards": totals, "first_lag": arm.first_lag,
            "final_d_hat": arm.d_hat, "deaths": deaths,
            "gated_rate": gated_rate, "n_spend": arm.n_spend}


def mean_se(vals):
    mean = statistics.mean(vals)
    se = (statistics.stdev(vals) / math.sqrt(len(vals))
          if len(vals) > 1 else float("nan"))
    return {"mean": mean, "se": se, "n": len(vals), "seed_values": vals}


def run_phase(cfg_by_cell, seeds, episodes, warms, phase):
    out = {"seeds": seeds, "cells": {}, "arms": {}}
    blind = {}
    for lab, cfg in cfg_by_cell.items():
        blind[lab] = {}
        for seed in seeds:
            rewards, first_lag, deaths, gated = v2.run_arm(
                cfg, False, seed, episodes, 99)
            blind[lab][seed] = {"rewards": rewards, "deaths": deaths,
                                "gated_rate": gated}
        out["cells"][lab] = {"blind_mean_reward": statistics.mean(
            statistics.mean(x["rewards"]) for x in blind[lab].values())}

    for fraction in FRACTIONS:
        for clip in CLIP_MODES:
            aid = arm_id(fraction, clip)
            ares = {"fraction": fraction, "clip_mode": clip, "cells": {}}
            for lab, cfg in cfg_by_cell.items():
                for warm in warms:
                    seed_stats = []
                    diag = {"death_rate": [], "gated_rate": [],
                            "final_d_hat": {}, "exact_d_hat_rate": None}
                    for seed in seeds:
                        r = run_arm_sweep(cfg, seed, episodes, warm,
                                          fraction, clip)
                        deltas = [a - b for a, b in zip(
                            r["rewards"], blind[lab][seed]["rewards"])]
                        seed_stats.append(statistics.mean(deltas))
                        diag["death_rate"].append(r["deaths"] / episodes)
                        diag["gated_rate"].append(r["gated_rate"])
                        diag["final_d_hat"][str(seed)] = r["final_d_hat"]
                    true_d = cfg.settle_delay_months
                    if true_d:
                        diag["exact_d_hat_rate"] = statistics.mean(
                            int(v == true_d)
                            for v in diag["final_d_hat"].values())
                    key = f"{lab}/warm{warm}"
                    ares["cells"][key] = {
                        "delta_per_ep": mean_se(seed_stats),
                        "death_rate_mean": statistics.mean(diag["death_rate"]),
                        "gated_rate_mean": statistics.mean(diag["gated_rate"]),
                        "final_d_hat": diag["final_d_hat"],
                        "exact_d_hat_rate": diag["exact_d_hat_rate"],
                    }
                    print(f"[{phase} {aid} {key}] "
                          f"delta/ep={ares['cells'][key]['delta_per_ep']['mean']:+.3f}",
                          flush=True)
            out["arms"][aid] = ares
    return out


def noncontrol_stats(phase_out):
    stats = {}
    for aid, ares in phase_out["arms"].items():
        vals = [ares["cells"][k]["delta_per_ep"]["mean"]
                for k in NONCONTROL_KEYS]
        stats[aid] = {"min_noncontrol": min(vals),
                      "pooled_noncontrol": statistics.mean(vals),
                      "values": dict(zip(NONCONTROL_KEYS, vals))}
    return stats


def select_arm(dev_out):
    stats = noncontrol_stats(dev_out)
    def key(aid):
        arm = dev_out["arms"][aid]
        return (stats[aid]["min_noncontrol"],
                stats[aid]["pooled_noncontrol"],
                -arm["fraction"],
                1 if arm["clip_mode"] == "horizon" else 0,
                tuple(-ord(c) for c in aid))
    ordered = sorted(stats, key=key, reverse=True)
    return ordered[0], stats, key(ordered[0])


def arm_passes_holdout(arm_cells):
    noncontrol_ok = all(
        arm_cells[k]["delta_per_ep"]["mean"] >= MIN_DELTA_BAR
        for k in NONCONTROL_KEYS)
    warm3_positive = all(
        arm_cells[f"d{d}/warm3"]["delta_per_ep"]["mean"] > 0
        for d in (4, 6))
    control_ok = all(
        abs(arm_cells[k]["delta_per_ep"]["mean"]) <= CONTROL_BAR
        for k in CONTROL_KEYS)
    return noncontrol_ok and warm3_positive and control_ok, {
        "noncontrol_ok": noncontrol_ok,
        "warm3_positive": warm3_positive,
        "control_ok": control_ok,
    }


def detector_sanity(dev_out):
    ref = arm_id(1.0, "horizon")
    out = {}
    for key in NONCONTROL_KEYS:
        out[key] = dev_out["arms"][ref]["cells"][key]["exact_d_hat_rate"]
    return out


def classify(dev_out, holdout_out, selected):
    det = detector_sanity(dev_out)
    detector_invalid = any((r is None or r < DETECTOR_EXACT_RATE_BAR)
                           for r in det.values())
    control_drifts = []
    for aid, ares in dev_out["arms"].items():
        vals = [abs(ares["cells"][k]["delta_per_ep"]["mean"])
                for k in CONTROL_KEYS]
        control_drifts.append(statistics.mean(vals))
    systemic_control_invalid = statistics.mean(control_drifts) > CONTROL_BAR
    selected_pass, selected_gates = arm_passes_holdout(
        holdout_out["arms"][selected]["cells"])
    passing = [aid for aid, ares in holdout_out["arms"].items()
               if arm_passes_holdout(ares["cells"])[0]]
    details = {
        "selected_arm": selected,
        "selected_pass_gates": selected_gates,
        "heldout_passing_arms_diagnostic_only": passing,
        "detector_exact_rates_reference": det,
        "detector_invalid": detector_invalid,
        "mean_abs_control_drift_across_grid": statistics.mean(control_drifts),
        "systemic_control_invalid": systemic_control_invalid,
    }
    if detector_invalid or systemic_control_invalid:
        return "CONTROL_OR_DETECTOR_INVALID", details
    if selected_pass:
        return "RESERVE_TRANSFORM_CLOSED_HELDOUT", details
    if passing:
        return "DEV_SELECTION_OVERFIT", details
    return "TRADE_OFF_REAL_HELDOUT", details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--out", default="data/awi_dec_v19_reserve_transform_sweep.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    dev_seeds = list(DEV_SEEDS)
    holdout_seeds = list(HOLDOUT_SEEDS)
    if args.smoke:
        dev_seeds = dev_seeds[:1]
        holdout_seeds = holdout_seeds[:1]
        args.episodes = 2
        if args.out == "data/awi_dec_v19_reserve_transform_sweep.json":
            args.out = "data/awi_dec_v19_reserve_transform_sweep_smoke.json"

    protocol = {
        "id": PROTOCOL + ("-smoke" if args.smoke else ""),
        "cells": CELLS,
        "warm_eps": WARMS,
        "horizon_months": 24,
        "episodes_per_seed": args.episodes,
        "development_seeds": dev_seeds,
        "holdout_seeds": holdout_seeds,
        "grid": {"reserve_fraction": FRACTIONS, "clip_mode": CLIP_MODES},
        "selection_rule": "development-only maximin non-control delta; ties by pooled mean, smaller fraction, horizon clip, lexicographic id",
        "confirmation_rule": "selected arm min non-control >= -0.02, positive d4/d6 warm3, |control| <= 0.05 on held-out seeds",
        "detector_reference": arm_id(1.0, "horizon"),
        "scope": "synthetic deterministic baseline transform audit; no neural training or qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)
    t0 = time.time()
    cfg_by_cell = {lab: EconomyConfig(horizon_months=24,
                                      settle_delay_months=d)
                   for lab, d in CELLS.items()}
    dev = run_phase(cfg_by_cell, dev_seeds, args.episodes, WARMS, "dev")
    holdout = run_phase(cfg_by_cell, holdout_seeds, args.episodes, WARMS,
                        "holdout")
    selected, dev_stats, selection_key = select_arm(dev)
    holdout_stats = noncontrol_stats(holdout)
    if args.smoke:
        verdict = "SMOKE_PLUMBING_ONLY"
        details = {"selected_arm": selected}
    else:
        verdict, details = classify(dev, holdout, selected)
    report = {
        "protocol": protocol,
        "development": dev,
        "holdout": holdout,
        "development_selection": {
            "selected_arm": selected,
            "selection_key": selection_key,
            "arm_stats": dev_stats,
        },
        "holdout_arm_stats": holdout_stats,
        "classification_details": details,
        "verdict": verdict,
        "wall_seconds": time.time() - t0,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "final": not args.smoke,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({"selected_arm": selected, "verdict": verdict,
                      "wall_seconds": report["wall_seconds"],
                      "out": args.out}, indent=1))


if __name__ == "__main__":
    main()
