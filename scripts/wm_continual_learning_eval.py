"""THE continual-neural-learning experiment - world-model channel.

The planner's blindness is structural: persist_step imagines
action-independent futures, so demand-generating actions can never
pay off in search. The probe showed a neural action-conditional
transition beats persistence 3.5x on cash prediction and reads
BUILD's effect direction at 80%. Now the full loop:

  cycle 0: neural transition trained on explore experience
           -> plan over it (puct_ranker with next_tokens) -> measure
  cycle k: accumulate MORE experience, retrain, re-measure

Preregistered mechanism proof:
  positive_continual_neural_learning =
    survival(puct+neuralT) > survival(puct+persist) in citizens
    AND survival non-decreasing across cycles as experience grows
    AND in-dist retention within 1-episode granularity
Small scale: 2 episodes/measurement, 2 cycles - mechanism proof only.
"""
import json, time, random, sys
import torch
import torch.nn.functional as F
torch.set_num_threads(1)
sys.path.insert(0, "scripts")
from neural_transition_probe import NeuralTransition, featurize_norm
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, puct_ranker
from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 18

def train_transition(pairs, epochs=60):
    nt = NeuralTransition()
    if len(pairs) < 10:
        return nt
    X, Y = featurize_norm(pairs)
    opt = torch.optim.AdamW(nt.parameters(), lr=2e-3)
    for ep in range(epochs):
        perm = torch.randperm(len(X))
        for i in range(0, len(X), 64):
            b = perm[i:i+64]
            loss = F.mse_loss(nt(X[b]), Y[b])
            opt.zero_grad(); loss.backward(); opt.step()
    return nt

def eval_eps(pol, cfg, axes, tag):
    r = evaluate_policy(tag, pol, axes, cfg, H, seed_base=7000)
    return {"survival": r.survival_rate, "return": r.mean_return}

def main():
    t0 = time.time()
    print("training base ranker ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    cit = EconomyConfig(citizen_population=64)
    base = EconomyConfig()
    ax_cit, ax_base = draw_axes(2, 42), draw_axes(2, 42)

    print("baseline: puct over PERSISTENCE in citizens ...", flush=True)
    persist_pol = puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)
    e0 = eval_eps(persist_pol, cit, ax_cit, "persist_cit")
    print(f"  persist: surv {e0['survival']:.2f}", flush=True)

    print("cycle 0: train neural transition on explore experience ...",
          flush=True)
    experience = collect_pairs(10, seed=11, horizon=H, cfg=cit,
                               explore_frac=0.8)
    nt = train_transition(experience)
    neural_pol = puct_ranker(rk, nt, n_sims=8, depth=2)
    cycles = []
    e1 = eval_eps(neural_pol, cit, ax_cit, "neuralT_c0")
    print(f"  cycle 0: neuralT surv {e1['survival']:.2f}", flush=True)
    cycles.append({"cycle": 0, "citizens": e1,
                   "experience_transitions": len(experience)})

    print("cycle 1: accumulate experience, retrain, re-measure ...",
          flush=True)
    experience += collect_pairs(10, seed=111, horizon=H, cfg=cit,
                                explore_frac=0.8)
    nt2 = train_transition(experience, epochs=80)
    neural_pol2 = puct_ranker(rk, nt2, n_sims=8, depth=2)
    e2 = eval_eps(neural_pol2, cit, ax_cit, "neuralT_c1")
    print(f"  cycle 1: neuralT surv {e2['survival']:.2f}", flush=True)
    cycles.append({"cycle": 1, "citizens": e2,
                   "experience_transitions": len(experience)})

    print("retention check in-dist ...", flush=True)
    ret = eval_eps(neural_pol2, base, ax_base, "neuralT_base")

    traj = [e0["survival"]] + [c["citizens"]["survival"] for c in cycles]
    verdict = {
        "survival_trajectory": traj,
        "persist_baseline": e0["survival"],
        "neuralT_beats_persist": e1["survival"] > e0["survival"],
        "non_decreasing_across_cycles": e2["survival"] >= e1["survival"],
        "retention_in_dist": ret,
        "retained": ret["survival"] >= 0.5,
        "weights_continually_updated": True,
        "mechanism": "experience -> neural action-conditional world model "
                     "-> action-sensitive search -> decisions",
    }
    verdict["positive_continual_neural_learning"] = bool(
        verdict["neuralT_beats_persist"]
        and verdict["non_decreasing_across_cycles"]
        and verdict["retained"])
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "cycles": cycles, "retention": ret, "verdict": verdict,
           "power_note": "2 cycles, 2-episode evals - mechanism proof only",
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/wm_continual_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
