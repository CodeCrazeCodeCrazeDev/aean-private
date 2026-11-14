"""world-rep-v1 — D2 representation-selection experiment runner.

Fixed decision policy consumes each of five candidate world
representations plus oracle/random/always_wait baselines on paired
seeded EconomyEnv episodes. The decision table is identical across
representation arms, so utility differences are attributable to the
representation — the Directive-2 selection experiment.

Commands: run (execute + write data/world_rep_v1_result.json),
verify (validate audit/world_rep_v1.json + result), show.
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from pathlib import Path

from env.economy import EconomyConfig, EconomyEnv
from ops.world_representation import (REPRESENTATIONS, sanitize_history,
                                       sanitize_state, shift_level)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "audit/world_rep_v1.json"
RESULT = ROOT / "data/world_rep_v1_result.json"
PROTOCOL_ID = "world-rep-v1"

# Canonical action params — fixed for every arm.
PARAMS = {0: [0.4, 0.0, 0.0, 0.0], 3: [0.1, 0.0, 0.0, 0.0],
          5: [0.3, 0.1, 0.0, 0.0], 8: [0.0, 0.0, 0.0, 0.0],
          10: [0.0, 0.0, 0.0, 0.0], 9: [0.0, 0.0, 0.0, 0.0]}
REP_ARMS = ["relational_snapshot", "event_log", "temporal_graph",
            "statistical_state", "latent_wm"]
BASELINE_ARMS = ["oracle", "always_wait", "random"]
HORIZON = 24


def decide(level: str, cash: float, burn: float,
           response: str = "pivot") -> int:
    """The ONE fixed policy — identical across every representation arm.

    response: 'pivot' (predeclared A — strong->PIVOT) or 'price'
    (predeclared ablation B — both levels -> PRICE only)."""
    if 0 < cash < 3.0 * burn:
        return 5                                  # RAISE (survival)
    if level == "strong":
        return 8 if response == "pivot" else 0    # PIVOT or PRICE
    if level == "weak":
        return 0                                  # PRICE modest cut
    return 10                                     # WAIT / maintain


def run_episode(arm: str, seed: int, horizon: int = HORIZON,
                response: str = "pivot") -> dict:
    env = EconomyEnv(EconomyConfig(horizon_months=horizon, seed=seed))
    env.reset()
    repr_obj = REPRESENTATIONS[arm]() if arm in REPRESENTATIONS else None
    rng = random.Random(seed * 7919 + len(arm))
    cum_reward, det_cost = 0.0, 0.0
    true_shift_months, detect_months = [], []
    steps = 0
    while True:
        if repr_obj is not None:
            repr_obj.update(sanitize_state(env.state),
                            sanitize_history(env.trajectory))
        if arm == "oracle":
            traj = env.trajectory
            level = ("strong" if len(traj) >= 2 and
                     traj[-1]["regime"] != traj[-2]["regime"] else "none")
        elif arm == "always_wait":
            level = "none"
        elif arm == "random":
            level = rng.choice(["none", "weak", "strong"])
        elif repr_obj is not None:
            level = shift_level(repr_obj.shift_score())
        else:
            level = "none"
        action = 10 if arm == "always_wait" else decide(
            level, env.state.cash, env.state.burn, response)
        prev_regime = env.regime
        state, reward, done, info = env.step(action, PARAMS[action])
        steps += 1
        cum_reward += reward
        if env.regime != prev_regime:
            true_shift_months.append(env.state.month)
        if level in ("weak", "strong"):
            detect_months.append(env.state.month)
        if done:
            break
    if repr_obj is not None:
        det_cost = repr_obj.cost_ms()
    latencies = []
    for sm in true_shift_months:
        later = [m for m in detect_months if m >= sm]
        if later:
            latencies.append(min(later) - sm)
    fp = [m for m in detect_months
          if not any(sm <= m <= sm + 3 for sm in true_shift_months)]
    return {
        "arm": arm, "seed": seed, "steps": steps,
        "utility": cum_reward,
        "final_valuation": env.trajectory[-1]["val"] if env.trajectory else 0,
        "death": env.trajectory[-1]["death"] if env.trajectory else None,
        "true_shifts": len(true_shift_months),
        "detections": len(detect_months),
        "false_positive_detections": len(fp),
        "mean_detection_latency": (sum(latencies) / len(latencies)
                                   if latencies else None),
        "shifts_detected": len(latencies),
        "feature_cost_ms_total": det_cost,
    }


def run_all(seeds: list[int], episodes_per_seed: int,
            horizon: int = HORIZON, response: str = "pivot") -> dict:
    episodes = []
    for arm in REP_ARMS + BASELINE_ARMS:
        for seed in seeds:
            for ep in range(episodes_per_seed):
                episodes.append(run_episode(
                    arm, seed * 1000 + ep, horizon, response))
    arms = {}
    for arm in REP_ARMS + BASELINE_ARMS:
        rows = [e for e in episodes if e["arm"] == arm]
        utils = [e["utility"] for e in rows]
        lats = [e["mean_detection_latency"] for e in rows
                if e["mean_detection_latency"] is not None]
        arms[arm] = {
            "episodes": len(rows),
            "mean_utility": statistics.fmean(utils),
            "median_utility": statistics.median(utils),
            "death_rate": sum(1 for e in rows if e["death"]) / len(rows),
            "shifts_detected": sum(e["shifts_detected"] for e in rows),
            "true_shifts": sum(e["true_shifts"] for e in rows),
            "false_positives": sum(e["false_positive_detections"]
                                   for e in rows),
            "mean_detection_latency": (statistics.fmean(lats)
                                       if lats else None),
            "mean_feature_cost_ms_per_episode": statistics.fmean(
                e["feature_cost_ms_total"] for e in rows),
        }
    return {"protocol_id": PROTOCOL_ID, "horizon_months": horizon,
            "policy_variant": response,
            "seeds": seeds, "episodes_per_seed": episodes_per_seed,
            "ran_at": time.time(), "arms": arms, "episodes": episodes}


def validate_result(data: dict) -> dict:
    errors = []
    proto = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    if data.get("protocol_id") != PROTOCOL_ID:
        errors.append("result protocol mismatch")
    for arm in proto.get("arms", []):
        aid = arm if isinstance(arm, str) else arm.get("id")
        if aid not in data.get("arms", {}):
            errors.append(f"result missing arm {aid}")
    sel = data.get("selection") or {}
    if "selected_representation" not in sel:
        errors.append("selection decision missing")
    return {"protocol_id": PROTOCOL_ID, "valid": not errors,
            "errors": errors}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "verify", "show"))
    parser.add_argument("--seeds", type=int, nargs="*",
                        default=[11, 23, 37, 41, 53, 67, 71, 89])
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--horizon", type=int, default=HORIZON)
    parser.add_argument("--response", choices=("pivot", "price"),
                        default="pivot")
    args = parser.parse_args(argv)
    if args.command == "run":
        data = run_all(args.seeds, args.episodes, args.horizon,
                       args.response)
        eps = 0.05
        rep_util = {a: data["arms"][a]["mean_utility"]
                    for a in REP_ARMS
                    if a != "latent_wm"}
        best = max(rep_util.values())
        candidates = [a for a, u in rep_util.items()
                      if u >= best - eps * max(abs(best), 1e-9)]
        # simplest representation among near-best wins
        order = ["relational_snapshot", "statistical_state",
                 "event_log", "temporal_graph"]
        selected = next((a for a in order if a in candidates),
                        candidates[0])
        data["selection"] = {
            "rule": "simplest representation within 5% of best "
                    "mean utility (eps=0.05)",
            "selected_representation": selected,
            "best_mean_utility": best,
            "candidates": candidates,
            "oracle_mean_utility": data["arms"]["oracle"]["mean_utility"],
            "always_wait_mean_utility":
                data["arms"]["always_wait"]["mean_utility"],
        }
        out = ROOT / f"data/world_rep_v1_result_{data['policy_variant']}.json"
        out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(json.dumps({k: data[k] for k in
                          ("protocol_id", "arms", "selection")},
                         indent=2, sort_keys=True)[:4000])
        return 0
    if args.command == "verify":
        results = []
        errors = []
        for variant in ("pivot", "price"):
            path = ROOT / f"data/world_rep_v1_result_{variant}.json"
            if not path.exists():
                errors.append(f"missing result for {variant}")
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            r = validate_result(data)
            errors += [f"{variant}: {e}" for e in r["errors"]]
            results.append({"variant": variant, "valid": r["valid"]})
        ok = not errors
        print(json.dumps({"protocol_id": PROTOCOL_ID, "valid": ok,
                          "variants": results, "errors": errors},
                         indent=2, sort_keys=True))
        return 0 if ok else 1
    path = ROOT / f"data/world_rep_v1_result_{args.response}.json"
    print(json.dumps(json.loads(path.read_text(encoding="utf-8")),
                     indent=2, sort_keys=True)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
