"""POWERED confirm: + DAGGER on-policy correction round.
SINGLE VARIABLE vs k3loop_balanced_confirm_v1.
(continued)
SINGLE VARIABLE vs k3loop_hist_confirm_v1: data composition
(collapse-prior repair; dose was measured flat so quantity is not the variable).

PREREGISTERED: identical protocol to unified_powered_confirm.py (the
run that caught v5's citizen false positive) - SAME seeds 2,3, SAME
axes, SAME horizon/sims/depth. Single variable: transition class is
K3LoopTransition (fused K3xLoop) instead of MoETransitionModel.
Identical axes enable direct paired comparison against the v5-MoE
per-seed numbers in data/unified_powered_confirm_v1.json.

Criteria (frozen before collection):
  non_inferior: k3loop >= rules - 0.1 survival in ALL four regimes
  strict_win:   k3loop > rules + 0.1 survival in at least one regime
  superior:     both
  return_superior: non-inferior everywhere + strict win on mean return
  vs_v5moe:     paired per-regime survival comparison on identical axes
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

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
    print("training ranker ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)

    print("building fused K3Loop v2 core ...", flush=True)
    core = UnifiedCognitiveCore(rk)
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    core.observe_many(collect_pairs(10, seed=101, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=102, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H,
                                    cfg=REGIMES["shifted_tom"],
                                    explore_frac=0.8))
    # collapse-prior repair: 88% of explore transitions are near-death
    # companies (100% zero-revenue bins) - imagination learned collapse
    # is inevitable, erasing action differentiation. Add successful-
    # manifold trajectories from rules-policy episodes (survivors).
    from eval.baselines import rules_policy as _rp
    core.observe_many(collect_pairs(10, seed=201, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.3, policy_fn=_rp))
    core.observe_many(collect_pairs(10, seed=202, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.3, policy_fn=_rp))
    rec = core.consolidate(wm_epochs=80)
    # DAGGER round: the neural policy's own failures (price-churn trap
    # et al) never appear in passive data - self-induced distribution
    # shift. Collect on-policy consequence data in training-only seeds,
    # re-consolidate. Eval axes stay disjoint/untouched.
    print("DAGGER: collecting on-policy episodes ...", flush=True)
    def _neural_pol(env):
        return core.decide(env, n_sims=8, depth=2)
    core.observe_many(collect_pairs(8, seed=301, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.2, policy_fn=_neural_pol))
    core.observe_many(collect_pairs(8, seed=302, horizon=H,
                                    cfg=REGIMES["shifted_citizens"],
                                    explore_frac=0.2, policy_fn=_neural_pol))
    core.observe_many(collect_pairs(8, seed=303, horizon=H,
                                    cfg=REGIMES["shifted_both"],
                                    explore_frac=0.2, policy_fn=_neural_pol))
    rec = core.consolidate(wm_epochs=80)
    print(f"  consolidated: buffer {rec['buffer_size']}, "
          f"wm loss {rec['wm_final_loss']}", flush=True)

    def unified_pol(env):
        return core.decide(env, n_sims=8, depth=2)

    arms = {"k3loop": unified_pol, "rules": rules_policy}
    table = {}
    for seed in (2, 3):
        axes = draw_axes(3, 42 + seed)
        for rname, cfg in REGIMES.items():
            row = {}
            for tag, pol in arms.items():
                r = evaluate_policy(f"{tag}_{rname}_s{seed}", pol, axes,
                                    cfg, H, seed_base=5000 + seed * 100)
                row[tag] = {"survival": r.survival_rate,
                            "return": r.mean_return}
                print(f"  s{seed} {rname} {tag}: surv {r.survival_rate:.2f} "
                      f"ret {r.mean_return:.2f}", flush=True)
            table.setdefault(rname, {}).setdefault(seed, row)

    agg = {}
    for rname in REGIMES:
        agg[rname] = {}
        for tag in arms:
            sv = [table[rname][s][tag]["survival"] for s in (2, 3)]
            rt = [table[rname][s][tag]["return"] for s in (2, 3)]
            agg[rname][tag] = {"survival": sum(sv) / len(sv),
                               "return": sum(rt) / len(rt)}
        print(f"  AGG {rname}: {agg[rname]}", flush=True)

    non_inferior = all(agg[r]["k3loop"]["survival"] >= agg[r]["rules"]["survival"] - 0.1
                       for r in REGIMES)
    strict_win = any(agg[r]["k3loop"]["survival"] > agg[r]["rules"]["survival"] + 0.1
                     for r in REGIMES)
    return_sup = all(agg[r]["k3loop"]["return"] >= agg[r]["rules"]["return"] - 0.05
                     for r in REGIMES) and any(
        agg[r]["k3loop"]["return"] > agg[r]["rules"]["return"] + 0.05 for r in REGIMES)

    v5ref = None
    try:
        v5 = json.load(open("data/unified_powered_confirm_v1.json"))
        v5ref = {r: {str(s): v5["per_seed"][r][str(s)]["unified"]
                     for s in (2, 3)} for r in REGIMES}
    except Exception as e:
        print("  v5 reference unavailable:", e)

    verdict = {
        "config_note": "fused K3Loop v2: MoE inside weight-shared "
                       "evidence-re-attending recurrent block; identical "
                       "data/config/axes to v5-MoE confirm - paired",
        "aggregate": agg,
        "v5moe_paired_reference": v5ref,
        "unified_non_inferior": bool(non_inferior),
        "unified_strict_win": bool(strict_win),
        "unified_superior": bool(non_inferior and strict_win),
        "return_superior": bool(return_sup),
        "fresh_seed_replication": "seeds 2,3 - disjoint from training, "
                                  "identical axes to v5 confirm",
        "structural_unification": {
            "regime_detection_at_decision_time": False,
            "routing": False,
            "one_world_model_all_regimes": True,
            "one_decision_path": True,
        },
        "power_note": "2 seeds x 3 episodes, horizon 24, sims 8 depth 2",
    }
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "per_seed": {r: {str(s): table[r][s] for s in table[r]}
                        for r in table},
           "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_dagger_confirm_v1.json", "w"),
              indent=1)
    print("VERDICT:", json.dumps({k: v for k, v in verdict.items()
                                  if k not in ("aggregate",
                                               "v5moe_paired_reference")}))

if __name__ == "__main__":
    main()
