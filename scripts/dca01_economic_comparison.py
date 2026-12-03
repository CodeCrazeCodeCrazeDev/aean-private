"""DCA-01 decision-compute economic comparison (pilot scale).

Arms: A rules, B ridge-MPC, D one-step exhaustive neural, E historical
PUCT-8 (defect control), F corrected coverage-aware PUCT-8.
Paired seeds/axes, 2 regimes x 4 episodes, horizon 24. Latency measured.
The question: does corrected selection produce economic VALUE, and does
any neural arm justify itself against the statistical baselines?
"""
import sys, json, copy, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/dca01_economic.json"


def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes, rules_policy, run_episode
    from aean.planner import puct_plan, persist_step, with_action
    from env.trace import action_grid
    from functools import partial
    import numpy as np

    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    # ridge fit (same as phase7)
    X, Y = [], []
    for (o, a, p, r, d, nx) in list(core.buffer)[-4000:]:
        oh = (o.numpy() if hasattr(o, "numpy") else np.array(o)).flatten()
        nh = (nx.numpy() if hasattr(nx, "numpy") else np.array(nx)).flatten()
        act = np.zeros(11)
        act[int(a)] = 1.0
        pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
        X.append(np.concatenate([oh, act, pv]))
        Y.append(nh - oh)
    X = np.array(X)
    Y = np.array(Y)
    W = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ Y)

    def ridge_pol(env):
        best, bestv = (0, []), -1e18
        obs = env.obs_features()
        oh = (obs.numpy() if hasattr(obs, "numpy") else np.array(obs)).flatten()
        for (a, p) in action_grid(env):
            act = np.zeros(11)
            act[int(a)] = 1.0
            pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
            x = np.concatenate([oh, act, pv])
            v = float((x @ W)[0])
            if v > bestv:
                best, bestv = (int(a), list(p)), v
        return best

    def onestep_neural(env):
        """exhaustive one-step: ranker reward + gamma*value(neural next)."""
        best, bestv = (0, []), -1e18
        obs = env.obs_tokens()
        for (a, p) in action_grid(env):
            step = partial(persist_step, transition=core.transition)
            try:
                nxt, value, dead, r_pred = step(core.ranker, env.obs_features(), a, list(p))
                sc = float(r_pred) + (0.0 if dead else 0.95 * float(value))
            except Exception:
                continue
            if sc > bestv:
                best, bestv = (int(a), list(p)), sc
        return best

    def puct_policy(n_sims):
        def pol(env):
            step = partial(persist_step, transition=core.transition)
            pr = puct_plan(core.ranker, env.obs_tokens(), action_grid(env),
                           n_sims=n_sims, depth=2, step_fn=step, memo_edges=True)
            return pr.action_idx, list(pr.params)
        return pol

    arms = {
        "A_rules": rules_policy,
        "B_ridge": ridge_pol,
        "D_onestep": onestep_neural,
        "E_puct8_hist": puct_policy(8),
        "F_puct8_corr": puct_policy(8),
    }

    out = {"arms": {}, "config": {"episodes_per_cell": 4, "horizon": 24,
                                  "seeds": "paired 9500-9503"}}
    regimes = {"inD": EconomyConfig(), "sh": EconomyConfig(citizen_population=64)}

    for aname, pol in arms.items():
        if aname == "F_puct8_corr":
            puct_plan.coverage_aware = True
        else:
            puct_plan.coverage_aware = False
        res = {}
        for rname, rcfg in regimes.items():
            survs, rets, lat = [], [], []
            for ep in range(4):
                seed = 9500 + ep
                axes = draw_axes(1, 42 + seed)
                cfg = EconomyConfig(**{**vars(rcfg), "seed": seed})
                env = EconomyEnv(cfg)
                env.reset(axes=axes[0])
                tdec, ndec = 0.0, 0
                died = False
                total_r = 0.0
                for _ in range(24):
                    if env.state.cash <= 0:
                        died = True
                        break
                    t0 = time.time()
                    act = pol(env)
                    tdec += time.time() - t0
                    ndec += 1
                    a, p = act if isinstance(act, tuple) else (act, [])
                    _, r, done, info = env.step(a, list(p))
                    total_r += float(r)
                    if done or env.state.cash <= 0:
                        died = env.state.cash <= 0
                        break
                survs.append(not died)
                rets.append(total_r)
                lat.append(tdec / max(1, ndec))
            res[rname] = {"survival": sum(survs) / len(survs),
                          "mean_return": round(sum(rets) / len(rets), 3),
                          "mean_decision_latency_s": round(sum(lat) / len(lat), 3),
                          "outcomes": list(zip([int(s) for s in survs], [round(r, 2) for r in rets]))}
        out["arms"][aname] = res
        print(aname, json.dumps(res), flush=True)

    puct_plan.coverage_aware = False
    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("DONE economic", flush=True)


if __name__ == "__main__":
    main()
