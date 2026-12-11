"""Defer-gated paired decision test for the recurrent gated-write ranker.

Protocol `ranker-gated-write-defer-v1` (frozen before any result): the
replicated head-level gated write failed raw PUCT transfer. This script asks
the remaining policy-context question: under the already-measured observable
citizen gate (`DeferGate` -> rules), does `gru_gate01` beat the paired GRU
checkpoint or merely inherit the rules floor?

No retraining occurs. The three shared-label checkpoint pairs from
`ranker-gated-write-decision-v1` are evaluated on fresh paired eval seeds.
Citizen-regime cells should tie rules by construction; the informative cells
are the non-citizen worlds where the learned ranker still drives PUCT.

Verdict rule: `GATED_WRITE_DEFER_SUPPORTED` iff pooled paired survival
(gate - GRU) is >= +0.05 with p<0.05, there is no Holm-significant table loss
versus the matched GRU, every defer-gate health check passes, and neither arm
has a Holm-significant loss versus rules. Otherwise
`GRU_RETAINED_UNDER_DEFER`. This is simulator evidence only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import canonical_verdict as cv
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval import track as T
from eval.baselines import draw_axes, puct_ranker, rules_policy
from eval.stats import ci95, holm_adjust, mean_se, norm_p_two_sided

torch.set_num_threads(1)

PROTOCOL_ID = "ranker-gated-write-defer-v1"
TRAIN_SEEDS = [10401, 10502, 10603]
EVAL_SEEDS = [141001, 142001, 143001]
EPISODES_PER_TABLE = 6
MIN_SURVIVAL_GAIN = 0.05
ARMS = {"gru128_tokens": "gru", "gru128_gate01": "gru_gate01"}
CHECKPOINTS = {
    seed: {
        "gru128_tokens": (
            f"data/ranker_gated_write_decision_s{seed}_gru128_tokens.pt"),
        "gru128_gate01": (
            f"data/ranker_gated_write_decision_s{seed}_gru128_gate01.pt"),
    }
    for seed in TRAIN_SEEDS
}


def load_ranker(path: str):
    ck = torch.load(path, map_location="cpu", weights_only=True)
    rk = make_ranker(ck.get("kind", "gru"))
    rk.load_state_dict(ck["ranker_state"])
    rk.eval()
    return rk, ck


def atomic_write(path: Path, payload: dict, retries: int = 8) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    for _ in range(retries):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            time.sleep(0.25)
    tmp.replace(path)


def cell_summary(cell: dict) -> dict:
    return {k: v for k, v in cell.items() if k != "episodes"}


def delta_stats(deltas: list) -> dict:
    md, se = mean_se(deltas)
    return {"delta_mean": md, "delta_se": se,
            "ci95": ci95(md, se), "n": len(deltas),
            "p_raw": norm_p_two_sided(md, se),
            "per_cell_deltas": deltas}


def holm_losses(delta_by_table: dict, table_names: list) -> list:
    ps = holm_adjust([delta_by_table[t]["p_raw"] for t in table_names])
    losses = []
    for t, p in zip(table_names, ps):
        delta_by_table[t]["p_holm"] = p
        if delta_by_table[t]["delta_mean"] < 0 and p < 0.05:
            losses.append(t)
    return losses


def defer_healthy(checks: dict) -> bool:
    for check in checks.values():
        if not (check["gate_armed"] and check["early_enough"]
                and check["defer_never_frac"] == 0
                and check["false_fire_per_ep"] == 0):
            return False
    return True


def build_defer_policy(path: str, sims: int, depth: int):
    rk, ck = load_ranker(path)
    base = puct_ranker(rk, PersistTransition(), n_sims=sims, depth=depth)
    return T.DeferGate(base), ck


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int,
                    default=EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--tables", default=",".join(cv.TABLES))
    ap.add_argument("--out", default="data/ranker_gated_write_defer.json")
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
        args.episodes_per_table = 1
        args.horizon = 4
        args.sims = 2
        args.depth = 1
        if args.out == "data/ranker_gated_write_defer.json":
            args.out = "data/ranker_gated_write_defer_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-07",
        "reuses_checkpoints_from": "ranker-gated-write-decision-v1",
        "policy": "DeferGate(observable citizen fields -> rules) wrapping "
                  "puct_ranker(persist, sims, depth)",
        "train_seeds": train_seeds, "eval_seeds": eval_seeds,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims, "depth": args.depth,
        "tables": table_names, "arms": list(ARMS),
        "held_out_of_training": "shifted_both",
        "advance_rule": (
            "supported iff pooled gate-minus-GRU survival >= +0.05 with "
            "p<0.05, no Holm-significant loss vs GRU, all defer checks "
            "healthy, and neither arm has a Holm-significant loss vs rules"),
        "scope": "paired synthetic-economy defer-context evaluation only; "
                 "no canonical promotion, deployment, or external authority",
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    out_path = Path(args.out)
    partial_path = out_path.with_suffix(out_path.suffix + ".partial")
    if args.resume and (partial_path.exists() or out_path.exists()):
        src = partial_path if partial_path.exists() else out_path
        state = json.loads(src.read_text(encoding="utf-8"))
    else:
        state = {"rules_cells": [], "cells": []}
    rules_done = {(r["table"], r["eval_seed"]) for r in state["rules_cells"]}
    done = {(r["train_seed"], r["arm"], r["table"], r["eval_seed"])
            for r in state["cells"]}

    tables = {t: EconomyConfig(horizon_months=args.horizon,
                               **cv.TABLES[t]) for t in table_names}
    axes_by_cell = {}
    t_start = time.time()

    print("[rules] paired operating floor ...", flush=True)
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes_by_cell[(tname, e)] = draw_axes(
                args.episodes_per_table, e)
            if (tname, e) in rules_done:
                continue
            cell = T.run_cell(rules_policy, axes_by_cell[(tname, e)],
                              cfg, args.horizon, seed_base=e)
            rec = {"table": tname, "eval_seed": e, **cell_summary(cell)}
            state["rules_cells"].append(rec)
            rules_done.add((tname, e))
            atomic_write(partial_path,
                         {"protocol": protocol, **state, "final": False})
            print(f"  {tname} e{e}: surv {cell['survival']:.2f} "
                  f"p_neg {cell['p_cash_neg']:.2f}", flush=True)

    full_cells = {s: {a: {} for a in ARMS} for s in train_seeds}
    for r in state["cells"]:
        full_cells.setdefault(r["train_seed"], {}).setdefault(
            r["arm"], {}).setdefault(r["table"], {})[r["eval_seed"]] = r

    for seed in train_seeds:
        for arm, path in CHECKPOINTS[seed].items():
            policy, ck = build_defer_policy(path, args.sims, args.depth)
            print(f"[{arm} s{seed}] kind={ck.get('kind')} "
                  f"train_seed={ck.get('train_seed')}", flush=True)
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    if (seed, arm, tname, e) in done:
                        continue
                    cell = T.run_cell(policy, axes_by_cell[(tname, e)],
                                      cfg, args.horizon, seed_base=e)
                    rec = {"train_seed": seed, "arm": arm,
                           "ckpt_kind": ck.get("kind"),
                           "table": tname, "eval_seed": e,
                           **cell_summary(cell)}
                    state["cells"].append(rec)
                    done.add((seed, arm, tname, e))
                    full_cells[seed][arm].setdefault(tname, {})[e] = cell
                    atomic_write(
                        partial_path,
                        {"protocol": protocol, **state, "final": False})
                    print(f"    {tname} e{e}: surv {cell['survival']:.2f} "
                          f"p_neg {cell['p_cash_neg']:.2f} "
                          f"unsup {cell['unsupported_per_ep']:.2f}/ep "
                          f"({cell['cell_seconds']:.0f}s)", flush=True)

    rules = {(r["table"], r["eval_seed"]): r
             for r in state["rules_cells"]}
    summary_cells = {}
    for r in state["cells"]:
        summary_cells.setdefault(r["train_seed"], {}).setdefault(
            r["arm"], {}).setdefault(r["table"], {})[r["eval_seed"]] = r

    deltas_vs_rules = {}
    defer_checks = {}
    for arm in ARMS:
        deltas_vs_rules[arm] = {}
        defer_checks[arm] = {}
        for tname in table_names:
            ds = []
            for seed in train_seeds:
                for e in eval_seeds:
                    c = summary_cells[seed][arm][tname][e]
                    ds.append(c["survival"] - rules[(tname, e)]["survival"])
            deltas_vs_rules[arm][tname] = delta_stats(ds)
        for seed in train_seeds:
            defer_checks[arm][str(seed)] = T.defer_gate_check(
                full_cells[seed][arm], sorted(T.CITIZEN_TABLES))

    deltas_vs_gru = {}
    for tname in table_names:
        ds = []
        for seed in train_seeds:
            for e in eval_seeds:
                gate = summary_cells[seed]["gru128_gate01"][tname][e]
                base = summary_cells[seed]["gru128_tokens"][tname][e]
                ds.append(gate["survival"] - base["survival"])
        deltas_vs_gru[tname] = delta_stats(ds)

    gate_vs_gru_losses = holm_losses(deltas_vs_gru, table_names)
    rule_losses = {arm: holm_losses(deltas_vs_rules[arm], table_names)
                   for arm in ARMS}
    all_ds = [d for t in table_names
              for d in deltas_vs_gru[t]["per_cell_deltas"]]
    pooled = delta_stats(all_ds)
    defer_ok = defer_healthy(
        {f"{arm}:{seed}": c for arm, per in defer_checks.items()
         for seed, c in per.items()})
    advance = (pooled["delta_mean"] >= MIN_SURVIVAL_GAIN
               and pooled["p_raw"] < 0.05
               and not gate_vs_gru_losses and defer_ok
               and not rule_losses["gru128_gate01"]
               and not rule_losses["gru128_tokens"])
    verdict = ("GATED_WRITE_DEFER_SUPPORTED"
               if advance else "GRU_RETAINED_UNDER_DEFER")

    final = {
        "protocol": protocol,
        "rules_cells": state["rules_cells"],
        "cells": state["cells"],
        "defer_checks": defer_checks,
        "deltas_vs_rules": deltas_vs_rules,
        "deltas_vs_gru": deltas_vs_gru,
        "pooled_delta_vs_gru": pooled,
        "gate_vs_gru_losses": gate_vs_gru_losses,
        "rule_losses": rule_losses,
        "defer_healthy": defer_ok,
        "defer_rescued_rules_floor": not any(rule_losses.values()),
        "advance": advance,
        "verdict": verdict,
        "wall_seconds": time.time() - t_start,
        "honest_note": (
            "Paired simulator defer-context evaluation. A positive result "
            "would only keep the gated mechanism alive as a candidate; "
            "it grants no canonical, operational, or external authority."),
        "final": True,
    }
    atomic_write(out_path, final)
    if partial_path.exists():
        partial_path.unlink()

    print("\n==== GATED WRITE UNDER DEFER ====")
    for tname in table_names:
        d = deltas_vs_gru[tname]
        print(f"  {tname}: gate-gru survival {d['delta_mean']:+.3f} "
              f"p_holm {d.get('p_holm', float('nan')):.3f}")
    print(f"  pooled {pooled['delta_mean']:+.3f} "
          f"p {pooled['p_raw']:.4g}; defer_ok={defer_ok}; "
          f"rule_losses={rule_losses}")
    print(verdict)
    print(f"[saved] {out_path}")


if __name__ == "__main__":
    main()
