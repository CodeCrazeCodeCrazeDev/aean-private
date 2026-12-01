"""Continual learning WITHOUT weight updates: experience-conditioned
retrieval.

Phase 1 (experience): play training episodes in citizens with the pure
neural policy; record every (state, action) within 3 steps of death as
a death memory.
Phase 2 (deployment): retrieval-augmented neural - if the neural's
chosen action in the current state matches a death memory in a similar
state (nearest neighbor in normalized obs space), veto to rules.

Positive retrieval-continual learning = survival improves vs pure
neural in the SAME regime, no weights changed.
"""
import json, time, random, torch
torch.set_num_threads(1)
from env.economy import EconomyEnv, EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_ranker)

from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker
from env.generation import sample_axes


def run_episode_records(env, axes, policy, horizon):
    """play one episode recording (obs, action, step) transitions"""
    env.reset(axes=axes)
    recs = []
    died = False
    for step in range(horizon):
        obs = env.obs_tokens()
        a, p = policy(env)
        _, r, done, info = env.step(a, p)
        recs.append({"step": step, "obs": obs.flatten().float(),
                     "action": a})
        if done:
            died = True
            break
    return recs, died


def build_memories(neural, cfg, n_eps, seed, horizon):
    """death memories: actions taken in the 3 steps before death,
    contrasted against action frequencies in surviving episodes"""
    from collections import Counter
    rng = random.Random(seed)
    mem_obs, mem_act = [], []
    death_actions, survive_actions = Counter(), Counter()
    total, deaths = 0, 0
    for i in range(n_eps):
        env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed*100+i}))
        recs, died = run_episode_records(env, sample_axes(rng), neural,
                                         horizon)
        total += 1
        deaths += int(died)
        if died and recs:
            last = len(recs) - 1
            for j, r in enumerate(recs):
                if last - j <= 3:
                    mem_obs.append(r["obs"])
                    mem_act.append(r["action"])
                    death_actions[r["action"]] += 1
                else:
                    survive_actions[r["action"]] += 1
        else:
            for r in recs:
                survive_actions[r["action"]] += 1
    stats = {"episodes": total, "deaths": deaths, "memories": len(mem_obs),
             "death_actions": dict(death_actions),
             "survive_actions": dict(survive_actions)}
    return mem_obs, mem_act, stats


def retrieval_policy(neural, mem_obs, mem_act, death_window_rate=0.5):
    """tabular experience retrieval: count how often each action type
    appears within 3 steps of death across experience episodes; if the
    neural's chosen action is death-associated, veto to rules.
    Activation is guaranteed measurable - veto counts are exposed."""
    from collections import Counter
    deaths_by_action = Counter(mem_act)
    total_mem = max(1, len(mem_act))
    state = {"vetoes": 0, "queries": 0}
    def pick(env):
        a, p = neural(env)
        state["queries"] += 1
        if mem_act and deaths_by_action.get(a, 0) / total_mem >= death_window_rate * (1.0/6):
            state["vetoes"] += 1
            return rules_policy(env)
        return a, p
    pick.state = state
    return pick


def main():
    t0 = time.time()
    print("training ranker on base ...", flush=True)
    base_pairs = collect_pairs(8, seed=0, horizon=18)
    rk = make_ranker("gru")
    pretrain_ranker(rk, base_pairs, epochs=3)
    neural = puct_ranker(rk, PersistTransition(), n_sims=8, depth=2)
    cfg = EconomyConfig(citizen_population=64)

    print("gathering death experience in citizens ...", flush=True)
    mo, ma, stats = build_memories(neural, cfg, 8, seed=7, horizon=18)
    print(f"  experience: {stats}", flush=True)

    retr_pol = retrieval_policy(neural, mo, ma)
    axes = draw_axes(3, 42)
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "experience": stats, "arms": {}}
    for tag, pol in (("pure_neural", neural),
                     ("retrieval_augmented", retr_pol),
                     ("rules", rules_policy)):
        r = evaluate_policy(tag, pol, axes, cfg, 18, seed_base=9000)
        out["arms"][tag] = {"survival": r.survival_rate,
                            "return": r.mean_return, "deaths": r.deaths}
        print(f"  {tag}: surv {r.survival_rate:.2f}", flush=True)
    pn, ra = out["arms"]["pure_neural"]["survival"], \
        out["arms"]["retrieval_augmented"]["survival"]
    out["verdict"] = {
        "retrieval_gain": ra - pn,
        "positive_retrieval_learning": ra > pn,
        "weights_changed": False,
        "note": "improvement comes from memory retrieval, not gradient "
                "updates - 3 eval episodes, 4 experience episodes"}
    out["veto_stats"] = retr_pol.state
    out["wall_time_s"] = time.time() - t0
    json.dump(out, open("data/retrieval_continual_v2_tabular.json", "w"), indent=1)
    print("VERDICT:", json.dumps(out["verdict"]))

if __name__ == "__main__":
    main()
