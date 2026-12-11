"""Paired closed-loop decision test for the replicated gated-write GRU.

Protocol `ranker-gated-write-decision-v1` (frozen 2026-12-07 before any
result): the 0.1-init recurrent gated write replicated at head level.
This script asks the necessary next question: does the same mechanism
improve survival when its ranker drives PUCT in paired simulator worlds?

Training and comparison are strictly paired:
  * each fresh train seed collects one shared token pair/counterfactual set;
  * `gru` and `gru_gate01` start from identical recurrent/head weights;
  * both train with the fixed pairwise objective (rank_weight=0.6);
  * each learned arm plays the same eval seeds, axes, env seeds, tables,
    horizon, transition, sims, and depth; rules are evaluated once per
    paired cell set as the operating floor.

Predeclared architecture rule: `gru128_gate01` advances to a paired
decision candidate iff its pooled paired survival delta vs `gru128_tokens`
is >= +0.05 with p<0.05, no table has a Holm-significant loss vs the GRU,
and no table has a Holm-significant loss vs rules. Otherwise the ordinary
GRU remains the learned head-level baseline and rules remain the operating
control. This is still simulator evidence only.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_gated_write_decision.py --smoke
  PYTHONPATH=. python scripts/ranker_gated_write_decision.py --resume
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import canonical_verdict as cv
import ranker_arch_ordering as rao
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, puct_ranker, rules_policy
from training.ranker_pretrain import pretrain_ranker_pairwise

torch.set_num_threads(1)

PROTOCOL_ID = "ranker-gated-write-decision-v1"
TRAIN_SEEDS = [10401, 10502, 10603]
EVAL_SEEDS = [131001, 132001, 133001]
EPISODES_PER_TABLE = 6
MIN_SURVIVAL_GAIN = 0.05
ARMS = {"gru128_tokens": "gru", "gru128_gate01": "gru_gate01"}


def same_init_rankers(seed: int):
    """Identical recurrent/head initialization; only the gate differs."""
    torch.manual_seed(seed)
    base = make_ranker("gru", emb=64, hidden=128)
    gate = make_ranker("gru_gate01", emb=64, hidden=128)
    missing, unexpected = gate.load_state_dict(base.state_dict(),
                                             strict=False)
    assert not unexpected and missing == ["write_gate"]
    return {ARMS["gru128_tokens"]: base, ARMS["gru128_gate01"]: gate}


def train_pair(seed: int, episodes_per_cfg: int, epochs: int,
               horizon: int, n_alt: int, cf_depth: int) -> dict:
    (pairs, cf), _ = rao.collect_mixed_dual(
        episodes_per_cfg, seed, horizon, n_alt=n_alt, cf_depth=cf_depth)
    models = same_init_rankers(seed)
    out = {"pairs": len(pairs), "cf": len(cf), "models": {}}
    for kind, model in models.items():
        t0 = time.time()
        hist = pretrain_ranker_pairwise(model, pairs, cf, epochs=epochs,
                                        rank_weight=rao.RANK_WEIGHT)
        out["models"][kind] = {
            "model": model,
            "train_seconds": time.time() - t0,
            "train_reward_loss": hist["reward_loss_history"][-1],
            "train_rank_loss": hist["rank_loss_history"][-1],
            "params": sum(p.numel() for p in model.parameters()),
        }
    return out


def norm_p(mean: float, se: float) -> float:
    return cv.norm_p_two_sided(mean, se)


def delta_stats(deltas: list) -> dict:
    md = statistics.mean(deltas) if deltas else float("nan")
    se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
          if len(deltas) > 1 else float("nan"))
    return {"delta_mean": md, "delta_se": se,
            "ci95": cv.ci95(md, se), "n": len(deltas),
            "p_raw": norm_p(md, se), "per_cell_deltas": deltas}


def atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_partial(out: Path) -> dict:
    for p in (out.with_suffix(out.suffix + ".partial"), out):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
    return {"rules_cells": [], "learned_cells": []}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes-per-cfg", type=int, default=10)
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--train-seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int,
                    default=EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--n-alt", type=int, default=2)
    ap.add_argument("--cf-depth", type=int, default=1)
    ap.add_argument("--tables", default=",".join(cv.TABLES))
    ap.add_argument("--out", default="data/ranker_gated_write_decision.json")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    train_seeds = [int(s) for s in args.train_seeds.split(",") if s]
    eval_seeds = [int(s) for s in args.eval_seeds.split(",") if s]
    table_names = [t for t in cv.TABLES if t in args.tables.split(",")]
    if args.smoke:
        train_seeds = train_seeds[:1]
        eval_seeds = eval_seeds[:1]
        table_names = table_names[:2]
        args.episodes_per_cfg = 1
        args.episodes_per_table = 2
        args.epochs = 1
        if args.out == "data/ranker_gated_write_decision.json":
            args.out = "data/ranker_gated_write_decision_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-07",
        "replicates": "ranker-gated-write-replication-v1",
        "train_seeds": train_seeds, "eval_seeds": eval_seeds,
        "episodes_per_cfg": args.episodes_per_cfg,
        "epochs": args.epochs, "rank_weight": rao.RANK_WEIGHT,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims,
        "depth": args.depth, "transition": "persist",
        "tables": table_names,
        "held_out_of_training": "shifted_both",
        "arms": list(ARMS),
        "architecture_rule": (
            "advance iff pooled paired survival delta vs gru >= +0.05 "
            "with p<0.05, no Holm-significant loss vs gru in any table, "
            "and no Holm-significant loss vs rules in any table"),
        "scope": "paired synthetic-economy decision utility only; no "
                 "canonical promotion, deployment, or external authority",
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    out_path = Path(args.out)
    state = load_partial(out_path) if args.resume else {
        "rules_cells": [], "learned_cells": []}
    rules_done = {(r["table"], r["eval_seed"])
                  for r in state["rules_cells"]}
    learned_done = {(r["train_seed"], r["arm"], r["table"],
                     r["eval_seed"]) for r in state["learned_cells"]}

    tables = {t: EconomyConfig(horizon_months=args.horizon,
                               **cv.TABLES[t]) for t in table_names}
    t_start = time.time()

    print("[rules] paired operating floor ...", flush=True)
    for tname, cfg in tables.items():
        for e in eval_seeds:
            if (tname, e) in rules_done:
                continue
            axes = draw_axes(args.episodes_per_table, e)
            cell = cv.run_cell(rules_policy, axes, cfg, args.horizon,
                               seed_base=e)
            rec = {"table": tname, "eval_seed": e, **cell}
            state["rules_cells"].append(rec)
            rules_done.add((tname, e))
            atomic_write(out_path.with_suffix(out_path.suffix + ".partial"),
                         {"protocol": protocol, **state, "final": False})
            print(f"  {tname} e{e}: surv {cell['survival']:.2f} "
                  f"p_neg {cell['p_cash_neg']:.2f}", flush=True)

    persist = PersistTransition()
    for seed in train_seeds:
        print(f"[train s{seed}] collecting shared paired labels ...",
              flush=True)
        trained = train_pair(seed, args.episodes_per_cfg, args.epochs,
                             args.horizon, args.n_alt, args.cf_depth)
        print(f"  pairs {trained['pairs']}, cf {trained['cf']}", flush=True)
        Path("data").mkdir(exist_ok=True)
        for arm, kind in ARMS.items():
            info = trained["models"][kind]
            ck = Path(f"data/ranker_gated_write_decision_s{seed}_{arm}.pt")
            torch.save({"ranker_state": info["model"].state_dict(),
                        "kind": kind, "train_seed": seed,
                        "protocol": PROTOCOL_ID}, ck)
            print(f"  {arm}: {info['train_seconds']:.1f}s, "
                  f"reward {info['train_reward_loss']:.3f}, "
                  f"rank {info['train_rank_loss']:.3f}", flush=True)
            fn = puct_ranker(info["model"], persist, n_sims=args.sims,
                             depth=args.depth)
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    if (seed, arm, tname, e) in learned_done:
                        continue
                    axes = draw_axes(args.episodes_per_table, e)
                    cell = cv.run_cell(fn, axes, cfg, args.horizon,
                                       seed_base=e)
                    rec = {"train_seed": seed, "arm": arm, "kind": kind,
                           "table": tname, "eval_seed": e,
                           "params": info["params"],
                           "train_seconds": info["train_seconds"],
                           **cell}
                    state["learned_cells"].append(rec)
                    learned_done.add((seed, arm, tname, e))
                    atomic_write(
                        out_path.with_suffix(out_path.suffix + ".partial"),
                        {"protocol": protocol, **state, "final": False})
                    print(f"    {tname} e{e}: surv {cell['survival']:.2f} "
                          f"p_neg {cell['p_cash_neg']:.2f} "
                          f"({cell['mean_dec_ms']:.0f}ms/dec)",
                          flush=True)

    rules = {(r["table"], r["eval_seed"]): r
             for r in state["rules_cells"]}
    learned = state["learned_cells"]
    deltas_vs_rules, deltas_vs_gru = {}, {}
    for arm in ARMS:
        deltas_vs_rules[arm] = {}
        for tname in table_names:
            ds = [r["survival"] - rules[(tname, r["eval_seed"])]["survival"]
                  for r in learned
                  if r["arm"] == arm and r["table"] == tname]
            deltas_vs_rules[arm][tname] = delta_stats(ds)

    for tname in table_names:
        ds = []
        for seed in train_seeds:
            for e in eval_seeds:
                g = next((r for r in learned
                          if r["arm"] == "gru128_gate01"
                          and r["train_seed"] == seed
                          and r["table"] == tname
                          and r["eval_seed"] == e), None)
                b = next((r for r in learned
                          if r["arm"] == "gru128_tokens"
                          and r["train_seed"] == seed
                          and r["table"] == tname
                          and r["eval_seed"] == e), None)
                if g is not None and b is not None:
                    ds.append(g["survival"] - b["survival"])
        deltas_vs_gru[tname] = delta_stats(ds)

    gru_table_ps = cv.holm_adjust(
        [deltas_vs_gru[t]["p_raw"] for t in table_names])
    for t, p in zip(table_names, gru_table_ps):
        deltas_vs_gru[t]["p_holm"] = p
        deltas_vs_gru[t]["significant_loss"] = (
            deltas_vs_gru[t]["delta_mean"] < 0 and p < 0.05)

    rule_losses = {}
    for arm in ARMS:
        ps = cv.holm_adjust(
            [deltas_vs_rules[arm][t]["p_raw"] for t in table_names])
        rule_losses[arm] = []
        for t, p in zip(table_names, ps):
            d = deltas_vs_rules[arm][t]
            d["p_holm"] = p
            if d["delta_mean"] < 0 and p < 0.05:
                rule_losses[arm].append(t)

    all_gru = [d for t in table_names
               for d in deltas_vs_gru[t]["per_cell_deltas"]]
    pooled = delta_stats(all_gru)
    advance = (pooled["delta_mean"] >= MIN_SURVIVAL_GAIN
               and pooled["p_raw"] < 0.05
               and not any(d.get("significant_loss")
                           for d in deltas_vs_gru.values())
               and not rule_losses["gru128_gate01"])
    verdict = ("GATED_WRITE_ADVANCES_TO_DECISION_CANDIDATE"
               if advance else "GRU_RETAINED_DECISION_LEVEL")

    final = {
        "protocol": protocol,
        "train_records": [
            {k: v for k, v in r.items() if k not in ("episodes",)}
            for r in learned],
        "learned_cells": learned,
        "rules_cells": state["rules_cells"],
        "deltas_vs_rules": deltas_vs_rules,
        "deltas_vs_gru": deltas_vs_gru,
        "pooled_delta_vs_gru": pooled,
        "rule_losses": rule_losses,
        "advance": advance,
        "verdict": verdict,
        "wall_seconds": time.time() - t_start,
        "honest_note": (
            "Paired simulator decision test. Positive gated-vs-GRU "
            "survival is candidate architecture evidence only; rules and "
            "defer controls remain the operating floor, and this grants "
            "no external authority."),
        "final": True,
    }
    atomic_write(out_path, final)

    print("\n==== GATED WRITE DECISION ====")
    for tname in table_names:
        d = deltas_vs_gru[tname]
        print(f"  {tname}: gate-gru survival {d['delta_mean']:+.3f} "
              f"p_holm {d.get('p_holm', float('nan')):.3f}")
    print(f"  pooled {pooled['delta_mean']:+.3f} "
          f"p {pooled['p_raw']:.4g}; rule_losses {rule_losses}")
    print(verdict)
    print(f"[saved] {out_path}")


if __name__ == "__main__":
    main()
