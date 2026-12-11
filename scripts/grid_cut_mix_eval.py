"""Cut-reachable action-grid eval [declared protocol change].

Protocol `grid-cut-mix-v1` (frozen 2026-12-09 before any result):
action-mix-audit-v1 showed the promoted pricecap halves realized PRICE
share but costs the ToM edge -- the hike spam is partially load-bearing.
The audit named the root cause: the frozen grid's only two PRICE cells
are both hikes (p0=0.6 -> x1.1, p0=1.0 -> x1.5); a price CUT is
unreachable and holding requires WAIT. `env/trace.py` explicitly routes
grid widening through a declared protocol change -- this is that change.

Cut cell added to the candidate set for THIS experiment only (the frozen
action_grid is untouched): (0, [0.3,0,0,0]) -> x0.8 price cut
(mult = p0 + 0.5).

Design: paired A/B versus the frozen-grid cells of action-mix-audit-v1
on the SAME eval seeds (990001/991001/992001), same 3 checkpoints, same
4 tables, same episodes-per-table -- identical axes via draw_axes, so
cells pair exactly. Rules re-run here for per-cell delta pairing.

Arms (grid variant only):
  trt_w06_defer_gridcut      -- citizen-gated ranker, grid + cut cell
  trt_w06_deferf_gridcut     -- same + PRICE frequency cap (min_gap=2)

Predeclared reading (diagnostic, not a promotion gate):
  * CUT_ADOPTED_MIX_IMPROVED: cut adopted on >=10% of chosen PRICE picks
    AND executed-PRICE share drops >=0.10 absolute versus the paired
    frozen-grid cells AND shifted_tom paired survival delta vs rules is
    no more than 0.05 worse than the frozen-grid arm.
  * CUT_IGNORED: cut share <10% of chosen PRICE picks (regardless of
    other movement).
  * CUT_ADOPTED_EDGE_LOST: adopted >=10% but shifted_tom delta drops
    >0.05 versus the paired frozen-grid arm.

Usage (repo root):
  PYTHONPATH=. python scripts/grid_cut_mix_eval.py --smoke
  PYTHONPATH=. python scripts/grid_cut_mix_eval.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import canonical_verdict as cv
from aean.planner import persist_step, puct_plan
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig, BINS_PER_FIELD
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
import eval.track as track

torch.set_num_threads(1)

PROTOCOL_ID = "grid-cut-mix-v1"
EVAL_SEEDS = [990001, 991001, 992001]   # paired to action-mix-audit-v1
EPISODES_PER_TABLE = 6
CKPTS = [("5101", "data/ranker_ordering_trt_s5101.pt"),
         ("5202", "data/ranker_ordering_trt_s5202.pt"),
         ("5303", "data/ranker_ordering_trt_s5303.pt")]
CUT_CELL = (0, [0.3, 0, 0, 0])          # x0.8 price cut (mult = p0+0.5)
AUDIT_JSON = "data/action_mix_audit.json"


def defer_grid(ranker, transition, n_sims, depth, min_gap=None):
    """ranker_defer semantics (observable citizen gate -> rules) on the
    grid + cut cell; optional PRICE frequency cap (deferf semantics)."""
    step = partial(persist_step, transition=transition)
    st = {"m": -99, "a": -1}
    def pick(env):
        obs = env.obs_tokens()
        if (obs[0, 16:19] % BINS_PER_FIELD != 0).any().item():
            return rules_policy(env)
        m = env.state.month
        if m <= st["m"]:
            st["m"], st["a"] = -99, -1
        grid = action_grid(env) + [CUT_CELL]
        if min_gap and st["a"] == 0 and m - st["m"] < min_gap:
            grid = [c for c in grid if c[0] != 0]
        pr = puct_plan(ranker, obs, grid, n_sims=n_sims, depth=depth,
                       step_fn=step)
        st["m"], st["a"] = m, pr.action_idx
        return pr.action_idx, list(pr.params)
    return pick


def counting(policy, plog):
    def p(env):
        a, pr = policy(env)
        plog["a"][a] += 1
        if a == 0:
            plog["p0"].append(pr[0])
        return a, pr
    return p


def mix(cell: dict) -> dict:
    counts = Counter()
    total = 0
    for ep in cell["episodes"]:
        for s in ep["steps"]:
            counts[s["executed"]] += 1
            total += 1
    return {"price_share": counts[0] / max(total, 1),
            "n_steps": total}


def run_arm(policy, tables, eval_seeds, episodes, horizon):
    cells, logs = {}, {}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            plog = {"a": Counter(), "p0": []}
            axes = draw_axes(episodes, e)
            cells.setdefault(tname, {})[str(e)] = track.run_cell(
                counting(policy, plog), axes, cfg, horizon, seed_base=e)
            logs.setdefault(tname, {})[str(e)] = {
                "chosen": dict(plog["a"]), "price_p0": plog["p0"]}
    return cells, logs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval-seeds",
                    default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int,
                    default=EPISODES_PER_TABLE)
    ap.add_argument("--audit", default=AUDIT_JSON)
    ap.add_argument("--out", default="data/grid_cut_mix_eval.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    eval_seeds = [int(s) for s in args.eval_seeds.split(",") if s]
    episodes = args.episodes_per_table
    if args.smoke:
        eval_seeds = eval_seeds[:1]
        episodes = 1
        if args.out == "data/grid_cut_mix_eval.json":
            args.out = "data/grid_cut_mix_eval_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-09",
        "parent": "action-mix-audit-v1 paired frozen-grid cells",
        "ckpts": [p for _, p in CKPTS],
        "eval_seeds": eval_seeds,
        "episodes_per_table": episodes,
        "horizon": cv.HORIZON, "sims": cv.SIMS, "depth": cv.DEPTH,
        "transition": "persist",
        "cut_cell": list(CUT_CELL),
        "arms": ["trt_w06_defer_gridcut", "trt_w06_deferf_gridcut"],
        "reading": "CUT_ADOPTED_MIX_IMPROVED / CUT_IGNORED / "
                   "CUT_ADOPTED_EDGE_LOST per docstring thresholds",
        "scope": "diagnostic grid-variant measurement on simulated "
                 "episodes; declared protocol change, not a promotion "
                 "gate; frozen action_grid untouched",
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    audit = json.loads(Path(args.audit).read_text())
    frozen = audit["summaries"]          # arm -> table -> stats
    frozen_deltas = audit["deltas_vs_rules"]

    tables = {t: EconomyConfig(horizon_months=cv.HORIZON, **cv.TABLES[t])
              for t in cv.TABLES}
    persist = PersistTransition()

    t0 = time.time()
    rules_cells, _ = run_arm(rules_policy, tables, eval_seeds, episodes,
                             cv.HORIZON)
    print("[rules] done", flush=True)

    results = {}   # results[arm][tseed][table][seed] = cell
    plogs = {}     # plogs[arm][tseed][table][seed] = {"chosen","price_p0"}
    for tseed, path in CKPTS:
        ck = torch.load(path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        for aid, fn in (
                ("trt_w06_defer_gridcut",
                 defer_grid(rk, persist, cv.SIMS, cv.DEPTH)),
                ("trt_w06_deferf_gridcut",
                 defer_grid(rk, persist, cv.SIMS, cv.DEPTH, min_gap=2))):
            cells, logs = run_arm(fn, tables, eval_seeds, episodes,
                                  cv.HORIZON)
            results.setdefault(aid, {})[tseed] = cells
            plogs.setdefault(aid, {})[tseed] = logs
            print(f"[{aid} s{tseed}] done", flush=True)

    # ---- per-arm/table summaries ----
    summaries = {}
    for aid in results:
        per_table = {}
        cut_shares = []
        for t in tables:
            price, surv = [], []
            for tseed in results[aid]:
                for e in eval_seeds:
                    cell = results[aid][tseed][t][str(e)]
                    m = mix(cell)
                    price.append(m["price_share"])
                    surv.append(cell["survival"])
                    lg = plogs[aid][tseed][t][str(e)]
                    n_price = len(lg["price_p0"])
                    n_cut = sum(1 for p0 in lg["price_p0"]
                                if p0 == CUT_CELL[1][0])
                    if n_price:
                        cut_shares.append(n_cut / n_price)
            per_table[t] = {
                "price_share_mean": sum(price) / len(price),
                "survival_mean": sum(surv) / len(surv),
                "frozen_grid_price_share_mean":
                    frozen[{"trt_w06_defer_gridcut": "trt_w06_defer",
                            "trt_w06_deferf_gridcut":
                            "trt_w06_defer_p0gap2"}[aid]][t]
                    ["price_share_mean"],
            }
        summaries[aid] = {
            "per_table": per_table,
            "cut_share_of_price_picks_mean":
                (sum(cut_shares) / len(cut_shares)) if cut_shares else 0.0,
        }

    # ---- paired shifted_tom deltas vs rules ----
    deltas = {}
    for aid in results:
        ds = []
        for tseed in results[aid]:
            for e in eval_seeds:
                a = results[aid][tseed]["shifted_tom"][str(e)]["survival"]
                r = rules_cells["shifted_tom"][str(e)]["survival"]
                ds.append(a - r)
        deltas[aid] = sum(ds) / len(ds)

    # ---- verdict per predeclared reading ----
    verdicts = {}
    for aid, frozen_arm in (("trt_w06_defer_gridcut", "trt_w06_defer"),
                            ("trt_w06_deferf_gridcut",
                             "trt_w06_defer_p0gap2")):
        cut_share = summaries[aid]["cut_share_of_price_picks_mean"]
        if cut_share < 0.10:
            verdicts[aid] = "CUT_IGNORED"
            continue
        mix_ok = all(
            summaries[aid]["per_table"][t]["price_share_mean"]
            <= summaries[aid]["per_table"][t]
               ["frozen_grid_price_share_mean"] - 0.10
            for t in tables
            if summaries[aid]["per_table"][t]
            ["frozen_grid_price_share_mean"] >= 0.5)
        edge_ok = (deltas[aid]
                   >= frozen_deltas[frozen_arm]
                   ["shifted_tom_survival_delta_vs_rules_mean"] - 0.05)
        verdicts[aid] = ("CUT_ADOPTED_MIX_IMPROVED" if (mix_ok and edge_ok)
                         else "CUT_ADOPTED_EDGE_LOST")
    verdict = "+".join(f"{k.split('_')[-1]}={v}" for k, v
                       in verdicts.items())

    payload = {"protocol": protocol, "summaries": summaries,
               "shifted_tom_deltas_vs_rules": deltas,
               "frozen_paired_deltas": frozen_deltas,
               "verdicts": verdicts, "verdict": verdict,
               "honest_note": "Declared protocol-change grid variant on "
                              "paired simulated episodes. The frozen "
                              "action_grid is untouched; this diagnoses "
                              "whether a reachable cut de-spams the "
                              "qualified arm. Grants no promotion, "
                              "deployment, or external-action authority.",
               "wall_seconds": time.time() - t0, "final": True}
    out = Path(args.out)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    tmp.replace(out)

    print()
    for aid in summaries:
        for t in tables:
            s = summaries[aid]["per_table"][t]
            print(f"  {aid:24s} {t:16s} PRICE {s['price_share_mean']:.2f} "
                  f"(frozen {s['frozen_grid_price_share_mean']:.2f}) "
                  f"surv {s['survival_mean']:.2f}")
        print(f"  {aid}: cut share of PRICE picks "
              f"{summaries[aid]['cut_share_of_price_picks_mean']:.2f}, "
              f"shifted_tom delta vs rules {deltas[aid]:+.3f}")
    print(verdict)
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
