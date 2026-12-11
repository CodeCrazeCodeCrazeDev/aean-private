"""Decision-relevant Model-Carving screen on counterfactual action ordering.

Protocol `ranker-carve-ordering-v1` (frozen 2026-12-07 before any result):
under the same fixed pairwise-ordering objective used by
`ranker-arch-ordering-v1`, do the measured carve=True structural mechanisms
(gated rms-normalized writes + bounded dense depth connections) improve a
capacity-matched LoopTF action-ranking substrate?

Arms:
  gru128_tokens       — 105k-param token-sequence GRU (current baseline)
  looptf64_control    — ~107k LoopTF token substrate, carve=False
  looptf64_carve      — identical substrate and parameter set, carve=True

This is still a head-level screen, not canonical decision authority. It is
mechanism attribution, not a donor-removal test: the carving pressure and
component-removal schedule cannot operate inside this CPU-scale protocol.

Predeclared falsifiers:
  * Architecture challenge: carve arm must beat gru128_tokens by >= +0.05
    held-out pairwise sign accuracy on >=2/3 fresh seeds, mean gain >= +0.05,
    with held-out reward-MSE ratio <=1.25 on every seed.
  * Mechanism attribution: carve arm must beat looptf64_control by >= +0.02
    held-out sign accuracy on >=2/3 fresh seeds, mean delta >= +0.02, with
    reward-MSE ratio <=1.25 on every seed.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_carve_ordering.py --smoke
  PYTHONPATH=. python scripts/ranker_carve_ordering.py --resume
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

PROTOCOL_ID = "ranker-carve-ordering-v1"
BASE_ARM = "gru128_tokens"
CONTROL_ARM = "looptf64_control"
CARVE_ARM = "looptf64_carve"
TRAIN_SEEDS = [6404, 6505, 6606]
EVAL_SEED = 830001
MECHANISM_GAIN = 0.02

ARMS = {
    BASE_ARM: dict(rao.ARMS[BASE_ARM]),
    CONTROL_ARM: {"kind": "looptf", "hidden": 64, "input": "token",
                  "role": "capacity-matched loop-transformer control"},
    CARVE_ARM: {"kind": "looptf_carve", "hidden": 64, "input": "token",
                "role": "Model-Carving structural mechanisms"},
}


def mechanism_summary(records: list, seeds: list) -> dict:
    def rec(seed, arm):
        for r in records:
            if r["seed"] == seed and r["arm"] == arm:
                return r
        return None

    rows = []
    for seed in seeds:
        base, arm = rec(seed, CONTROL_ARM), rec(seed, CARVE_ARM)
        if base is not None and arm is not None:
            rows.append({
                "seed": seed,
                "sign_acc_gain": (arm["heldout_sign_acc"]
                                  - base["heldout_sign_acc"]),
                "reward_mse_ratio": (arm["heldout_reward_mse"]
                                     / max(base["heldout_reward_mse"],
                                           1e-12)),
                "control_sign_acc": base["heldout_sign_acc"],
                "carve_sign_acc": arm["heldout_sign_acc"],
            })
    gains = [r["sign_acc_gain"] for r in rows]
    ratios = [r["reward_mse_ratio"] for r in rows]
    passed = (len(rows) == len(seeds)
              and sum(g >= MECHANISM_GAIN for g in gains)
              >= max(1, (2 * len(seeds)) // 3)
              and statistics.mean(gains) >= MECHANISM_GAIN
              and all(r <= rao.MAX_REWARD_MSE_RATIO for r in ratios))
    return {"reference_arm": CONTROL_ARM, "candidate_arm": CARVE_ARM,
            "rows": rows,
            "mean_sign_acc_gain": statistics.mean(gains) if gains else None,
            "reward_mse_ratios": ratios,
            "mechanism_supported": passed}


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
    ap.add_argument("--out", default="data/ranker_carve_ordering.json")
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
        if args.out == "data/ranker_carve_ordering.json":
            args.out = "data/ranker_carve_ordering_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-07",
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
            "carve promising iff sign-acc gain >= +0.05 on >=2/3 seeds, "
            "mean gain >= +0.05, and heldout reward-MSE ratio <= 1.25"),
        "mechanism_falsifier": (
            f"carve-vs-control delta >= +{MECHANISM_GAIN} on >=2/3 seeds, "
            f"mean delta >= +{MECHANISM_GAIN}, reward-MSE ratio <= 1.25"),
        "scope": "head-level synthetic-economy screen; not canonical promotion",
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
    final["mechanism"] = (mechanism_summary(records, seeds)
                          if CONTROL_ARM in arm_names
                          and CARVE_ARM in arm_names else None)
    carve_vs_gru = final["comparisons"].get(CARVE_ARM, {})
    if (final.get("mechanism") or {}).get("mechanism_supported") and \
            carve_vs_gru.get("head_level_promising"):
        verdict = "CARVE_SUPPORTED_HEAD_LEVEL"
    elif (final.get("mechanism") or {}).get("mechanism_supported"):
        verdict = "CARVE_MECHANISM_SUPPORTED_SUBSTRATE_ONLY"
    elif (final["comparisons"].get(CONTROL_ARM, {})
          .get("head_level_promising")):
        verdict = "LOOPTF_SUBSTRATE_PROMISING_CARVE_NOT_SUPPORTED"
    else:
        verdict = "CARVE_NOT_SUPPORTED_HEAD_LEVEL"
    final["verdict"] = verdict
    final["honest_note"] += (
        " carve=True tests gated writes plus bounded dense connections only; "
        "donor pressure/removal is not exercised.")
    rao.atomic_write(out, final)
    print("\n==== RANKER CARVE ORDERING ====")
    for arm, comp in final["comparisons"].items():
        print(f"  {arm}: mean gain {comp['mean_sign_acc_gain']:+.3f} "
              f"promising={comp['head_level_promising']}")
    if final.get("mechanism"):
        print(f"  mechanism mean gain "
              f"{final['mechanism']['mean_sign_acc_gain']:+.3f} "
              f"supported={final['mechanism']['mechanism_supported']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
