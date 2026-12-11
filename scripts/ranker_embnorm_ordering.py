"""Transfer the isolated Inkling embedding-RMSNorm mechanism into the GRU.

Protocol `ranker-embnorm-ordering-v1` (frozen 2026-12-07 before any result):
ranker-inkling-ordering-v1 isolated embedding RMSNorm as the only supported
Inkling mechanism inside the non-competitive LoopTF ranker (+0.0476 mean
sign accuracy versus the identical control). This experiment tests whether
the same pre-recurrent input-calibration mechanism transfers to the current
competitive token-sequence GRU substrate.

Arms:
  gru128_tokens       — current 105k token-sequence GRU baseline
  gru128_embnorm      — same GRU plus RMSNorm after token embedding

Adaptation: each token embedding is RMS-normalized immediately after lookup
and before it enters the GRU. The GRU, heads, labels, and readout are
unchanged. The mechanism adds exactly `emb_dim` parameters.

Predeclared falsifier: the challenger is head-level promising only if it
beats gru128_tokens by >= +0.05 held-out pairwise sign accuracy on >=2/3
fresh seeds, mean gain >= +0.05, with reward-MSE ratio <=1.25 on every
seed. Otherwise the ordinary GRU remains the provisional ordering
architecture.

This is a head-level mechanism transfer only; a positive result must still
pass paired decision-level evaluation before any architecture claim.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_embnorm_ordering.py --smoke
  PYTHONPATH=. python scripts/ranker_embnorm_ordering.py --resume
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ranker_arch_ordering as rao

PROTOCOL_ID = "ranker-embnorm-ordering-v1"
BASE_ARM = "gru128_tokens"
CHALLENGER_ARM = "gru128_embnorm"
TRAIN_SEEDS = [19107, 19208, 19309]
EVAL_SEED = 191001

ARMS = {
    BASE_ARM: dict(rao.ARMS[BASE_ARM]),
    CHALLENGER_ARM: {"kind": "gru_embnorm", "hidden": 128,
                     "input": "token",
                     "role": "RMSNorm after token embedding"},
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
    ap.add_argument("--out", default="data/ranker_embnorm_ordering.json")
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
        if args.out == "data/ranker_embnorm_ordering.json":
            args.out = "data/ranker_embnorm_ordering_smoke.json"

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
        final["verdict"] = ("EMBEDDING_RMSNORM_SUPPORTED_HEAD_LEVEL: "
                            + ",".join(promising))
    else:
        final["verdict"] = "EMBEDDING_RMSNORM_NOT_SUPPORTED_HEAD_LEVEL"
    final["honest_note"] += (
        " Embedding RMSNorm is an input-calibration mechanism only; this "
        "ordering result grants no closed-loop decision authority.")
    rao.atomic_write(out, final)
    print("\n==== RANKER EMBED-NORM ORDERING ====")
    for arm, comp in final["comparisons"].items():
        print(f"  {arm}: mean gain {comp['mean_sign_acc_gain']:+.3f} "
              f"promising={comp['head_level_promising']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
