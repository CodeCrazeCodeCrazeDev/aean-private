"""ONTOLOGY-DECOMPOSITION confirm: constraints {equity,team} only,
month unconstrained - tests the aging-composition hypothesis: exact month
aging compresses perceived horizon at fixed depth, penalizing patient
strategies in slow-feedback regimes. Original docstring:: single variable vs clean-stack -
ontology_constrained imagination (exact hard constraints in next_cont).
Paired against cleanstack rows on identical seeds 5-7.
Original cleanstack docstring:: single variable vs the frozen instance-1 pipeline -
training data reset-filtered (first-step off-manifold transitions removed).
Identical seeds (manual_seed 1001), identical pipeline structure, identical
eval protocol (seeds 5-7, four regimes, unc_weight 1.0, n_sims 8 depth 2).
Paired against data/k3loop_selected_artifact_test_v1.json rows.
Preregistered decision rule: adopt the filter if survival does not degrade
in any regime AND (returns or slow-regime survival improve); eliminate if
slow-regime survival degrades further."""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
import training.wm_pretrain as wm
_orig_cp, _orig_cpm = wm.collect_pairs, wm.collect_pairs_mixed
def cp_f(*a, **k): return wm.drop_reset_transients(_orig_cp(*a, **k))
def cpm_f(*a, **k): return wm.drop_reset_transients(_orig_cpm(*a, **k))
import scripts.train_cont_cache as tcc
tcc.collect_pairs = cp_f
tcc.collect_pairs_mixed = cpm_f
import scripts.k3loop_pricevar_confirm as pvc
pvc.collect_pairs = cp_f
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.ranker_pretrain import pretrain_ranker
H = 24
REGIMES = {
    "in_distribution": EconomyConfig(),
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
}
def main():
    t0 = time.time()
    print("training clean-stack instance (manual_seed 1001, reset-filtered) ...", flush=True)
    torch.manual_seed(1001)
    core = tcc.build_cont_core()
    pvc.train_pricevar(core)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    core.transition.ontology_constrained = {"equity", "team"}
    print("clean instance ready", flush=True)
    arms = {"k3loop_ocdecomp": lambda env: core.decide(env, n_sims=8, depth=2),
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
    out = {"evidence_label": "[MEASURED] single-variable reset-filter paired confirm vs frozen instance-1",
           "per_seed": per_seed, "aggregate": agg, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_ocdecompstack_confirm_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
