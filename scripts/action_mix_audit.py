"""Action-mix audit for the qualified trt_w06_defer arm [MEASURED target].

Protocol `action-mix-audit-v1` (frozen 2026-12-09 before any result): the
AUTONOMOUS_RESEARCH_REGISTRY names "fix PRICE/action-mix failure" the open
defect on the only QUALIFIED_WITH_SCOPE arm. The price_audit showed the
ranker choosing PRICE at ~100% of sampled states on a hike-only grid
(p0=0.6 -> x1.1; p0=1.0 -> x1.5; cuts unreachable). The promoted
mitigation defer_p0gap2 (pricecap min_gap=2) cleared the frozen survival
rule on shifted_tom, but whether the cap actually de-spammed the REALIZED
action mix was never measured -- survival numbers are not an action-mix
measurement.

This audit runs instrumented episodes (eval.track.run_cell; per-step
executed actions under the same axes/seed contract as canonical-verdict)
on FRESH eval seeds never used by price-audit or canonical runs, and
reports the realized executed-action histogram per arm x checkpoint x
table, plus paired survival deltas versus rules.

Arms:
  rules            -- deterministic baseline (no checkpoint)
  trt_w06_defer    -- qualified arm, unmitigated
  trt_w06_defer_p0gap2 -- citizen gate + PRICE frequency cap (promoted fix)

Predeclared reading (diagnostic, not a promotion gate):
  * cap-fix supported iff the cap reduces realized PRICE share by >=0.30
    absolute versus unmitigated defer on every table where defer's PRICE
    share >=0.5, AND deferf's mean paired survival delta vs rules on
    shifted_tom stays >= +0.15.
  * residual-spam report: any arm-table cell with executed PRICE share
    >=0.5 is flagged regardless of survival.

Usage (repo root):
  PYTHONPATH=. python scripts/action_mix_audit.py --smoke
  PYTHONPATH=. python scripts/action_mix_audit.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import canonical_verdict as cv
import ranker_ordering_eval as roe
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, puct_ranker, ranker_defer, rules_policy
import eval.track as track

torch.set_num_threads(1)

PROTOCOL_ID = "action-mix-audit-v1"
EVAL_SEEDS = [990001, 991001, 992001]          # fresh; never used before
EPISODES_PER_TABLE = 6
CKPTS = [("5101", "data/ranker_ordering_trt_s5101.pt"),
         ("5202", "data/ranker_ordering_trt_s5202.pt"),
         ("5303", "data/ranker_ordering_trt_s5303.pt")]
ACTION_NAMES = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "MARKET",
                5: "PIVOT", 6: "SPEND", 7: "DEBT", 8: "EQUITY",
                9: "KILL", 10: "WAIT"}


def mix(cell: dict) -> dict:
    counts = Counter()
    total = 0
    for ep in cell["episodes"]:
        for s in ep["steps"]:
            counts[s["executed"]] += 1
            total += 1
    return {ACTION_NAMES.get(k, str(k)): v / max(total, 1)
            for k, v in counts.items()} | {"n_steps": total}


def run_arm(policy, tables, eval_seeds, episodes, horizon):
    """cells[table][seed] = instrumented cell."""
    cells = {}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes = draw_axes(episodes, e)
            cells.setdefault(tname, {})[str(e)] = track.run_cell(
                policy, axes, cfg, horizon, seed_base=e)
    return cells


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval-seeds",
                    default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int,
                    default=EPISODES_PER_TABLE)
    ap.add_argument("--out", default="data/action_mix_audit.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    eval_seeds = [int(s) for s in args.eval_seeds.split(",") if s]
    episodes = args.episodes_per_table
    if args.smoke:
        eval_seeds = eval_seeds[:1]
        episodes = 1
        if args.out == "data/action_mix_audit.json":
            args.out = "data/action_mix_audit_smoke.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-09",
        "ckpts": [p for _, p in CKPTS],
        "eval_seeds": eval_seeds,
        "episodes_per_table": episodes,
        "horizon": cv.HORIZON, "sims": cv.SIMS, "depth": cv.DEPTH,
        "transition": "persist",
        "arms": ["rules", "trt_w06_defer", "trt_w06_defer_p0gap2"],
        "cap_fix_rule": "cap supported iff deferf PRICE share <= defer "
                        "PRICE share - 0.30 on every table where defer "
                        "share >=0.5 AND deferf shifted_tom mean paired "
                        "survival delta vs rules >= +0.15",
        "scope": "diagnostic action-mix measurement on simulated "
                 "episodes; not a promotion gate",
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    tables = {t: EconomyConfig(horizon_months=cv.HORIZON, **cv.TABLES[t])
              for t in cv.TABLES}
    persist = PersistTransition()

    t0 = time.time()
    out_cells = {"rules": {"_": run_arm(rules_policy, tables, eval_seeds,
                                        episodes, cv.HORIZON)}}
    print("[rules] done")

    for tseed, path in CKPTS:
        ck = torch.load(path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        for aid, fn in (("trt_w06_defer",
                         ranker_defer(rk, persist, cv.SIMS, cv.DEPTH)),
                        ("trt_w06_defer_p0gap2",
                         roe.defer_pricecap(rk, persist, cv.SIMS, cv.DEPTH,
                                            min_gap=2))):
            out_cells.setdefault(aid, {})[tseed] = run_arm(
                fn, tables, eval_seeds, episodes, cv.HORIZON)
            print(f"[{aid} s{tseed}] done")

    # ---- summaries ----
    def arm_mix_summary(arm_cells):
        """mean PRICE share + survival per table across ckpts/seeds."""
        per_table = {}
        for tname in tables:
            price_shares, survs, mixes = [], [], []
            for ck_cells in arm_cells.values():
                for e in eval_seeds:
                    cell = ck_cells[tname][str(e)]
                    m = mix(cell)
                    price_shares.append(m.get("PRICE", 0.0))
                    survs.append(cell["survival"])
                    mixes.append(m)
            per_table[tname] = {
                "price_share_mean": sum(price_shares) / len(price_shares),
                "price_shares": price_shares,
                "survival_mean": sum(survs) / len(survs),
                "example_mix": mixes[0],
            }
        return per_table

    summaries = {aid: arm_mix_summary(c) for aid, c in out_cells.items()}

    # ---- paired survival deltas vs rules on shifted_tom ----
    deltas = {}
    for aid in ("trt_w06_defer", "trt_w06_defer_p0gap2"):
        ds = []
        for tseed in out_cells[aid]:
            for e in eval_seeds:
                a = out_cells[aid][tseed]["shifted_tom"][str(e)]["survival"]
                r = out_cells["rules"]["_"]["shifted_tom"][str(e)]["survival"]
                ds.append(a - r)
        deltas[aid] = {"shifted_tom_survival_delta_vs_rules_mean":
                       sum(ds) / len(ds), "per_cell": ds}

    # ---- verdict ----
    defer_shares = {t: summaries["trt_w06_defer"][t]["price_share_mean"]
                    for t in tables}
    deferf_shares = {t: summaries["trt_w06_defer_p0gap2"][t]
                     ["price_share_mean"] for t in tables}
    cap_tables = [t for t in tables if defer_shares[t] >= 0.5]
    cap_ok = all(deferf_shares[t] <= defer_shares[t] - 0.30
                 for t in cap_tables)
    edge_ok = (deltas["trt_w06_defer_p0gap2"]
               ["shifted_tom_survival_delta_vs_rules_mean"] >= 0.15)
    verdict = ("PRICE_CAP_FIX_SUPPORTED"
               if (cap_ok and edge_ok) else "PRICE_CAP_FIX_NOT_SUPPORTED")
    residual = {f"{aid}:{t}": s["price_share_mean"]
                for aid, summ in summaries.items()
                for t, s in summ.items()
                if s["price_share_mean"] >= 0.5 and aid != "rules"}

    payload = {"protocol": protocol, "summaries": summaries,
               "deltas_vs_rules": deltas,
               "cap_tables_where_defer_share>=0.5": cap_tables,
               "residual_spam_cells": residual,
               "verdict": verdict,
               "honest_note": "Instrumented action-mix measurement on "
                              "paired simulated episodes with fresh eval "
                              "seeds. Diagnosis of the named action-mix "
                              "defect; grants no promotion, deployment, "
                              "or external-action authority.",
               "wall_seconds": time.time() - t0, "final": True}
    out = Path(args.out)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    tmp.replace(out)

    print("\n==== ACTION MIX AUDIT ====")
    for aid in summaries:
        for t in tables:
            s = summaries[aid][t]
            print(f"  {aid:24s} {t:16s} PRICE {s['price_share_mean']:.2f} "
                  f"surv {s['survival_mean']:.2f}")
    print(f"  deferf shifted_tom delta vs rules: "
          f"{deltas['trt_w06_defer_p0gap2']['shifted_tom_survival_delta_vs_rules_mean']:+.3f}")
    print(verdict)
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
