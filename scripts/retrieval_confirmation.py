"""PREREGISTERED confirmation of retrieval-continual learning +
cross-regime transfer test.

Protocol frozen in this file before any data collection:
  memory: gathered in CITIZENS only, 6 episodes per seed, pure neural
  eval:   2 seeds x 3 episodes, horizon 18, per regime per arm
  arms:   pure_neural, retrieval_augmented, rules
  regimes: citizens (same-regime replication), tom (cross-regime
           transfer: does citizens-gathered memory help or HURT?)

preregistered verdicts:
  replication_positive = mean citizens gain (retr - pure) > 0 in BOTH seeds
  transfer_harmful     = mean tom gain (retr - pure) < -0.1
  transfer_positive    = mean tom gain (retr - pure) > +0.1
  transfer_neutral     = otherwise -> memory is regime-specific,
                         implying retrieval must be regime-tagged
  beats_trivial        = retr citizens survival >= rules - 0.1
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, "scripts")
from retrieval_continual_eval import retrieval_policy, build_memories
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy, puct_ranker
from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 18

def neural_of(rk):
    return puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)

def main():
    t0 = time.time()
    print("training base ranker ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    cit = EconomyConfig(citizen_population=64)
    tom = EconomyConfig(tom_competitors=True)

    per_seed = []
    for seed in (7, 8):
        print(f"--- seed {seed}: gathering citizens memory ...", flush=True)
        mo, ma, mstats = build_memories(neural_of(rk), cit, 6, seed=seed,
                                        horizon=H)
        print(f"  memory: {mstats['memories']} memories, "
          f"death_actions={mstats['death_actions']}", flush=True)
        neural = neural_of(rk)
        retr = retrieval_policy(neural, mo, ma)
        arms = {"pure_neural": neural, "retrieval_augmented": retr,
                "rules": rules_policy}
        seed_res = {"memory": mstats, "regimes": {}}
        for rname, cfg in (("citizens", cit), ("tom", tom)):
            axes = draw_axes(3, 42 + seed)
            res = {}
            for tag, pol in arms.items():
                r = evaluate_policy(f"{tag}_{rname}_s{seed}", pol, axes,
                                    cfg, H, seed_base=9000 + seed * 100)
                res[tag] = {"survival": r.survival_rate,
                            "return": r.mean_return}
                print(f"  seed{seed} {rname} {tag}: "
                      f"{r.survival_rate:.2f}", flush=True)
            seed_res["regimes"][rname] = res
        seed_res["veto_stats"] = retr.state
        per_seed.append(seed_res)

    # preregistered analysis
    gains_cit = [s["regimes"]["citizens"]["retrieval_augmented"]["survival"]
                 - s["regimes"]["citizens"]["pure_neural"]["survival"]
                 for s in per_seed]
    gains_tom = [s["regimes"]["tom"]["retrieval_augmented"]["survival"]
                 - s["regimes"]["tom"]["pure_neural"]["survival"]
                 for s in per_seed]
    mean_tom_gain = sum(gains_tom) / len(gains_tom)
    retr_cit = sum(s["regimes"]["citizens"]["retrieval_augmented"]["survival"]
                   for s in per_seed) / len(per_seed)
    rules_cit = sum(s["regimes"]["citizens"]["rules"]["survival"]
                    for s in per_seed) / len(per_seed)
    verdict = {
        "citizens_gain_per_seed": gains_cit,
        "tom_gain_per_seed": gains_tom,
        "replication_positive": all(g > 0 for g in gains_cit),
        "transfer_harmful": mean_tom_gain < -0.1,
        "transfer_positive": mean_tom_gain > 0.1,
        "transfer_neutral": abs(mean_tom_gain) <= 0.1,
        "mean_tom_gain": mean_tom_gain,
        "retr_citizens_mean": retr_cit,
        "rules_citizens_mean": rules_cit,
        "beats_trivial": retr_cit >= rules_cit - 0.1,
        "power_note": "2 seeds x 3 episodes per arm-regime, horizon 18",
    }
    if verdict["transfer_neutral"] or verdict["transfer_harmful"]:
        verdict["architectural_implication"] = (
            "memory is regime-specific: retrieval must be regime-tagged "
            "or regime-conditioned before cross-regime deployment")
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "per_seed": per_seed, "verdict": verdict,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/retrieval_confirmation_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
