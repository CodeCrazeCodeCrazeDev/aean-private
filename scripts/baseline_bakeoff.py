"""Baseline bake-off: does the planning stack beat hand-written rules?

Tables:
  in-distribution -- the env config the world model trained on
  shifted_tom     -- ToM-2 rivals only (ablation: which shift hurts?)
  shifted_citizens-- citizen-driven demand only
  shifted_both    -- ToM-2 rivals + citizen demand (unseen combo)

Paired design: every policy plays the SAME episode worlds (same axes
draws, same env seeds) so differences are policy differences, not luck.
Multiple --seeds produce seed-level mean +/- SE: small evals mislead
without an uncertainty statement.

Reproducibility: --save-ckpt writes the trained model + a config JSON
recording every knob that produced the numbers.

Usage:
  PYTHONPATH=. python scripts/baseline_bakeoff.py --episodes 6 --seeds 3
  PYTHONPATH=. python scripts/baseline_bakeoff.py --quick
  PYTHONPATH=. python scripts/baseline_bakeoff.py --no-model
"""

import argparse
import json
import random
import statistics
import time

import torch

from aean import AEANModel, aean_tiny
from env.economy import EconomyConfig
from eval.baselines import (bakeoff_table, draw_axes, evaluate_policy,
                            random_policy, rules_policy, policy_argmax,
                            wm_greedy, flat_search, puct_search,
                            puct_gated, puct_det, puct_defer, puct_ranker,
                            voi_probe, env_oracle)
from belief import (PersistTransition, RidgeTransition,
                    NoiseTransition)


def build_policies(model, sims: int, depth: int,
                   train_pairs=None) -> dict:
    rng = random.Random(7)
    # E1: ridge transition fit on the same pairs the WM trained on, so
    # the comparison isolates the transition model, not the data
    det = {"puct_persist": PersistTransition(),
           "puct_noise": NoiseTransition(seed=rng.randint(0, 10 ** 6))}
    if train_pairs:
        det["puct_ridge"] = RidgeTransition.fit(train_pairs)
    pol = {
        "random":        random_policy(rng),
        "rules":         rules_policy,
        "policy_argmax": policy_argmax(model),
        "wm_greedy":     wm_greedy(model),
        "env_oracle":    env_oracle(horizon=8),
        "flat_search":   flat_search(model, iterations=sims),
        "puct":          puct_search(model, n_sims=sims, depth=depth),
        "puct_gated":    puct_gated(model, n_sims=sims, depth=depth),
        "puct_defer":    puct_defer(model, n_sims=sims, depth=depth),
        "voi_probe":     voi_probe(model, depth=depth),
        **{name: puct_det(model, tr, n_sims=sims, depth=depth)
           for name, tr in det.items()},
    }
    # E3: small rankers trained on the same pairs, evaluated with the
    # same persist transition — isolates whether 120k heads suffice
    if train_pairs:
        from aean.ranker import make_ranker
        from training.ranker_pretrain import pretrain_ranker
        persist = PersistTransition()
        for kind in ("gru", "mlp"):
            rk = make_ranker(kind)
            res = pretrain_ranker(rk, train_pairs, epochs=3)
            print(f"  [{kind} ranker] value {res['value_loss_history'][-1]:.3f}"
                  f" reward {res['reward_loss_history'][-1]:.3f}"
                  f" policy {res['policy_loss_history'][-1]:.3f}"
                  f" unc {res['unc_loss_history'][-1]:.3f}")
            pol[f"puct_{kind}"] = puct_ranker(rk, persist,
                                              n_sims=sims, depth=depth)
    return pol


TABLES = {
    "in_distribution":  lambda h: EconomyConfig(),
    "shifted_tom":      lambda h: EconomyConfig(tom_competitors=2),
    "shifted_citizens": lambda h: EconomyConfig(citizen_population=64),
    "shifted_both":     lambda h: EconomyConfig(tom_competitors=2,
                                              citizen_population=64),
}

MIXED_TRAIN_CONFIGS = [
    EconomyConfig(),
    EconomyConfig(tom_competitors=2),
    EconomyConfig(citizen_population=64),
    # shifted_both is intentionally HELD OUT of training -- it stays the
    # honest eval condition
]


def run_table(policies: dict, cfg: EconomyConfig, axes: list,
              horizon: int, seed: int) -> dict:
    out = {}
    for pname, fn in policies.items():
        t0 = time.time()
        out[pname] = evaluate_policy(pname, fn, axes, cfg, horizon,
                                     seed_base=seed * 1000)
        r = out[pname]
        print(f"    {pname}: surv {r.survival_rate:.2f} "
              f"ret {r.mean_return:+.2f} "
              f"({time.time() - t0:.0f}s)", flush=True)
    return out


def merge(seed_results: list) -> dict:
    """Seed-level aggregate: mean +- SE across seeds per policy. Small
    evals mislead -- this is the uncertainty statement."""
    names = seed_results[0]
    agg = {}
    for pname in names:
        survs = [r[pname].survival_rate for r in seed_results]
        rets = [r[pname].mean_return for r in seed_results]
        deaths = {}
        pre = {}
        for r in seed_results:
            for k, v in r[pname].deaths.items():
                deaths[k] = deaths.get(k, 0) + v
            pre.update(r[pname].pre_death_examples)
        n = len(survs)
        agg[pname] = {
            "survival": statistics.mean(survs),
            "survival_se": (statistics.stdev(survs) / n ** 0.5
                            if n > 1 else 0.0),
            "return": statistics.mean(rets),
            "return_se": (statistics.stdev(rets) / n ** 0.5
                          if n > 1 else 0.0),
            "deaths": deaths, "pre_death": pre,
            "per_seed_survival": survs,
        }
    return agg


def report_agg(agg: dict) -> str:
    rows = ["| policy | survival mean+/-SE | return mean+/-SE | deaths |",
            "|---|---|---|---|"]
    for p, a in agg.items():
        rows.append(f"| {p} | {a['survival']:.2f} +/- {a['survival_se']:.2f} "
                    f"| {a['return']:+.2f} +/- {a['return_se']:.2f} "
                    f"| {a['deaths']} |")
    return "\n".join(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=6)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--train-episodes", type=int, default=50)
    ap.add_argument("--sims", type=int, default=8)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--seed-start", type=int, default=0,
                    help="first seed index (resume a partially-finished "
                         "multi-seed run without redoing done seeds)")
    ap.add_argument("--seeds", type=int, default=1,
                    help="training seeds; results aggregate mean +/- SE")
    ap.add_argument("--eval-seed", type=int, default=100)
    ap.add_argument("--tables", default="in_distribution,shifted_both",
                    help="comma subset of " + ",".join(TABLES))
    ap.add_argument("--ablation", action="store_true",
                    help="run all four tables (the failure decomposition)")
    ap.add_argument("--mixed", action="store_true",
                    help="train on mixed dynamics (tom + citizens + base),"
                         " holding out the combined condition")
    ap.add_argument("--policies", default="",
                    help="comma subset of policies (fill-in runs)")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--no-model", action="store_true")
    ap.add_argument("--save-ckpt", default="")
    ap.add_argument("--load-ckpt", default="",
                    help="load a saved checkpoint instead of training")
    ap.add_argument("--out", type=str, default="")
    args = ap.parse_args()

    if args.quick:
        args.episodes, args.train_episodes = 3, 20
        args.sims = min(args.sims, 8)
        args.horizon = min(args.horizon, 18)
        args.seeds = 1

    torch.set_num_threads(1)  # tiny model: threadpool thrashes a paged box
    table_names = list(TABLES) if args.ablation else \
        args.tables.split(",")

    run_cfg = vars(args)
    all_out = {"run_config": run_cfg, "seeds": []}
    seed_results = []   # live EvalResult objects for merge()

    for seed_i in range(args.seed_start, args.seeds):
        torch.manual_seed(seed_i)
        model = AEANModel(aean_tiny())
        fit_pairs = None

        if args.load_ckpt and seed_i == 0:
            ckpt = torch.load(args.load_ckpt, weights_only=False)
            model.load_state_dict(ckpt["state"])
            print(f"loaded checkpoint {args.load_ckpt} "
                  f"(from run {ckpt.get('run_config', {})})")
        elif not args.no_model:
            from training.wm_pretrain import (collect_pairs,
                                              collect_pairs_mixed,
                                              pretrain_wm)
            print(f"[seed {seed_i}] training world model on "
                  f"{args.train_episodes} episodes "
                  f"({'mixed dynamics' if args.mixed else 'default'}) ...")
            if args.mixed:
                pairs = collect_pairs_mixed(
                    n_episodes=args.train_episodes, seed=seed_i,
                    horizon=args.horizon)
            else:
                pairs = collect_pairs(n_episodes=args.train_episodes,
                                      seed=seed_i)
            res = pretrain_wm(model, pairs, epochs=2)
            fit_pairs = pairs
            print(f"  wm {res['wm_loss_history'][-1]:.3f} | "
                  f"value {res['value_loss_history'][-1]:.3f} | "
                  f"reward {res['reward_loss_history'][-1]:.3f} | "
                  f"unc {res['unc_loss_history'][-1]:.3f} | "
                  f"policy {res['policy_loss_history'][-1]:.3f}")
        model.eval()

        if args.save_ckpt and seed_i == 0:
            torch.save({"cfg": vars(model.cfg),
                        "state": model.state_dict(),
                        "run_config": run_cfg,
                        "saved_at": time.time()}, args.save_ckpt)
            print(f"checkpoint -> {args.save_ckpt}")

        # puct_ridge needs the training pairs; under --load-ckpt they
        # weren't collected this run, so fit on a deterministic fresh
        # mixed sample instead (same distribution, new seed)
        want = set(args.policies.split(",")) if args.policies else None
        if want and "puct_ridge" in want and fit_pairs is None \
                and not args.no_model:
            from training.wm_pretrain import collect_pairs_mixed
            fit_pairs = collect_pairs_mixed(
                n_episodes=args.train_episodes, seed=seed_i,
                horizon=args.horizon)

        policies = build_policies(model, args.sims, args.depth,
                                  train_pairs=fit_pairs)
        if want:
            policies = {k: v for k, v in policies.items() if k in want}
        if args.no_model:
            policies = {k: policies[k] for k in
                        ("random", "rules", "env_oracle")}
        elif args.quick:
            policies = {k: policies[k] for k in
                        ("random", "rules", "policy_argmax", "wm_greedy",
                         "env_oracle", "puct")}

        axes = draw_axes(args.episodes, args.eval_seed)
        seed_tables = {}
        for tname in table_names:
            print(f"  [seed {seed_i}] table {tname}", flush=True)
            cfg = TABLES[tname](args.horizon)
            cfg.horizon_months = args.horizon
            cfg.seed = args.eval_seed + seed_i
            seed_tables[tname] = run_table(policies, cfg, axes,
                                           args.horizon,
                                           args.eval_seed + seed_i)
            if args.out:   # crash-resilient: persist after EVERY table
                ser = dict(all_out)
                ser["seeds"] = list(all_out["seeds"]) + [
                    {t: {p: vars(r) for p, r in res.items()}
                     for t, res in seed_tables.items()}]
                with open(args.out + ".partial", "w",
                          encoding="utf-8") as f:
                    json.dump(ser, f, indent=2, default=str)
        seed_results.append(seed_tables)
        all_out["seeds"].append(
            {t: {p: vars(r) for p, r in res.items()}
             for t, res in seed_tables.items()})

    # ---- aggregate across seeds and report ----
    for tname in table_names:
        agg = merge([s[tname] for s in seed_results])
        print(f"\n=== {tname} (n={len(seed_results)} seed(s)) ===")
        print(report_agg(agg))
        # what the states looked like right before each death mode
        seen = set()
        for p, a in agg.items():
            for death, recs in a["pre_death"].items():
                if death in seen or not recs:
                    continue
                seen.add(death)
                last = recs[-1]
                print(f"  pre-death[{death}] ({p}): month {last['month']} "
                      f"cash={last['obs']['cash']:.2f} "
                      f"share={last['obs']['share']:.3f} "
                      f"burn={last['obs']['burn']:.3f} "
                      f"regime={last['regime']} val={last['val']:.2f}")

    # ---- verdict ----
    print("\n=== VERDICT ===")
    if "in_distribution" in table_names:
        agg_in = merge([s["in_distribution"] for s in seed_results])
        rules = agg_in.get("rules")
        oracle = agg_in.get("env_oracle")
        learned = [p for p in ("policy_argmax", "wm_greedy", "flat_search",
                               "puct", "puct_gated") if p in agg_in]
        if rules is None:
            print("(no rules baseline in this run -- verdict skipped)")
        else:
            winners = [p for p in learned
                       if agg_in[p]["survival"] > rules["survival"]]
            if oracle and (oracle["survival"] <= rules["survival"]
                           and oracle["return"] <= rules["return"]):
                print("env_oracle does not beat rules on survival or "
                      "return:")
                print("no headroom for search in this env.")
            elif winners:
                print(f"learned policies beating rules on survival: "
                      f"{winners}")
            else:
                print("NO learned policy beat the rules baseline on "
                      "survival.")
                print("At current world-model fidelity, search inside "
                      "the learned")
                print("model adds no measurable advantage -- the "
                      "bottleneck is")
                print("model quality, not search depth.")
            if oracle:
                print(f"oracle headroom: "
                      f"{oracle['return'] - rules['return']:+.2f}"
                      " return above rules -- what a perfect model "
                      "could buy")
    else:
        print("(subset run -- verdict needs in_distribution)")
        learned = [p for p in ("policy_argmax", "wm_greedy", "flat_search",
                               "puct", "puct_gated")
                   if any(p in s.get(table_names[0], {})
                          for s in seed_results)]
    for tname in table_names:
        if tname == "in_distribution":
            continue
        agg_s = merge([s[tname] for s in seed_results])
        if "rules" not in agg_s:
            continue   # subset run without the reference baseline
        for p in learned:
            if p in agg_s:
                d = agg_s[p]["survival"] - agg_s["rules"]["survival"]
                print(f"[circularity] {p} shifted advantage vs rules: "
                      f"{d:+.2f}")

    print("\nHonest scope note: wins here are inside a hand-built economy.")
    print("They justify the search machinery, not real-world validity --")
    print("that still requires realized outcomes from a real venture.")

    if args.out:
        all_out["aggregate"] = {
            t: {p: {k: v for k, v in a.items() if k != "pre_death"}
                for p, a in merge([s[t] for s in
                                   seed_results]).items()}
            for t in table_names}
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(all_out, f, indent=2, default=str)
        print(f"results -> {args.out}")


if __name__ == "__main__":
    main()
