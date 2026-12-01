"""Regime-routed hybrid: the strongest remaining neural hypothesis.

Evidence-consistent design: use the ranker ONLY when competitors are
present (where neural repeatedly wins directionally), rules otherwise
(where neural repeatedly fails). If routing works, the hybrid should
weakly dominate rules on every table and strictly win on ToM tables.

Measured against rules and pure puct_gru on 4 tables, paired worlds,
2 seeds x 4 episodes.
"""
import json, time, torch
torch.set_num_threads(1)
from env.economy import EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_ranker)
from belief import PersistTransition
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

def hybrid_policy(neural_pick):
    """Route on rival TYPE: neural only when adaptive (ToM) rivals are
    present - the regime where neural repeatedly wins; rules otherwise.
    (env always builds heuristic competitors; presence is not the signal.)"""
    def pick(env):
        from env.agent_model import RecursiveCompetitor
        adaptive = any(isinstance(c.get("agent"), RecursiveCompetitor)
                       for c in getattr(env, "competitors", []) or [])
        citizens = getattr(env, "population", None) is not None
        # strict gate: neural ONLY with adaptive rivals AND no citizens
        if adaptive and not citizens:
            return neural_pick(env)
        return rules_policy(env)
    return pick

def main():  # definitive long-horizon config: mortality discriminates policies
    t0 = time.time()
    results = {"evidence_label": "[MEASURED synthetic-local]",
               "seeds": [], "run": {"episodes": 4, "horizon": 24,
               "sims": 8, "depth": 2}}
    for seed in (0, 1):
        torch.manual_seed(seed)
        print(f"[seed {seed}] mixed training ...", flush=True)
        pairs = collect_pairs_mixed(24, seed=seed, horizon=24)
        rk = make_ranker("gru")
        pretrain_ranker(rk, pairs, epochs=3)
        neural = puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)
        pols = {"rules": rules_policy, "puct_gru": neural,
                "hybrid": hybrid_policy(neural)}
        axes = draw_axes(4, 100 + seed)
        tabs = {
            "in_distribution": EconomyConfig(),
            "shifted_tom": EconomyConfig(tom_competitors=2),
            "shifted_citizens": EconomyConfig(citizen_population=64),
            "shifted_both": EconomyConfig(tom_competitors=2,
                                          citizen_population=64),
        }
        seed_res = {}
        for tname, cfg in tabs.items():
            seed_res[tname] = {}
            for pname, pol in pols.items():
                r = evaluate_policy(pname, pol, axes, cfg, 24,
                                    seed_base=seed * 1000)
                seed_res[tname][pname] = {"survival": r.survival_rate,
                                          "return": r.mean_return}
                print(f"  seed{seed} {tname} {pname}: "
                      f"surv {r.survival_rate:.2f}", flush=True)
        results["seeds"].append(seed_res)

    agg = {}
    for tname in results["seeds"][0]:
        agg[tname] = {}
        for pname in ("rules", "puct_gru", "hybrid"):
            ss = [s[tname][pname]["survival"] for s in results["seeds"]]
            agg[tname][pname] = {"survival": sum(ss) / len(ss),
                                 "per_seed": ss}
    results["aggregate"] = agg
    dom = all(agg[t]["hybrid"]["survival"] >= agg[t]["rules"]["survival"]
              for t in agg)
    strict = any(agg[t]["hybrid"]["survival"] > agg[t]["rules"]["survival"]
                 for t in agg)
    results["verdict"] = {
        "weakly_dominates_rules": dom,
        "strictly_better_somewhere": strict,
        "routing_hypothesis_confirmed": dom and strict,
        "note": "hybrid must never lose to rules on any table and must "
                "win on at least one â€” paired worlds, 2 seeds x 4ep"}
    results["wall_time_s"] = time.time() - t0
    json.dump(results, open("data/hybrid_routing_eval_h24_v3_strict.json", "w"),
              indent=1)
    print("VERDICT:", json.dumps(results["verdict"]))
    for t in agg:
        print(f"  {t}: " + json.dumps(
            {p: round(v["survival"], 2) for p, v in agg[t].items()}))

if __name__ == "__main__":
    main()
