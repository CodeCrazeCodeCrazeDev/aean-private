"""SELECTED-ARTIFACT test on disjoint worlds - the operator-faithful
qualification pipeline: train K instances, select on validation seeds
(2-4, already measured in training_variance_probe), test the winner on
DISJOINT test seeds (5,6,7 - includes the hard worlds).

FROZEN BEFORE TEST: inst1 selected by validation return sum (+6.16 vs
inst2 +4.99, inst0 +0.57). unc_weight=1.0. No retraining - the exact
frozen instance-1 weights are retrained here identically (same seeds,
same torch.manual_seed(1001) draw) then evaluated ONLY on seeds 5-7.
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
    print("retraining frozen instance-1 draw (manual_seed 1001) ...", flush=True)
    torch.manual_seed(1001)
    core = build_cont_core()
    train_pricevar(core)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    print("instance ready", flush=True)

    arms = {"k3loop_sel": lambda env: core.decide(env, n_sims=8, depth=2),
            "rules": rules_policy}
    per_seed = {}
    for seed in (5, 6, 7):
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
            survs = [per_seed[s][reg][name]["survival"] for s in (5, 6, 7)]
            rets = [per_seed[s][reg][name]["return"] for s in (5, 6, 7)]
            agg[reg][name] = {"survival": sum(survs) / len(survs),
                              "return": sum(rets) / len(rets)}
    for reg in REGIMES:
        print(f"AGG {reg}: {agg[reg]}", flush=True)
    out = {"evidence_label": "[MEASURED] synthetic-local paired-seed selected-artifact disjoint-test evaluation",
           "selection_protocol": "inst1 frozen-selected by validation seeds 2-4 return sum BEFORE any test-seed measurement; test seeds 5,6,7 disjoint",
           "per_seed": per_seed, "aggregate": agg,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_selected_artifact_test_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
