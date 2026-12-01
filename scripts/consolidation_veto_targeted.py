"""Veto-targeted consolidation: v1 failed because BC averaged over
ALL corrective-episode transitions, ~100:1 dominated by steps where
neural and memory AGREE - the gradient mostly reinforced existing
behavior. Structural note: puct_ranker plans over persist_step
(action-independent), so the search cannot discover demand generation;
the corrective prior is the only channel. This version concentrates
the gradient on the exact disagreement points:

  training set = corrective-episode transitions (once)
               + veto transitions REPLICATED x9 (the states where
                 memory overruled neural - the entire corrective signal)
               + base-regime replay (retention anchor)

Preregistered: positive_consolidation = pure-neural citizens survival
post > pre, with in-dist retention within 1-episode granularity.
Single consolidation round (iteration speed); multi-cycle continual
version runs only if this transfers.
"""
import json, time, sys, random, torch
torch.set_num_threads(1)
sys.path.insert(0, "scripts")
from retrieval_continual_eval import retrieval_policy, build_memories
from env.economy import EconomyEnv, EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, puct_ranker
from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker
from env.generation import sample_axes

H = 18

def neural_of(rk):
    return puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)

def eval_eps(rk, cfg, axes, tag):
    r = evaluate_policy(tag, neural_of(rk), axes, cfg, H, seed_base=7000)
    return {"survival": r.survival_rate, "return": r.mean_return}

def collect_tagged(retr, cfg, n_eps, seed, horizon):
    """corrective rollouts; each transition tagged veto=True when the
    memory overruled the neural choice this step"""
    rng = random.Random(seed)
    pairs, veto_pairs, vetoes, queries = [], [], 0, 0
    for i in range(n_eps):
        env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed*100+i}))
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs_t = env.obs_tokens()
            v0 = retr.state["vetoes"]
            a, p = retr(env)
            is_veto = retr.state["vetoes"] > v0
            vetoes += int(is_veto); queries += 1
            _, r, done, _ = env.step(a, p)
            pair = (obs_t, a, p, r, done, env.obs_tokens())
            pairs.append(pair)
            if is_veto:
                veto_pairs.append(pair)
            if done:
                break
    return pairs, veto_pairs, {"vetoes": vetoes, "queries": queries}

def main():
    t0 = time.time()
    print("training base ranker ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    cit = EconomyConfig(citizen_population=64)
    base = EconomyConfig()
    ax_cit, ax_base = draw_axes(2, 42), draw_axes(2, 42)

    print("pre-consolidation baseline ...", flush=True)
    pre = {"citizens": eval_eps(rk, cit, ax_cit, "pre_cit"),
           "in_dist": eval_eps(rk, base, ax_base, "pre_base")}
    print(f"  pre: {pre}", flush=True)

    print("gathering death memory (6 episodes) ...", flush=True)
    mo, ma, mstats = build_memories(neural_of(rk), cit, 6, seed=7, horizon=H)
    print(f"  memory: {mstats['memories']} memories", flush=True)

    print("collecting veto-tagged corrective rollouts ...", flush=True)
    retr = retrieval_policy(neural_of(rk), mo, ma)
    corrective, veto_pairs, vstats = collect_tagged(retr, cit, 5,
                                                    seed=31, horizon=H)
    print(f"  corrective: {len(corrective)} transitions, "
          f"{len(veto_pairs)} veto transitions ({vstats})", flush=True)

    if len(veto_pairs) < 3:
        out = {"evidence_label": "[MEASURED synthetic-local]",
               "verdict": {"inconclusive": True,
                           "reason": "too few veto transitions fired",
                           "veto_stats": vstats, "memory": mstats}}
        json.dump(out, open("data/consolidation_veto_v1.json", "w"), indent=1)
        print("INCONCLUSIVE: insufficient veto signal")
        return

    replay = collect_pairs(3, seed=200, horizon=H)
    trainset = corrective + veto_pairs * 9 + replay
    random.Random(0).shuffle(trainset)
    print(f"consolidating on {len(trainset)} weighted transitions "
          f"(veto share {len(veto_pairs)*10/len(trainset):.1%}) ...",
          flush=True)
    losses = pretrain_ranker(rk, trainset, epochs=3, lr=3e-4)

    post = {"citizens": eval_eps(rk, cit, ax_cit, "post_cit"),
            "in_dist": eval_eps(rk, base, ax_base, "post_base")}
    print(f"  post: {post}", flush=True)

    verdict = {
        "citizens_pre": pre["citizens"]["survival"],
        "citizens_post": post["citizens"]["survival"],
        "retention_in_dist": {"pre": pre["in_dist"]["survival"],
                              "post": post["in_dist"]["survival"]},
        "positive_consolidation":
            post["citizens"]["survival"] > pre["citizens"]["survival"]
            and post["in_dist"]["survival"] >= pre["in_dist"]["survival"] - 0.34,
        "veto_transitions": len(veto_pairs),
        "veto_share_of_training": len(veto_pairs) * 10 / len(trainset),
        "final_policy_loss": losses["policy_loss_history"][-1],
        "mechanism": "memory-disagreement-concentrated BC+TD into weights",
        "structural_note": "planner transitions are action-independent "
                           "persistence; corrective prior is the only "
                           "channel through which demand generation can "
                           "enter action selection",
    }
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "memory_stats": mstats, "veto_stats": vstats,
           "pre": pre, "post": post, "verdict": verdict,
           "power_note": "1 round, 2-episode evals - mechanism probe",
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/consolidation_veto_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
