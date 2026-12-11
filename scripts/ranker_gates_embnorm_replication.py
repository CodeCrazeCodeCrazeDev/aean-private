"""Model-Carving component isolation on counterfactual action ordering.

Protocol `ranker-gates-embnorm-ordering-v1` (frozen 2026-12-09 before
any result): ranker-carve-isolation-v1 showed looptf64_gates reaches
+0.0445 vs GRU (bar +0.05); ranker-inkling-ordering-v1 showed embed_norm
is the only supported LoopTF ordering component (+0.0476 vs control).
This arm tests the combination. Original docstring below.

Protocol `ranker-carve-isolation-v1` (frozen 2026-12-07 before any result):
ranker-carve-ordering-v1 showed carve=True improves an identical LoopTF
ranker by +0.0543 mean sign accuracy while the substrate still loses to the
GRU. This fresh-seed screen asks which structural component produced that
substrate-scoped gain.

Arms:
  gru128_tokens          — current 105k token-sequence GRU baseline
  looptf64_control       — identical LoopTF ranker, all carve paths off
  looptf64_gates         — gated rms-normalized writes only
  looptf64_connections   — bounded dense depth connections only
  looptf64_both          — both mechanisms (same as carve=True)

Predeclared falsifiers:
  * A mechanism is supported only if it beats looptf64_control by >= +0.02
    held-out sign accuracy on >=2/3 fresh seeds, mean gain >= +0.02, and its
    reward-MSE ratio versus control is <=1.25 on every seed.
  * A challenger earns head-level architecture attention only if it also
    beats gru128_tokens by >= +0.05 on >=2/3 seeds, mean >= +0.05, and its
    reward-MSE ratio versus GRU is <=1.25 on every seed.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_carve_isolation.py --smoke
  PYTHONPATH=. python scripts/ranker_carve_isolation.py --resume
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ranker_arch_ordering as rao

PROTOCOL_ID = "ranker-gates-embnorm-replication-v1"
BASE_ARM = "gru128_tokens"
CONTROL_ARM = "looptf64_control"
TRAIN_SEEDS = [91011, 92012, 93013]
EVAL_SEED = 960001
MECHANISM_GAIN = 0.02

ARMS = {
    BASE_ARM: dict(rao.ARMS[BASE_ARM]),
    CONTROL_ARM: {"kind": "looptf", "hidden": 64, "input": "token",
                  "role": "capacity-matched LoopTF control"},
    "looptf64_gates": {"kind": "looptf_gates", "hidden": 64,
                        "input": "token",
                        "role": "gated writes only"},
    "looptf64_gates_embnorm": {"kind": "looptf_gates_embnorm",
                                "hidden": 64, "input": "token",
                                "role": "gated writes + embedding RMSNorm"},
}


def mechanism_rows(records: list, seeds: list, candidate: str) -> dict:
    def rec(seed, arm):
        return next((r for r in records
                     if r["seed"] == seed and r["arm"] == arm), None)

    rows = []
    for seed in seeds:
        base, arm = rec(seed, CONTROL_ARM), rec(seed, candidate)
        if base is not None and arm is not None:
            rows.append({"seed": seed,
                         "sign_acc_gain": (arm["heldout_sign_acc"]
                                           - base["heldout_sign_acc"]),
                         "reward_mse_ratio": (arm["heldout_reward_mse"]
                                              / max(base["heldout_reward_mse"],
                                                    1e-12)),
                         "control_sign_acc": base["heldout_sign_acc"],
                         "candidate_sign_acc": arm["heldout_sign_acc"]})
    gains = [r["sign_acc_gain"] for r in rows]
    ratios = [r["reward_mse_ratio"] for r in rows]
    supported = (len(rows) == len(seeds)
                 and sum(g >= MECHANISM_GAIN for g in gains)
                 >= max(1, (2 * len(seeds)) // 3)
                 and statistics.mean(gains) >= MECHANISM_GAIN
                 and all(r <= rao.MAX_REWARD_MSE_RATIO for r in ratios))
    return {"reference_arm": CONTROL_ARM, "candidate_arm": candidate,
            "rows": rows,
            "mean_sign_acc_gain": statistics.mean(gains) if gains else None,
            "reward_mse_ratios": ratios, "mechanism_supported": supported}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes-per-cfg", type=int, default=10)
    ap.add_argument("--eval-episodes-per-cfg", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--n-alt", type=int, default=2)
    ap.add_argument("--cf-depth", type=int, default=1)
    ap.add_argument("--seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seed", type=int, default=EVAL_SEED)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--out", default="data/ranker_gates_embnorm_rep.json")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s]
    arm_names = [a for a in args.arms.split(",") if a in ARMS]
    if not arm_names or BASE_ARM not in arm_names:
        raise SystemExit(f"arms must include {BASE_ARM}; valid: {sorted(ARMS)}")
    if args.smoke:
        seeds = seeds[:1]
        args.episodes_per_cfg = 1
        args.eval_episodes_per_cfg = 1
        args.epochs = 1
        if args.out == "data/ranker_gates_embnorm_rep.json":
            args.out = "data/ranker_gates_embnorm_rep_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-09",
        "train_seeds": seeds, "eval_seed": args.eval_seed,
        "episodes_per_cfg": args.episodes_per_cfg,
        "eval_episodes_per_cfg": args.eval_episodes_per_cfg,
        "horizon": args.horizon, "epochs": args.epochs,
        "n_alt": args.n_alt, "cf_depth": args.cf_depth,
        "rank_weight": rao.RANK_WEIGHT,
        "configs": ["base", "tom2", "citizens64"],
        "held_out_of_training": "shifted_both",
        "arms": {a: ARMS[a] for a in arm_names},
        "base_arm": BASE_ARM,
        "architecture_falsifier": (
            "challenger promising iff sign-acc gain >= +0.05 on >=2/3 seeds, "
            "mean gain >= +0.05, heldout reward-MSE ratio <=1.25"),
        "mechanism_falsifier": (
            f"candidate-vs-control delta >= +{MECHANISM_GAIN} on >=2/3 seeds, "
            f"mean delta >= +{MECHANISM_GAIN}, reward-MSE ratio <=1.25"),
        "scope": "head-level synthetic-economy mechanism isolation only",
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    out = Path(args.out)
    records = rao.load_records(out) if args.resume else []
    done = {(r["seed"], r["arm"]) for r in records}

    print("[eval] collecting held-out pairs ...", flush=True)
    eval_tok, _ = rao.collect_mixed_dual(
        args.eval_episodes_per_cfg, args.eval_seed, args.horizon,
        n_alt=args.n_alt, cf_depth=args.cf_depth)
    eval_data = {"token": eval_tok}
    print(f"  heldout cf pairs: {len(eval_tok[1])}", flush=True)

    for seed in seeds:
        print(f"[s{seed}] collecting paired train data ...", flush=True)
        train_tok, _ = rao.collect_mixed_dual(
            args.episodes_per_cfg, seed, args.horizon,
            n_alt=args.n_alt, cf_depth=args.cf_depth)
        train_data = {"token": train_tok}
        print(f"  pairs {len(train_tok[0])}, cf {len(train_tok[1])}",
              flush=True)
        for arm in arm_names:
            if (seed, arm) in done:
                print(f"  skip {arm} (already complete)", flush=True)
                continue
            print(f"  fit {arm} ...", flush=True)
            rec = rao.fit_one_arm(seed, arm, ARMS[arm], train_data,
                                  eval_data, args.epochs, args.horizon)
            records.append(rec)
            done.add((seed, arm))
            rao.atomic_write(out.with_suffix(out.suffix + ".partial"), {
                "protocol": protocol, "records": records, "final": False,
                "note": "partial experiment state; not evidence"})
            print(f"    sign_acc {rec['heldout_sign_acc']:.3f}, "
                  f"reward_mse {rec['heldout_reward_mse']:.4f}, "
                  f"{rec['train_seconds']:.1f}s", flush=True)

    final = rao.summarize(records, seeds, arm_names, protocol)
    final["mechanisms"] = {
        arm: mechanism_rows(records, seeds, arm)
        for arm in arm_names if arm not in (BASE_ARM, CONTROL_ARM)
    }
    supported = [a for a, m in final["mechanisms"].items()
                 if m["mechanism_supported"]]
    promising = [a for a, c in final["comparisons"].items()
                 if c["head_level_promising"]]
    if promising:
        final["verdict"] = "HEAD_LEVEL_CHALLENGER_PROMISING: " + ",".join(
            promising)
    elif supported:
        final["verdict"] = ("COMBO_COMPONENT_SUPPORTED_SUBSTRATE_ONLY: "
                            + ",".join(supported))
    else:
        final["verdict"] = "COMBO_COMPONENT_NOT_SUPPORTED"
    final["honest_note"] += (
        " Component flags isolate behavioral paths; they do not implement "
        "donor pressure/removal or justify LoopTF promotion; the combo arm also isolates nothing about additivity causality beyond this pairing.")
    rao.atomic_write(out, final)
    print("\n==== RANKER CARVE ISOLATION ====")
    for arm, comp in final["comparisons"].items():
        print(f"  {arm}: mean gain {comp['mean_sign_acc_gain']:+.3f} "
              f"promising={comp['head_level_promising']}")
    for arm, mech in final["mechanisms"].items():
        print(f"  mechanism {arm}: mean {mech['mean_sign_acc_gain']:+.3f} "
              f"supported={mech['mechanism_supported']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
