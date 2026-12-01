"""K3Loop spot-check on the exact v5 axes (seed-deterministic paired
comparison against unified_superiority_h24_v5_moe seed-0 numbers).
1 seed x 3 eps x 3 regimes, horizon 24. Proof-scale only."""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24
REGIMES = {
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
}
V5_SEED0 = {"shifted_tom": 1.00, "shifted_citizens": 1.00, "shifted_both": 1.00}

def main():
    t0 = time.time()
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.transition = K3LoopTransition(19, 11, loop_passes=2)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    for seed in (101, 102):
        core.observe_many(collect_pairs(10, seed=seed, horizon=H,
                                        cfg=EconomyConfig(citizen_population=64), explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H,
                                    cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8))
    core.consolidate(wm_epochs=80)
    print("consolidated, evaluating ...", flush=True)
    out = {"evidence_label": "[MEASURED synthetic-local]", "regimes": {}}
    axes = draw_axes(3, 42)
    for rname, cfg in REGIMES.items():
        pol = lambda env: core.decide(env, n_sims=8, depth=2)
        r = evaluate_policy(f"k3loop_{rname}", pol, axes, cfg, H, seed_base=5000)
        out["regimes"][rname] = {"survival": r.survival_rate, "return": r.mean_return,
                                 "v5_seed0_reference": V5_SEED0[rname]}
        print(f"  {rname}: surv {r.survival_rate:.2f} ret {r.mean_return:.2f} "
              f"(v5 ref {V5_SEED0[rname]:.2f})", flush=True)
    out["wall_time_s"] = time.time() - t0
    json.dump(out, open("data/k3loop_spotcheck_v1.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
