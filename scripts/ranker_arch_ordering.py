"""Architecture screen for counterfactual action ordering.

Protocol `ranker-arch-ordering-v1` (frozen 2026-12-07 before any result):
under the fixed pairwise-ordering objective that previously passed the
head-level gate at rank_weight=0.6, which input/representation architecture
orders held-out counterfactual actions best?

Arms:
  gru128_tokens      â€” 105k-param token-sequence GRU (current baseline)
  mlp128_tokens      â€” legacy 39k orderless token pool (diagnostic)
  mlp704_tokens      â€” ~104k capacity-matched orderless token pool
  cont128_features   â€” 105k continuous-feature GRU (quantization control)

This is a head-level screen only. A positive challenger does **not** earn
canonical or operator authority; it only earns the right to be tested in a
paired decision-level protocol. The comparison uses identical environment
actions/rewards for token and continuous inputs by recording both
observation representations at each environment step.

Predeclared falsifier: a challenger is head-level promising only if its
held-out pairwise sign-accuracy gain over `gru128_tokens` is >= +0.05 on
at least 2/3 fresh training seeds, mean gain is >= +0.05, and its held-out
reward-MSE ratio versus the GRU is <= 1.25 on every seed. Otherwise the
GRU remains the provisional ordering architecture and the challenger is
rejected at this screen.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_arch_ordering.py --smoke
  PYTHONPATH=. python scripts/ranker_arch_ordering.py --resume
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))

import torch

from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv, with_action
from env.generation import sample_axes
from env.trace import action_grid
from env.trajectories import scripted_founder
from eval.baselines import rules_policy
from training.ranker_pretrain import pretrain_ranker_pairwise
from training.wm_pretrain import _cf_rollout
import ranker_ordering as ro

torch.set_num_threads(1)

PROTOCOL_ID = "ranker-arch-ordering-v1"
BASE_ARM = "gru128_tokens"
TRAIN_SEEDS = [6101, 6202, 6303]
EVAL_SEED = 820001
RANK_WEIGHT = 0.6
MIN_MEAN_GAIN = 0.05
MAX_REWARD_MSE_RATIO = 1.25

CONFIGS = [
    EconomyConfig(),
    EconomyConfig(tom_competitors=2),
    EconomyConfig(citizen_population=64),
]

ARMS = {
    "gru128_tokens": {"kind": "gru", "hidden": 128, "input": "token",
                      "role": "current baseline"},
    "mlp128_tokens": {"kind": "mlp", "hidden": 128, "input": "token",
                      "role": "legacy low-capacity orderless diagnostic"},
    "mlp704_tokens": {"kind": "mlp", "hidden": 704, "input": "token",
                      "role": "capacity-matched orderless control"},
    "cont128_features": {"kind": "cont", "hidden": 128, "input": "continuous",
                         "role": "continuous-input quantization control"},
}


def collect_cf_pairs_dual(n_episodes: int, seed: int = 0, horizon: int = 36,
                          explore_frac: float = 0.5,
                          cfg: EconomyConfig | None = None,
                          policy_fn=None, n_alt: int = 2,
                          alt_grid=None, cf_depth: int = 1,
                          follow_fn=None) -> tuple:
    """Token and continuous versions of the same counterfactual labels.

    This mirrors `training.wm_pretrain.collect_cf_pairs`, but records
    `obs_tokens()` and `obs_features()` at every state before branching.
    Since both representations are observations of the same environment
    state, the actions, rewards and paired return deltas are identical;
    only the model input representation differs. That avoids confounding
    architecture with a different data stream.
    """
    if follow_fn is None:
        follow_fn = rules_policy
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    pairs_tok, pairs_cont, cf_tok, cf_cont = [], [], [], []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs_tok = env.obs_tokens()
            obs_cont = env.obs_features()
            snap = env.snapshot()
            trlen = len(env.trace)
            if rng.random() < explore_frac:
                a1 = rng.randint(0, 9)
                p1 = [rng.random() * 0.8] * 4
            else:
                a1, p1 = (scripted_founder(env.state, rng)
                          if policy_fn is None else policy_fn(env))
            grid = [c for c in (alt_grid or action_grid(env))
                    if not (c[0] == a1
                            and abs(c[1][0] - p1[0]) < 0.05)]
            alts = rng.sample(grid, min(n_alt, len(grid)))
            ret1, r1, _ = _cf_rollout(env, snap, a1, p1, cf_depth,
                                      follow_fn)
            for a2, p2 in alts:
                ret2, r2, _ = _cf_rollout(env, snap, a2, p2, cf_depth,
                                          follow_fn)
                delta = ret2 - ret1
                cf_tok.append((obs_tok, a1, p1, r1, a2, p2, r2, delta))
                cf_cont.append((obs_cont, a1, p1, r1, a2, p2, r2, delta))
            env.restore(snap)
            del env.trace[trlen:]
            _, r1b, done, _ = env.step(a1, list(p1))
            nxt_tok = env.obs_tokens()
            nxt_cont = env.obs_features()
            pairs_tok.append((obs_tok, a1, p1, r1, done, nxt_tok))
            pairs_cont.append((obs_cont, a1, p1, r1, done, nxt_cont))
            if done:
                break
    return (pairs_tok, cf_tok), (pairs_cont, cf_cont)


def collect_mixed_dual(n_episodes_per_cfg: int, seed: int, horizon: int,
                       explore: float = 0.5, n_alt: int = 2,
                       cf_depth: int = 1) -> tuple:
    """Round-robin mixed-dynamics dual-format collection."""
    pairs_tok, cf_tok, pairs_cont, cf_cont = [], [], [], []
    for i, c in enumerate(CONFIGS):
        c2 = EconomyConfig(**{**vars(c), "horizon_months": horizon})
        (pt, ct), (pc, cc) = collect_cf_pairs_dual(
            n_episodes=n_episodes_per_cfg, seed=seed + i * 1000,
            horizon=horizon, explore_frac=explore, cfg=c2,
            n_alt=n_alt, cf_depth=cf_depth)
        pairs_tok += pt
        cf_tok += ct
        pairs_cont += pc
        cf_cont += cc
    return (pairs_tok, cf_tok), (pairs_cont, cf_cont)


def reward_mse(ranker, pairs, batch: int = 256) -> float:
    """Held-out one-step reward MSE for already collected pairs."""
    ranker.eval()
    total, count = 0.0, 0
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            chunk = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in chunk])
            rew = torch.tensor([c[3] for c in chunk], dtype=torch.float32)
            pred = ranker(inp)["reward_pred"]
            total += torch.sum((pred - rew) ** 2).item()
            count += len(chunk)
    return total / max(count, 1)


def parameter_count(model) -> int:
    return sum(p.numel() for p in model.parameters())


def fit_one_arm(seed: int, arm: str, spec: dict, train_data: dict,
                eval_data: dict, epochs: int, horizon: int) -> dict:
    """Train one architecture arm on its matching representation."""
    torch.manual_seed(seed)
    model = make_ranker(spec["kind"], emb=64, hidden=spec["hidden"])
    source = spec["input"]
    pairs = train_data[source][0]
    cf = train_data[source][1]
    start = time.time()
    hist = pretrain_ranker_pairwise(model, pairs, cf, epochs=epochs,
                                    rank_weight=RANK_WEIGHT)
    train_seconds = time.time() - start
    order = ro.ordering_metrics(model, eval_data[source][1])
    rmse = reward_mse(model, eval_data[source][0])
    return {
        "seed": seed, "arm": arm, "kind": spec["kind"],
        "hidden": spec["hidden"], "input": source,
        "params": parameter_count(model),
        "train_seconds": train_seconds,
        "train_reward_loss": hist["reward_loss_history"][-1],
        "train_rank_loss": hist["rank_loss_history"][-1],
        "heldout_sign_acc": order["sign_acc"],
        "heldout_pearson": order["pearson"],
        "heldout_ordering_n": order["n"],
        "heldout_reward_mse": rmse,
        "horizon": horizon,
    }


def atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_records(out: Path) -> list:
    partial = out.with_suffix(out.suffix + ".partial")
    for p in (partial, out):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8")).get(
                    "records", [])
            except json.JSONDecodeError:
                return []
    return []


def summarize(records: list, seeds: list, arm_names: list,
              protocol: dict) -> dict:
    """Apply the predeclared architecture-screen decision rule."""
    def rec(seed, arm):
        for r in records:
            if r["seed"] == seed and r["arm"] == arm:
                return r
        return None

    comparisons = {}
    for arm in arm_names:
        if arm == BASE_ARM:
            continue
        rows = []
        for seed in seeds:
            b, t = rec(seed, BASE_ARM), rec(seed, arm)
            if b is not None and t is not None:
                rows.append({
                    "seed": seed,
                    "sign_acc_gain": (t["heldout_sign_acc"]
                                      - b["heldout_sign_acc"]),
                    "reward_mse_ratio": (t["heldout_reward_mse"]
                                         / max(b["heldout_reward_mse"],
                                               1e-12)),
                    "base_sign_acc": b["heldout_sign_acc"],
                    "arm_sign_acc": t["heldout_sign_acc"],
                    "train_time_ratio": (t["train_seconds"]
                                         / max(b["train_seconds"], 1e-9)),
                })
        gains = [r["sign_acc_gain"] for r in rows]
        ratios = [r["reward_mse_ratio"] for r in rows]
        positive = sum(g >= MIN_MEAN_GAIN for g in gains)
        passes = (len(rows) == len(seeds)
                  and positive >= max(1, (2 * len(seeds)) // 3)
                  and statistics.mean(gains) >= MIN_MEAN_GAIN
                  and all(r <= MAX_REWARD_MSE_RATIO for r in ratios))
        comparisons[arm] = {
            "rows": rows,
            "mean_sign_acc_gain":
                statistics.mean(gains) if gains else None,
            "seeds_meeting_gain": positive,
            "reward_mse_ratios": ratios,
            "head_level_promising": passes,
        }
    winners = [a for a, c in comparisons.items()
               if c["head_level_promising"]]
    verdict = ("HEAD_LEVEL_CHALLENGER_PROMISING: " + ",".join(winners)
               if winners else
               "GRU_RETAINED_HEAD_LEVEL: no challenger cleared the screen")
    return {
        "protocol": protocol, "records": records,
        "base_arm": BASE_ARM, "comparisons": comparisons,
        "verdict": verdict,
        "honest_note": (
            "Head-level pairwise ordering screen in a synthetic economy. "
            "A positive challenger must still pass paired decision-level "
            "canonical evaluation; this artifact grants no operator, "
            "capital, or external-action authority."),
        "final": True,
    }


def main():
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
    ap.add_argument("--out", default="data/ranker_arch_ordering.json")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s]
    arm_names = [a for a in args.arms.split(",") if a in ARMS]
    if not arm_names or BASE_ARM not in arm_names:
        raise SystemExit(
            f"arms must include {BASE_ARM}; valid: {sorted(ARMS)}")
    if args.smoke:
        seeds = seeds[:1]
        args.episodes_per_cfg = 1
        args.eval_episodes_per_cfg = 1
        args.epochs = 1
        if args.out == "data/ranker_arch_ordering.json":
            args.out = "data/ranker_arch_ordering_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-07",
        "train_seeds": seeds, "eval_seed": args.eval_seed,
        "episodes_per_cfg": args.episodes_per_cfg,
        "eval_episodes_per_cfg": args.eval_episodes_per_cfg,
        "horizon": args.horizon, "epochs": args.epochs,
        "n_alt": args.n_alt, "cf_depth": args.cf_depth,
        "rank_weight": RANK_WEIGHT,
        "configs": ["base", "tom2", "citizens64"],
        "held_out_of_training": "shifted_both",
        "arms": {a: ARMS[a] for a in arm_names},
        "base_arm": BASE_ARM,
        "falsifier": (
            f"challenger promising iff sign-acc gain >= +{MIN_MEAN_GAIN} "
            "on >=2/3 seeds, mean gain >= +0.05, and heldout reward-MSE "
            f"ratio <= {MAX_REWARD_MSE_RATIO} on every seed"),
        "scope": "head-level synthetic-economy screen; not canonical promotion",
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    out = Path(args.out)
    records = load_records(out) if args.resume else []
    done = {(r["seed"], r["arm"]) for r in records}

    print("[eval] collecting dual-format held-out pairs ...", flush=True)
    eval_tok, eval_cont = collect_mixed_dual(
        args.eval_episodes_per_cfg, args.eval_seed, args.horizon,
        n_alt=args.n_alt, cf_depth=args.cf_depth)
    eval_data = {"token": eval_tok, "continuous": eval_cont}
    print(f"  heldout cf pairs: token {len(eval_tok[1])}, "
          f"continuous {len(eval_cont[1])}", flush=True)

    for seed in seeds:
        print(f"[s{seed}] collecting paired train data ...", flush=True)
        train_tok, train_cont = collect_mixed_dual(
            args.episodes_per_cfg, seed, args.horizon,
            n_alt=args.n_alt, cf_depth=args.cf_depth)
        train_data = {"token": train_tok, "continuous": train_cont}
        print(f"  pairs {len(train_tok[0])}, cf {len(train_tok[1])}",
              flush=True)
        for arm in arm_names:
            if (seed, arm) in done:
                print(f"  skip {arm} (already complete)", flush=True)
                continue
            print(f"  fit {arm} ...", flush=True)
            rec = fit_one_arm(seed, arm, ARMS[arm], train_data, eval_data,
                              args.epochs, args.horizon)
            records.append(rec)
            done.add((seed, arm))
            atomic_write(out.with_suffix(out.suffix + ".partial"), {
                "protocol": protocol, "records": records, "final": False,
                "note": "partial experiment state; not evidence"})
            print(f"    sign_acc {rec['heldout_sign_acc']:.3f}, "
                  f"reward_mse {rec['heldout_reward_mse']:.4f}, "
                  f"{rec['train_seconds']:.1f}s", flush=True)

    final = summarize(records, seeds, arm_names, protocol)
    atomic_write(out, final)
    print("\n==== RANKER ARCH ORDERING ====")
    for arm, comp in final["comparisons"].items():
        print(f"  {arm}: mean gain {comp['mean_sign_acc_gain']:+.3f} "
              f"promising={comp['head_level_promising']}")
    print(final["verdict"])
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
