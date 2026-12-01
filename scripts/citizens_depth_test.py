"""Mechanism test: is the citizen failure a DEPTH problem?

Measured env fact: BUILD/HIRE/quality payoffs arrive 2-4 months late
via the pending queue. Depth-2 search structurally cannot value them.
Same MoE core, same data - only search depth changes.

preregistered: depth_rescues = citizens survival(depth3) - survival(depth2) > 0
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, MoETransitionModel
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24
CIT = EconomyConfig(citizen_population=64)

def main():
    t0 = time.time()
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.transition = MoETransitionModel(19, 11, h=256, n_experts=3)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    for seed in (101, 102):
        core.observe_many(collect_pairs(10, seed=seed, horizon=H, cfg=CIT, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H, cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8))
    core.consolidate(wm_epochs=80)
    print("consolidated; evaluating depth 2 vs 3 in citizens ...", flush=True)
    res = {}
    for depth in (2, 3):
        vals = []
        for seed in (2, 3):
            axes = draw_axes(2, 44 + seed)
            pol = lambda env: core.decide(env, n_sims=8, depth=depth)
            r = evaluate_policy(f"d{depth}_s{seed}", pol, axes, CIT, H,
                                seed_base=6000 + seed * 100)
            vals.append({"survival": r.survival_rate, "return": r.mean_return})
            print(f"  depth{depth} s{seed}: surv {r.survival_rate:.2f} ret {r.mean_return:.2f}", flush=True)
        res[depth] = {"survival": sum(v["survival"] for v in vals) / len(vals),
                      "return": sum(v["return"] for v in vals) / len(vals)}
    verdict = {
        "depth2": res[2], "depth3": res[3],
        "depth_rescue_gain": res[3]["survival"] - res[2]["survival"],
        "depth_rescues": bool(res[3]["survival"] > res[2]["survival"]),
        "power_note": "2 seeds x 2 episodes citizens-only, horizon 24",
    }
    out = {"evidence_label": "[MEASURED synthetic-local]", "verdict": verdict,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/citizens_depth_test_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
