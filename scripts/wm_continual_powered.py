"""Powered replication of the wm_continual mechanism proof.

Doubles eval episodes (4), extends horizon to 20 (headroom below
ceiling), adds the unification question: does the SAME neuralT
provider preserve the ToM advantage - i.e. is regime routing still
needed at all?

preregistered:
  replication_positive = neuralT citizens survival > persist baseline
    across 4 episodes AND neuralT tom survival >= rules tom - 0.1
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, "scripts")
from neural_transition_probe import NeuralTransition, featurize_norm
from wm_continual_learning_eval import train_transition, eval_eps
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, puct_ranker, rules_policy
from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 20

def main():
    t0 = time.time()
    print("training base ranker ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    cit = EconomyConfig(citizen_population=64)
    tom = EconomyConfig(tom_competitors=True)

    ax_cit, ax_tom = draw_axes(4, 42), draw_axes(3, 42)

    print("baselines ...", flush=True)
    persist_pol = puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)
    e0 = eval_eps(persist_pol, cit, ax_cit, "persist_cit")
    r_cit = eval_eps(rules_policy, cit, ax_cit, "rules_cit")
    print(f"  persist {e0['survival']:.2f} | rules {r_cit['survival']:.2f}",
          flush=True)

    print("cycle 0 neuralT ...", flush=True)
    experience = collect_pairs(10, seed=11, horizon=H, cfg=cit,
                               explore_frac=0.8)
    nt = train_transition(experience)
    pol0 = puct_ranker(rk, nt, n_sims=8, depth=2)
    n0 = eval_eps(pol0, cit, ax_cit, "neuralT_c0")
    print(f"  citizens surv {n0['survival']:.2f}", flush=True)

    print("cycle 1 neuralT (accumulated experience) ...", flush=True)
    experience += collect_pairs(10, seed=111, horizon=H, cfg=cit,
                                explore_frac=0.8)
    nt2 = train_transition(experience, epochs=80)
    pol1 = puct_ranker(rk, nt2, n_sims=8, depth=2)
    n1 = eval_eps(pol1, cit, ax_cit, "neuralT_c1")
    print(f"  citizens surv {n1['survival']:.2f}", flush=True)

    print("unification test: neuralT in ToM ...", flush=True)
    n_tom = eval_eps(pol1, tom, ax_tom, "neuralT_tom")
    r_tom = eval_eps(rules_policy, tom, ax_tom, "rules_tom")
    print(f"  tom: neuralT {n_tom['survival']:.2f} vs rules "
          f"{r_tom['survival']:.2f}", flush=True)

    verdict = {
        "citizens": {"persist": e0["survival"], "rules": r_cit["survival"],
                     "neuralT_c0": n0["survival"], "neuralT_c1": n1["survival"]},
        "tom": {"neuralT": n_tom["survival"], "rules": r_tom["survival"]},
        "replication_positive": bool(
            min(n0["survival"], n1["survival"]) > e0["survival"]
            and n_tom["survival"] >= r_tom["survival"] - 0.1),
        "unification_positive": bool(n_tom["survival"] > r_tom["survival"]
                                     and n1["survival"] >= r_cit["survival"] - 0.1),
        "power_note": "4 eps citizens / 3 eps tom, horizon 20",
    }
    out = {"evidence_label": "[MEASURED synthetic-local]", "verdict": verdict,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/wm_continual_powered_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
