"""FROZEN-ARTIFACT qualification: train the canonical stack ONCE, freeze
the weights, evaluate the FIXED artifact at 6-seed power. Eliminates
training stochasticity from the eval - every prior run retrained,
confounding pipeline variance with policy quality.

Arms (identical frozen weights, single decision-time variable):
  k3loop_d2        - continuous PUCT depth-2
  k3loop_d2_unc    - same + uncertainty penalty 1.0
  rules            - baseline
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.ranker_pretrain import pretrain_ranker
from scripts.train_cont_cache import build_cont_core
from scripts.k3loop_pricevar_confirm import train_pricevar

H = 24
REGIMES = {
    "in_distribution": EconomyConfig(),
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True,
                                  citizen_population=64),
}

def main():
    t0 = time.time()
    print("training canonical artifact ONCE ...", flush=True)
    core = build_cont_core()
    rec = train_pricevar(core)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               "data/frozen_artifact_v1.pt")
    print(f"  frozen: buffer {rec['buffer_size']}", flush=True)

    def pol_d2(env):
        return core.decide(env, n_sims=8, depth=2)
    core.unc_weight = 1.0
    def pol_unc(env):
        return core.decide(env, n_sims=8, depth=2)
    core.unc_weight = 0.0   # decided per-arm below via wrapper

    # wrappers that set the flag per call (decide reads it live)
    def make_pol(w):
        def p(env):
            core.unc_weight = w
            return core.decide(env, n_sims=8, depth=2)
        return p

    arms = {"k3loop_d2": make_pol(0.0), "k3loop_d2_unc": make_pol(1.0),
            "rules": rules_policy}
    per_seed = {}
    for seed in (2, 3, 4, 5, 6, 7):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            for name, pol in arms.items():
                res = evaluate_policy(f"{name}_{reg}", pol, axes, cfg=cfg,
                                      horizon=H, seed_base=5000 + seed * 100)
                per_seed.setdefault(seed, {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate, "return": res.mean_return}
                print(f"  s{seed} {reg} {name}: surv {res.survival_rate:.2f} "
                      f"ret {res.mean_return:+.2f}", flush=True)

    agg = {}
    for reg in REGIMES:
        agg[reg] = {}
        for name in arms:
            survs = [per_seed[s][reg][name]["survival"] for s in (2, 3, 4, 5, 6, 7)]
            rets = [per_seed[s][reg][name]["return"] for s in (2, 3, 4, 5, 6, 7)]
            agg[reg][name] = {"survival": sum(survs) / len(survs),
                              "return": sum(rets) / len(rets)}
    for reg in REGIMES:
        print(f"AGG {reg}: {agg[reg]}", flush=True)

    out = {"evidence_label": "[MEASURED] synthetic-local paired-seed frozen-artifact evaluation",
           "per_seed": per_seed, "aggregate": agg,
           "config_note": "FIXED frozen artifact (single training instance, no retrain variance), 6 seeds x 3 episodes, depth-2 sims-8, unc-penalty arm shares identical weights",
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_frozen_artifact_6seed_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
