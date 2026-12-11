"""Complete self-improvement experiment [MEASURED target].

Gap (measured earlier): the 105k GRU ranker survived 0/16
citizen-demand episodes vs 6/16 for rules. Candidate:
ranker_defer — GRU-driven PUCT with an observable-regime defer to
rules on citizen fields.

Protocol via SelfImproveLoop — success criteria LOCKED before eval:
  primary metric: survival_rate on shifted_citizens
  higher_is_better, baseline = rules' fresh-world survival (measured
  in this run, locked as the contract baseline)
  min_delta = -0.01  (must at least match rules; the hypothesis is
                      that defer-recovery preserves non-citizen GRU
                      gains while rescuing the citizen failure)
  regression set: in_distribution survival must be measured
                  (defer must not hurt the base regime)

Three arms on FRESH worlds (eval seed + axes never used in earlier
bakeoffs): rules | puct_gru | ranker_defer(candidate). Then the loop
decides; canary = a second fresh batch; promote only if the canary
also meets the locked contract.

Usage: PYTHONPATH=. python scripts/improvement_experiment.py \
           --episodes 8 --seeds 2 --train-episodes 20
"""
import argparse
import json
import statistics
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_ranker, ranker_defer)
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

from ops import Operator, SelfImproveLoop


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--train-episodes", type=int, default=20)
    ap.add_argument("--eval-seed", type=int, default=90001,
                    help="fresh worlds — never used in earlier runs")
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--horizon", type=int, default=36)
    args = ap.parse_args()

    op = Operator("data/ops-improvement.db")
    try:
        si = SelfImproveLoop(op)

        # --- gap + candidate registered in the loop ---------------
        gid = si.record_capability("citizen_demand_survival", 0.0, 0.5)
        si.diagnose(gid, "GRU ranks actions fine in-dist but its heads "
                         "were trained on base dynamics; under citizen "
                         "demand its Q-estimates are untrustworthy — "
                         "0/16 vs rules 6/16")
        cand = si.propose(
            gid,
            "defer to rules when observable citizen fields are nonzero; "
            "keep GRU-PUUCT everywhere else",
            expected_gain=0.38, confidence=0.6, cost=2.0, risk=0.2,
            info_gain=0.8,
            falsifiers=("defer fires but rules still collapse | "
                        "gate misfires in-dist and costs the GRU its "
                        "ToM/base edge"))
        print(f"[gap] id={gid}  [candidate] id={cand}")

        # --- train the small ranker on mixed dynamics (pre-reg'd) -
        print("[train] collecting pairs + pretraining GRU ranker ...",
              flush=True)
        pairs = collect_pairs_mixed(args.train_episodes, seed=7000,
                                    horizon=args.horizon)
        rk = make_ranker("gru")
        pretrain_ranker(rk, pairs, epochs=3)
        persist = PersistTransition()

        policies = {
            "rules": rules_policy,
            "puct_gru": puct_ranker(rk, persist, n_sims=args.sims,
                                  depth=args.depth),
            "ranker_defer": ranker_defer(rk, persist, n_sims=args.sims,
                                       depth=args.depth),
        }
        tables = {
            "shifted_citizens": EconomyConfig(
                horizon_months=args.horizon, citizen_population=64),
            "in_distribution": EconomyConfig(horizon_months=args.horizon),
        }

        # --- measure the rules baseline FIRST, on the exact axes the
        # candidates will face (draw_axes is deterministic per seed, so
        # every arm plays identical worlds — paired by construction)
        rules_cit = []
        for s in range(args.seeds):
            seed = args.eval_seed + s * 1000
            axes = draw_axes(args.episodes, seed)
            r = evaluate_policy("rules", rules_policy, axes,
                                tables["shifted_citizens"], args.horizon,
                                seed_base=seed)
            rules_cit.append(r.survival_rate)
            print(f"  [baseline] rules citizens s{s}: "
                  f"{r.survival_rate:.2f}", flush=True)
        base = statistics.mean(rules_cit)

        # --- LOCK the contract: same-worlds baseline, min_samples ----
        ecid = si.lock_eval_contract(
            cand, "citizen_demand_survival", "survival_rate",
            higher_is_better=True, baseline=base,
            min_delta=-0.01, min_samples=args.episodes,
            regression_set=["in_distribution"], budget=600.0)
        print(f"[contract] locked id={ecid} — baseline={base:.2f} "
              f"min_delta=-0.01 min_samples={args.episodes} "
              f"regressions=[in_distribution]")

        # --- now the candidates on THE SAME worlds ------------------
        results = {t: {} for t in tables}
        results["shifted_citizens"]["rules"] = rules_cit
        for s in range(args.seeds):
            seed = args.eval_seed + s * 1000
            axes = draw_axes(args.episodes, seed)
            for tname, cfg in tables.items():
                for pname, fn in policies.items():
                    if tname == "shifted_citizens" and pname == "rules":
                        continue          # already measured on these axes
                    r = evaluate_policy(pname, fn, axes, cfg,
                                        args.horizon, seed_base=seed)
                    results[tname].setdefault(pname, []).append(
                        r.survival_rate)
                    print(f"  [{tname}] {pname}: surv "
                          f"{r.survival_rate:.2f} ret "
                          f"{r.mean_return:+.2f}", flush=True)

        surv = {t: {p: statistics.mean(v)
                    for p, v in d.items()} for t, d in results.items()}
        print("\n[measured]", json.dumps(surv, indent=1))

        # --- delta report vs locked contract ------------------------
        deltas = {
            "citizen_demand_survival":
                surv["shifted_citizens"]["ranker_defer"] - base,
            "in_distribution":
                surv["in_distribution"]["ranker_defer"]
                - surv["in_distribution"]["puct_gru"],   # regression probe
        }
        rep = si.report_delta(
            cand, deltas, collateral={"in_distribution":
                                      deltas["in_distribution"]},
            notes=json.dumps(surv))
        print(f"[delta] primary {deltas['citizen_demand_survival']:+.2f} "
              f"-> {rep['decision']}")
        print(f"[decide] {si.decide(cand)}")

        # --- canary: a THIRD fresh batch — candidate AND baseline on
        # the SAME worlds, plus the required regression metric --------
        if si.decide(cand) == "canary":
            seed = args.eval_seed + 99000
            axes = draw_axes(args.episodes, seed)
            rc = evaluate_policy("ranker_defer", policies["ranker_defer"],
                                 axes, tables["shifted_citizens"],
                                 args.horizon, seed_base=seed)
            rb = evaluate_policy("rules", rules_policy, axes,
                                 tables["shifted_citizens"],
                                 args.horizon, seed_base=seed)
            rg = evaluate_policy("ranker_defer", policies["ranker_defer"],
                                 axes, tables["in_distribution"],
                                 args.horizon, seed_base=seed)
            si.record_canary(cand, "survival_rate", rc.survival_rate,
                             n=args.episodes)
            si.record_canary(cand, "in_distribution",
                             rg.survival_rate, n=args.episodes)
            print(f"[canary] candidate {rc.survival_rate:.2f} vs "
                  f"same-worlds rules {rb.survival_rate:.2f} "
                  f"(n={args.episodes}); in-dist {rg.survival_rate:.2f}")
            try:
                si.promote(cand)
                print("[promote] PROMOTED — contract met in canary")
            except PermissionError as e:
                print(f"[promote] DENIED — {e}")

        print(f"[policy] {si.improvement_policy()}")

        # --- frozen candidate: rerun across ALL FOUR regimes --------
        # save weights + provenance, per-world results, CIs. Small-RL
        # eval needs uncertainty statements (arXiv:2108.13264).
        import torch
        ckpt = {"ranker_state": rk.state_dict(),
                "ranker_kind": "gru", "train_seed": 7000,
                "train_episodes": args.train_episodes,
                "sims": args.sims, "depth": args.depth,
                "transition": "persist", "frozen_at": time.time()}
        os.makedirs("data", exist_ok=True)
        torch.save(ckpt, "data/ranker_defer_frozen.pt")

        all4 = {
            "in_distribution": EconomyConfig(
                horizon_months=args.horizon),
            "shifted_tom": EconomyConfig(
                horizon_months=args.horizon, tom_competitors=2),
            "shifted_citizens": EconomyConfig(
                horizon_months=args.horizon, citizen_population=64),
            "shifted_both": EconomyConfig(
                horizon_months=args.horizon, tom_competitors=2,
                citizen_population=64),
        }
        frozen_results = {}
        eval_seeds = [args.eval_seed + 200000 + s * 1000
                      for s in range(args.seeds)]
        for tname, cfg in all4.items():
            for pname, fn in {"rules": rules_policy,
                              "ranker_defer": policies[
                                  "ranker_defer"]}.items():
                per_seed, per_world = [], []
                for seed in eval_seeds:
                    axes = draw_axes(args.episodes, seed)
                    r = evaluate_policy(pname, fn, axes, cfg,
                                        args.horizon, seed_base=seed)
                    per_seed.append(r.survival_rate)
                    per_world.append({
                        "seed": seed, "survival": r.survival_rate,
                        "mean_return": r.mean_return,
                        "deaths": r.deaths})
                m = statistics.mean(per_seed)
                se = (statistics.stdev(per_seed) / len(per_seed) ** 0.5
                      if len(per_seed) > 1 else float("nan"))
                frozen_results.setdefault(tname, {})[pname] = {
                    "survival_mean": m, "survival_se": se,
                    "ci95": [m - 1.96 * se, m + 1.96 * se]
                    if len(per_seed) > 1 else None,
                    "per_world": per_world}
                print(f"  [{tname}] {pname}: {m:.2f} +/- {se:.2f} "
                      f"(95% CI {m-1.96*se:.2f}..{m+1.96*se:.2f})",
                      flush=True)

        with open("data/ranker_defer_results.json", "w") as f:
            json.dump({"eval_seeds": eval_seeds,
                       "episodes_per_seed": args.episodes,
                       "train_seed": 7000,
                       "frozen_ckpt": "data/ranker_defer_frozen.pt",
                       "regimes": frozen_results}, f, indent=1)
        print("[saved] data/ranker_defer_frozen.pt + "
              "data/ranker_defer_results.json")
        print("[db]", os.path.abspath("data/ops-improvement.db"))
    finally:
        op.db.close()


if __name__ == "__main__":
    main()
