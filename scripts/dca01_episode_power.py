"""DCA-01 Task 2: paired episode-level power measurement.
Best-effort neural32 vs rules vs ridge on identical fresh worlds.
Measures episode-return paired differences, survival discordance, cost.
Diagnostic only - best-effort ignores deferral BY DESIGN to measure the
upper bound of neural contribution; it is not a contract-compliant policy.
"""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
import numpy as np

def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes, rules_policy
    from aean.planner import puct_plan, persist_step
    from env.trace import action_grid
    from functools import partial

    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    X, Y = [], []
    for (o, a, p, r, d, nx) in list(core.buffer)[-4000:]:
        oh = (o.numpy() if hasattr(o, "numpy") else np.array(o)).flatten()
        nh = (nx.numpy() if hasattr(nx, "numpy") else np.array(nx)).flatten()
        act = np.zeros(11); act[int(a)] = 1.0
        pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
        X.append(np.concatenate([oh, act, pv])); Y.append(nh - oh)
    X = np.array(X); Y = np.array(Y)
    W = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ Y)

    def ridge_action(env):
        best, bestv = (0, []), -1e18
        obs = env.obs_features()
        oh = (obs.numpy() if hasattr(obs, "numpy") else np.array(obs)).flatten()
        for (a, p) in action_grid(env):
            act = np.zeros(11); act[int(a)] = 1.0
            pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
            v = float((np.concatenate([oh, act, pv]) @ W)[0])
            if v > bestv: best, bestv = (int(a), list(p)), v
        return best

    step_fn = partial(persist_step, transition=core.transition)
    def neural_best_effort(env, stats):
        pr = puct_plan(core.ranker, env.obs_tokens(), action_grid(env),
                       n_sims=32, depth=2, step_fn=step_fn, memo_edges=True,
                       selection="eligibility_v1")
        stats["fwds"] += 1
        stats["lat"] += 0  # latency measured outside
        stats["margins"].append(round(float(pr.scores[pr.action_idx]), 4))
        stats["statuses"].append(pr.status)
        return (int(pr.action_idx), list(pr.params))

    def run_episode(env, pol, horizon=24):
        total_r, died, ndec, tdec = 0.0, False, 0, 0.0
        for _ in range(horizon):
            if env.state.cash <= 0:
                died = True; break
            t0 = time.time()
            act = pol(env)
            tdec += time.time() - t0; ndec += 1
            a, p = act if isinstance(act, tuple) else (act, [])
            _, r, done, info = env.step(int(a), list(p))
            total_r += float(r)
            if done or env.state.cash <= 0:
                died = env.state.cash <= 0; break
        return {"survived": not died, "return": round(total_r, 4),
                "mean_lat": round(tdec / max(1, ndec), 4), "decisions": ndec}

    out = {"config": {"episodes": 12, "regimes": 2, "horizon": 24,
                      "seeds": "fresh 40000+", "edge_semantics": "deterministic"}}
    rows = []
    for rname, rcfg in (("inD", EconomyConfig()), ("shifted", EconomyConfig(citizen_population=64))):
        for ep in range(12):
            seed = 40000 + ep + (100 if rname == "shifted" else 0)
            res = {"regime": rname, "seed": seed}
            axes = draw_axes(1, 42 + seed)
            for arm in ("rules", "ridge", "neural"):
                env = EconomyEnv(EconomyConfig(**{**vars(rcfg), "seed": seed}))
                env.reset(axes=axes[0])
                torch.manual_seed(9000 + ep)  # identical planner stream per arm pairing
                st = {"fwds": 0, "lat": 0, "margins": [], "statuses": []}
                if arm == "rules":
                    pol = rules_policy
                elif arm == "ridge":
                    pol = ridge_action
                else:
                    pol = lambda e: neural_best_effort(e, st)
                res[arm] = run_episode(env, pol)
                res[arm]["fwds"] = st["fwds"]
                if arm == "neural":
                    from collections import Counter
                    res[arm]["status_dist"] = dict(Counter(st["statuses"]))
            rows.append(res)
            print(f"{rname} ep{ep} rules_ret {res['rules']['return']} neural_ret {res['neural']['return']} ridge_ret {res['ridge']['return']}", flush=True)
    out["episodes"] = rows
    json.dump(out, open("data/dca01_episode_power.json", "w"), indent=1)
    print("DONE episodes", flush=True)

if __name__ == "__main__":
    main()
