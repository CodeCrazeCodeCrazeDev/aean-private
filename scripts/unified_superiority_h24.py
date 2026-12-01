"""THE unification experiment: is ONE architecture superior?

PREREGISTERED protocol (frozen in this file before collection):

  architecture under test: UnifiedCognitiveCore
    - ONE neural action-conditional world model, trained on
      MIXED-REGIME experience (base + tom + citizens in one buffer,
      no regime tags used at decision time - there is no decision-time
      regime detection anywhere in the architecture)
    - ONE decision path: PUCT over the learned imagination
    - no routing, no hybrid switching, no retrieval vetoes

  comparison arms:
    rules        - the operational default (trivial-baseline reference)
    persist      - the same ranker over persistence imagination: the
                   fragmented architecture's best neural component

  eval: horizon 24 (mortality-discriminative), 2 seeds x 3 episodes
        per regime per arm, paired axes across arms within seed

PREREGISTERED superiority criteria:
  unified_non_inferior = unified >= rules - 0.1 in ALL four regimes
  unified_strict_win   = unified > rules + 0.1 in at least one regime
  unified_superior     = both, with no routing anywhere (structural)
  fragmentation_cost   = persist survival deficit vs unified per regime
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy, puct_ranker
from belief import PersistTransition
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

    print("building unified core: mixed-regime experience, "
          "one consolidation ...", flush=True)
    core = UnifiedCognitiveCore(rk)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    rec = core.consolidate(wm_epochs=80)
    print(f"  consolidated: buffer {rec['buffer_size']} transitions, "
          f"final wm loss {rec['wm_final_loss']}", flush=True)

    def unified_pol(env):
        return core.decide(env, n_sims=8, depth=2)

    persist_pol = puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)
    arms = {"unified": unified_pol, "rules": rules_policy,
            "persist": persist_pol}

    table = {}
    for seed in (0, 1):
        axes = draw_axes(3, 42 + seed)
        for rname, cfg in REGIMES.items():
            row = {}
            for tag, pol in arms.items():
                r = evaluate_policy(f"{tag}_{rname}_s{seed}", pol, axes,
                                    cfg, H, seed_base=5000 + seed * 100)
                row[tag] = r.survival_rate
                print(f"  s{seed} {rname} {tag}: {r.survival_rate:.2f}",
                      flush=True)
            table.setdefault(rname, {}).setdefault(seed, row)

    # aggregate across seeds
    agg = {}
    for rname in REGIMES:
        agg[rname] = {}
        for tag in arms:
            vals = [table[rname][s][tag] for s in (0, 1)]
            agg[rname][tag] = sum(vals) / len(vals)
        print(f"  AGG {rname}: {agg[rname]}", flush=True)

    non_inferior = all(agg[r]["unified"] >= agg[r]["rules"] - 0.1
                       for r in REGIMES)
    strict_win = any(agg[r]["unified"] > agg[r]["rules"] + 0.1
                     for r in REGIMES)
    verdict = {
        "aggregate": agg,
        "unified_non_inferior": non_inferior,
        "unified_strict_win": strict_win,
        "unified_superior": bool(non_inferior and strict_win),
        "fragmentation_cost": {
            r: round(agg[r]["unified"] - agg[r]["persist"], 3)
            for r in REGIMES},
        "structural_unification": {
            "regime_detection_at_decision_time": False,
            "routing": False,
            "one_world_model_all_regimes": True,
            "one_decision_path": True,
        },
        "power_note": "2 seeds x 3 episodes, horizon 24, sims 8 depth 2",
        "consolidation": rec,
    }
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "per_seed": {r: {str(s): table[r][s] for s in table[r]}
                        for r in table},
           "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/unified_superiority_h24_v1.json", "w"),
              indent=1)
    print("VERDICT:", json.dumps({k: v for k, v in verdict.items()
                                  if k != "aggregate"}))

if __name__ == "__main__":
    main()
