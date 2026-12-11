"""X2 looped-deliberation experiment (doc 88, protocol x2-looped-deliberation-v1).

Two-pass shared-weight GRU ranker (`make_ranker("gru2")`) vs the one-pass
GRU ranker (`make_ranker("gru")`), evaluated on canonical-verdict-style
paired worlds. Constants mirror canonical-verdict-v1 so the worlds are
identical; the protocol id is new because the comparison is head-to-head
looped vs single pass, not rules-vs-ranker.

Entry conditions (doc 88): X1 done (KEEP-L2) and the GRU ranker baseline
reproduced (frozen ranker_gru cells in data/canonical_verdict.json).

Keep L3 iff the two-pass arm beats the one-pass arm by >= +0.15 paired
survival on at least one table with Holm-adjusted p < 0.05 AND no
Holm-significant loss vs the one-pass arm in any table. Otherwise the
looped-deliberation layer is deleted (DELETE-L3).

No external actions; eval-only, deterministic seeds, CPU-only.
"""
import json
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import torch

torch.set_num_threads(1)

from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
from eval.baselines import draw_axes, run_episode, rules_policy, puct_ranker
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

PROTOCOL_ID = "x2-looped-deliberation-v1"

# Frozen constants mirror canonical-verdict-v1 for paired-world parity.
TRAIN_SEEDS = [4101, 4202, 4303, 4404]
EVAL_SEEDS = [710001, 711001, 712001, 713001]
TRAIN_EPISODES_PER_CFG = 10
TRAIN_EPOCHS = 3
EPISODES_PER_TABLE = 6
HORIZON = 24
SIMS = 16
DEPTH = 2
MIN_DELTA = 0.15
TABLES = {
    "in_distribution": {},
    "shifted_tom": {"tom_competitors": 2},
    "shifted_citizens": {"citizen_population": 64},
    "shifted_both": {"tom_competitors": 2, "citizen_population": 64},
}
ONE_PASS = "ranker_gru"
TWO_PASS = "ranker_gru2"
ARMS = (ONE_PASS, TWO_PASS)


def run_cell(policy, axes_list, cfg, horizon, seed_base):
    """Paired eval cell: survival + downside metrics (canonical style)."""
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        o = run_episode(env, axes, policy, horizon)
        cash = [r["obs"]["cash"] for r in env.trace]
        eps.append({"died": o.died, "death": o.death,
                    "ret": o.total_reward, "months": o.months,
                    "val": o.final_valuation,
                    "min_cash": min(cash) if cash else ep_cfg.starting_cash,
                    "neg_cash": bool(cash and min(cash) <= 0),
                    "dec_ms": o.decision_seconds * 1000})
    n = len(eps)
    return {
        "episodes": eps,
        "survival": sum(not e["died"] for e in eps) / n,
        "p_cash_neg": sum(e["neg_cash"] for e in eps) / n,
        "mean_min_cash": sum(e["min_cash"] for e in eps) / n,
        "mean_return": sum(e["ret"] for e in eps) / n,
        "mean_months": sum(e["months"] for e in eps) / n,
        "mean_dec_ms": sum(e["dec_ms"] for e in eps) / n,
    }


def ci95(mean, se):
    return [mean - 1.96 * se, mean + 1.96 * se] if not math.isnan(se) else None


def norm_p_two_sided(mean, se):
    if se is None or math.isnan(se) or se <= 0:
        return float("nan")
    z = abs(mean) / se
    return math.erfc(z / math.sqrt(2))


def holm_adjust(pvals):
    n = len(pvals)
    order = sorted(range(n), key=lambda i: (math.isnan(pvals[i]), pvals[i]))
    adj = [float("nan")] * n
    best = 0.0
    for rank, i in enumerate(order):
        if math.isnan(pvals[i]):
            break
        best = max(best, (n - rank) * pvals[i])
        adj[i] = min(1.0, best)
    return adj


def _delta_stats(deltas):
    md = statistics.mean(deltas)
    se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
          if len(deltas) > 1 else float("nan"))
    return {"delta_mean": md, "delta_se": se, "ci95": ci95(md, se),
            "n_paired_cells": len(deltas), "p_raw": norm_p_two_sided(md, se),
            "per_cell_deltas": deltas}


def decide_verdict(head_to_head):
    """head_to_head: {table: delta stats with significant_win/loss flags}.
    KEEP-L3 iff >=1 significant win and no significant loss."""
    wins = [t for t, d in head_to_head.items() if d.get("significant_win")]
    losses = [t for t, d in head_to_head.items() if d.get("significant_loss")]
    keep = bool(wins) and not losses
    if keep:
        text = ("KEEP-L3: two-pass shared-weight GRU beats one-pass by "
                f">=+{MIN_DELTA} on {wins} with no Holm-significant loss.")
    elif losses:
        text = ("DELETE-L3: two-pass shared-weight GRU shows a "
                f"Holm-significant loss vs one-pass on {losses}.")
    else:
        text = ("DELETE-L3: no table clears the +"
                f"{MIN_DELTA} survival bar with Holm p<0.05.")
    return {"keep": keep, "text": text, "wins": wins, "losses": losses}


def run(smoke=False):
    train_seeds = [4101] if smoke else list(TRAIN_SEEDS)
    eval_seeds = [710001] if smoke else list(EVAL_SEEDS)
    train_eps_per_cfg = 2 if smoke else TRAIN_EPISODES_PER_CFG
    epochs = 1 if smoke else TRAIN_EPOCHS
    eps_per_table = 2 if smoke else EPISODES_PER_TABLE
    sims = 4 if smoke else SIMS
    depth = 1 if smoke else DEPTH
    table_names = ["in_distribution", "shifted_citizens"] if smoke \
        else list(TABLES)
    tables = {t: EconomyConfig(horizon_months=HORIZON, **TABLES[t])
              for t in table_names}

    protocol = {
        "id": PROTOCOL_ID, "smoke": smoke,
        "train_seeds": train_seeds, "eval_seeds": eval_seeds,
        "train_episodes_per_cfg": train_eps_per_cfg,
        "train_configs": ["base", "tom2", "citizens64"],
        "held_out_of_training": "shifted_both",
        "epochs": epochs, "explore_frac": 0.5,
        "episodes_per_table": eps_per_table, "horizon": HORIZON,
        "sims": sims, "depth": depth, "transition": "persist",
        "arms": list(ARMS),
        "comparison": f"{TWO_PASS} - {ONE_PASS} paired survival",
        "primary_metric": "survival",
        "downside_metrics": ["p_cash_neg", "mean_min_cash"],
        "keep_rule": ("KEEP-L3 iff two-pass beats one-pass by >= +0.15 "
                      "paired survival on >=1 table with Holm-adjusted "
                      "p<0.05 AND no Holm-significant loss in any table; "
                      "else DELETE-L3"),
        "constants_mirror": "canonical-verdict-v1",
        "torch": torch.__version__, "threads": torch.get_num_threads(),
    }
    out = {"protocol": protocol, "rules": {}, "arms": {},
           "deltas": {"head_to_head": {}, "vs_rules": {}},
           "verdict": None}
    t0 = time.time()

    # rules baseline once per (table, eval_seed) — cheap, no PUCT
    rules_cells = {}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes = draw_axes(eps_per_table, e)
            rules_cells[(tname, e)] = run_cell(
                rules_policy, axes, cfg, HORIZON, seed_base=e)
    for tname in table_names:
        cells = [rules_cells[(tname, e)] for e in eval_seeds]
        out["rules"][tname] = {
            "survival_mean": statistics.mean(c["survival"] for c in cells),
            "p_cash_neg": statistics.mean(c["p_cash_neg"] for c in cells),
            "mean_min_cash": statistics.mean(
                c["mean_min_cash"] for c in cells),
        }

    persist = PersistTransition()
    cells = {a: {} for a in ARMS}
    for s in train_seeds:
        pairs = collect_pairs_mixed(
            n_episodes=train_eps_per_cfg * 3, seed=s,
            horizon=HORIZON, explore_frac=0.5)
        rankers = {}
        for kind in ("gru", "gru2"):
            torch.manual_seed(s)
            rk = make_ranker(kind)
            pretrain_ranker(rk, pairs, epochs=epochs)
            rk.eval()
            rankers[kind] = rk
            os.makedirs("data", exist_ok=True)
            torch.save({"ranker_state": rk.state_dict(), "kind": kind,
                        "train_seed": s, "protocol": PROTOCOL_ID},
                       f"data/x2_ranker_{kind}_s{s}.pt")
        arm_fns = {
            ONE_PASS: puct_ranker(rankers["gru"], persist,
                                  n_sims=sims, depth=depth),
            TWO_PASS: puct_ranker(rankers["gru2"], persist,
                                  n_sims=sims, depth=depth),
        }
        for pname, fn in arm_fns.items():
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    axes = draw_axes(eps_per_table, e)
                    cell = run_cell(fn, axes, cfg, HORIZON, seed_base=e)
                    cells[pname].setdefault(str(s), {}).setdefault(
                        tname, {})[str(e)] = cell

    # arm summaries + paired deltas
    for pname in ARMS:
        out["arms"][pname] = {}
        for tname in table_names:
            survs, pneg = [], []
            per_seed = {}
            for tseed_key, per_table in cells[pname].items():
                s_s = [per_table[tname][str(e)]["survival"]
                       for e in eval_seeds]
                per_seed[tseed_key] = {"survival_mean":
                                       statistics.mean(s_s)}
                survs += s_s
                pneg += [per_table[tname][str(e)]["p_cash_neg"]
                         for e in eval_seeds]
            out["arms"][pname][tname] = {
                "survival_mean": statistics.mean(survs),
                "p_cash_neg": statistics.mean(pneg),
                "per_train_seed": per_seed}

    # head-to-head: two_pass - one_pass per (train_seed, eval_seed)
    h2h = {}
    for tname in table_names:
        deltas = []
        for s in train_seeds:
            for e in eval_seeds:
                c2 = cells[TWO_PASS][str(s)][tname][str(e)]
                c1 = cells[ONE_PASS][str(s)][tname][str(e)]
                deltas.append(c2["survival"] - c1["survival"])
        h2h[tname] = _delta_stats(deltas)
    flat = [(t, h2h[t]["p_raw"]) for t in table_names]
    adj = holm_adjust([p for _, p in flat])
    for (t, _), padj in zip(flat, adj):
        d = h2h[t]
        d["p_holm"] = padj
        d["significant_win"] = (d["delta_mean"] >= MIN_DELTA
                                and padj < 0.05)
        d["significant_loss"] = (d["delta_mean"] < 0 and padj < 0.05)
    out["deltas"]["head_to_head"] = h2h

    # vs-rules context deltas (not used for the L3 verdict)
    for pname in ARMS:
        for tname in table_names:
            deltas = []
            for s in train_seeds:
                for e in eval_seeds:
                    c = cells[pname][str(s)][tname][str(e)]
                    r = rules_cells[(tname, e)]
                    deltas.append(c["survival"] - r["survival"])
            out["deltas"]["vs_rules"].setdefault(pname, {})[tname] = \
                _delta_stats(deltas)

    verdict = decide_verdict(h2h)
    out["verdict"] = {"keep": verdict["keep"], "text": verdict["text"],
                      "wins": verdict["wins"], "losses": verdict["losses"],
                      "layer": "L3"}
    out["wall_seconds"] = time.time() - t0
    return out




