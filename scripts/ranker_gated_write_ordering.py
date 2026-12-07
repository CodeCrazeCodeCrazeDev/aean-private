"""Transfer the isolated carve gated-write mechanism into the GRU ranker.

Protocol `ranker-gated-write-v1` (frozen 2026-12-07 before any result):
ranker-carve-isolation-v1 identified rms-normalized gated writes as the
strongest Model Carving component (+0.1147 over an identical LoopTF
control). This experiment tests whether the mechanism transfers to the
currently competitive token-sequence GRU substrate.

Arms:
  gru128_tokens       — current 105k token-sequence GRU baseline
  gru128_gate0        — same GRU plus a zero-init gated recurrent write
  gru128_gate01       — same GRU plus donor-init 0.1 gated recurrent write

Adaptation: the prior GRU hidden state is the stream z, the final GRU
output is the branch y, and the head reads z + g*(rms(z)/rms(y))*y. This
is mechanism transfer, not a claim that recurrent time is transformer
depth; donor pressure/removal remains outside scope.

Predeclared falsifier: a challenger is head-level promising only if it
beats gru128_tokens by >= +0.05 held-out pairwise sign accuracy on >=2/3
fresh seeds, mean gain >= +0.05, with reward-MSE ratio <=1.25 on every
seed. Otherwise the GRU remains the provisional ordering architecture.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_gated_write_ordering.py --smoke
  PYTHONPATH=. python scripts/ranker_gated_write_ordering.py --resume
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ranker_arch_ordering as rao

PROTOCOL_ID = "ranker-gated-write-v1"
BASE_ARM = "gru128_tokens"
TRAIN_SEEDS = [8401, 8502, 8603]
EVAL_SEED = 1030001

ARMS = {
    BASE_ARM: dict(rao.ARMS[BASE_ARM]),
    "gru128_gate0": {"kind": "gru_gate0", "hidden": 128,
                      "input": "token",
                      "role": "zero-init gated recurrent write"},
    "gru128_gate01": {"kind": "gru_gate01", "hidden": 128,
                       "input": "token",
                       "role": "0.1-init gated recurrent write"},
}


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
    ap.add_argument("--out", default="data/ranker_gated_write_ordering.json")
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
        if args.out == "data/ranker_gated_write_ordering.json":
            args.out = "data/ranker_gated_write_ordering_smoke.json"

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
        "falsifier": (
            "challenger promising iff sign-acc gain >= +0.05 on >=2/3 seeds, "
            "mean gain >= +0.05, heldout reward-MSE ratio <=1.25"),
        "scope": "head-level synthetic-economy mechanism transfer only",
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
    promising = [a for a, c in final["comparisons"].items()
                 if c["head_level_promising"]]
    if promising:
        final["verdict"] = "GATED_WRITE_SUPPORTED_HEAD_LEVEL: " + ",".join(
            promising)
    else:
        final["verdict"] = "GATED_WRITE_NOT_SUPPORTED_HEAD_LEVEL"
    final["honest_note"] += (
        " The gated write is an adapted recurrent-state mechanism; donor "
        "pressure/removal is not exercised.")
    rao.atomic_write(out, final)
    print("\n==== RANKER GATED WRITE ORDERING ====")
    for arm, comp in final["comparisons"].items():
        print(f"  {arm}: mean gain {comp['mean_sign_acc_gain']:+.3f} "
              f"promising={comp['head_level_promising']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
