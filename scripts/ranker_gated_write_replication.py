"""Independent replication of the GRU recurrent gated-write result.

Protocol `ranker-gated-write-replication-v1` (frozen 2026-12-07 before
any result): `ranker-gated-write-v1` found head-level support for the
0.1-init gated write, but both gated variants regressed on one of three
fresh seeds. This protocol tests the strongest challenger (`gru128_gate01`)
against the ordinary GRU on untouched train/eval seeds.

Predeclared replication rule: `gru128_gate01` replicates only if it beats
`gru128_tokens` by >= +0.05 held-out pairwise sign accuracy on >=2/3
fresh seeds, mean gain >= +0.05, with reward-MSE ratio <=1.25 on every
seed. A failure retains `gru128_tokens` as the head-level architecture.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_gated_write_replication.py --smoke
  PYTHONPATH=. python scripts/ranker_gated_write_replication.py --resume
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ranker_arch_ordering as rao
from ranker_gated_write_ordering import ARMS as GW_ARMS

PROTOCOL_ID = "ranker-gated-write-replication-v1"
BASE_ARM = "gru128_tokens"
CHALLENGER = "gru128_gate01"
TRAIN_SEEDS = [9701, 9802, 9903]
EVAL_SEED = 1130001

ARMS = {BASE_ARM: dict(GW_ARMS[BASE_ARM]),
        CHALLENGER: dict(GW_ARMS[CHALLENGER])}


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
    ap.add_argument("--out", default="data/ranker_gated_write_replication.json")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s]
    arm_names = [a for a in args.arms.split(",") if a in ARMS]
    if set(arm_names) != set(ARMS):
        raise SystemExit(f"replication requires both arms: {sorted(ARMS)}")
    if args.smoke:
        seeds = seeds[:1]
        args.episodes_per_cfg = 1
        args.eval_episodes_per_cfg = 1
        args.epochs = 1
        if args.out == "data/ranker_gated_write_replication.json":
            args.out = "data/ranker_gated_write_replication_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-07",
        "replicates": "ranker-gated-write-v1",
        "train_seeds": seeds, "eval_seed": args.eval_seed,
        "episodes_per_cfg": args.episodes_per_cfg,
        "eval_episodes_per_cfg": args.eval_episodes_per_cfg,
        "horizon": args.horizon, "epochs": args.epochs,
        "n_alt": args.n_alt, "cf_depth": args.cf_depth,
        "rank_weight": rao.RANK_WEIGHT,
        "configs": ["base", "tom2", "citizens64"],
        "held_out_of_training": "shifted_both",
        "arms": ARMS,
        "base_arm": BASE_ARM,
        "replication_rule": (
            "replicates iff challenger sign-acc gain >= +0.05 on >=2/3 "
            "fresh seeds, mean gain >= +0.05, and heldout reward-MSE "
            "ratio <=1.25 on every seed"),
        "scope": "independent head-level replication only; no architecture "
                 "promotion without paired decision-level evidence",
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
    rep = final["comparisons"][CHALLENGER]
    final["replicated"] = bool(rep["head_level_promising"])
    final["verdict"] = (
        "GATED_WRITE_REPLICATED_HEAD_LEVEL" if final["replicated"]
        else "GATED_WRITE_REPLICATION_FAILED_HEAD_LEVEL")
    final["honest_note"] += (
        " Replication applies to the head-level ordering endpoint only; "
        "closed-loop decision utility remains untested.")
    rao.atomic_write(out, final)
    print("\n==== RANKER GATED WRITE REPLICATION ====")
    print(f"  mean gain {rep['mean_sign_acc_gain']:+.3f}, "
          f"seeds {rep['seeds_meeting_gain']}/3, "
          f"reward_mse {rep['reward_mse_ratios']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
