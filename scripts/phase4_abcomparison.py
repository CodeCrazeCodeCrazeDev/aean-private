"""Phase 4 matched A-H comparison [AEAN-ARQ-001 frozen contract]. Fresh
held-out seeds 20-29, seed_base 8000+seed*100, n=30/regime/arm, 4 regimes.
Usage: armgroup arg. Parallel workers share cores."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")


def load_core(seed):
    core = torch.load(f"data/ens_core_{seed}.pt", weights_only=False)
    return core


def eval_arm(label, pol_fn, regimes, seeds=(20, 21, 22, 23, 24, 25, 26, 27, 28, 29)):
    """Per-episode capture: survival, return, regret-relevant detail."""
    from eval.baselines import draw_axes, run_episode
    from env.economy import EconomyEnv, EconomyConfig
    out = {}
    for rname, rcfg in regimes.items():
        per_seed = {}
        ep_rets = []
        for es in seeds:
            axes = draw_axes(3, 42 + es)
            survs, rets, dms = [], [], []
            for i, ax in enumerate(axes):
                ep_cfg = EconomyConfig(**{**vars(rcfg), "seed": 8000 + es * 100 + i})
                env = EconomyEnv(ep_cfg)
                o = run_episode(env, ax, pol_fn, 24)
                survs.append(not o.died)
                rets.append(o.total_reward)
                dms.append(o.decision_seconds)
            per_seed[es] = {"survival": sum(survs) / 3, "return": sum(rets) / 3,
                            "decision_ms": sum(dms) / 3 * 1000}
            ep_rets += rets
        n = len(ep_rets)
        surv_all = [per_seed[s]["survival"] for s in per_seed]
        mean_sv = sum(surv_all) / len(surv_all)
        out[rname] = {
            "survival": mean_sv,
            "return": sum(per_seed[s]["return"] for s in per_seed) / len(per_seed),
            "downside": sum(1 for r in ep_rets if r < -0.5) / n,
            "between_seed_var": sum((v - mean_sv) ** 2 for v in surv_all) / len(surv_all),
            "decision_ms": sum(per_seed[s]["decision_ms"] for s in per_seed) / len(per_seed),
            "per_seed": {str(s): {"survival": per_seed[s]["survival"],
                                  "return": per_seed[s]["return"]} for s in per_seed},
            "ep_rets": ep_rets}
    return out


def make_regimes():
    from env.economy import EconomyConfig
    return {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }



def pred_var(core3, env, act):
    """aggregate predicted variance for the chosen action at current obs."""
    import torch as _t
    obs = env.obs_features()
    aidx, ap = act if isinstance(act, tuple) else (act, [])
    with _t.no_grad():
        x = core3.transition._input(obs, aidx, list(ap) if ap else []).unsqueeze(0)
        mean, logvar = core3.transition._mean_var(x)
    return float(logvar.exp().mean())

def main():
    group = sys.argv[1]
    from eval.baselines import rules_policy
    regimes = make_regimes()
    t0 = time.time()
    rows = {}
    if group == "cheap":
        rows["A_rules"] = eval_arm("A", rules_policy, regimes)
        import numpy as np
        core = load_core(6001)
        buf = list(core.buffer)
        X, Y = [], []
        for (o, a, p, r, d, nx) in buf[-4000:]:
            try:
                oh = (o.numpy() if hasattr(o, "numpy") else np.array(o)).flatten()
                nh = (nx.numpy() if hasattr(nx, "numpy") else np.array(nx)).flatten()
                act = np.zeros(11)
                act[int(a)] = 1.0
                pv = np.array(list(p) + [0.0] * 4)[:4] if p else np.zeros(4)
                X.append(np.concatenate([oh, act, pv]))
                Y.append(nh - oh)
            except Exception:
                pass
        X = np.array(X)
        Y = np.array(Y)
        lam = 1e-3
        W = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ Y)

        def ridge_pol(env):
            from env.trace import action_grid
            best, bestv = (0, []), -1e18
            obs = env.obs_features()
            oh = (obs.numpy() if hasattr(obs, "numpy") else np.array(obs)).flatten()
            cash_idx = 0
            for (a, p) in action_grid(env):
                act = np.zeros(11)
                act[int(a)] = 1.0
                pv = np.array(list(p) + [0.0] * 4)[:4] if p else np.zeros(4)
                x = np.concatenate([oh, act, pv])
                delta = x @ W
                v = float(delta[cash_idx])
                if v > bestv:
                    best, bestv = (int(a), list(p)), v
            return best
        rows["B_ridge_mpc"] = eval_arm("B", ridge_pol, regimes)
    elif group == "neural1":
        core = load_core(6001)
        core.distributional_imagination = False
        rows["C_ranker_d1"] = eval_arm("C", lambda env: core.decide(env, n_sims=8, depth=1), regimes)
        rows["D_mean_rollout"] = eval_arm("D", lambda env: core.decide(env, n_sims=8, depth=2), regimes)
    elif group == "neural2":
        core = load_core(6001)
        core.distributional_imagination = True
        rows["E_distributional_6001"] = eval_arm("E", lambda env: core.decide(env, n_sims=8, depth=2), regimes)
        core3 = load_core(6003)
        core3.distributional_imagination = True
        rows["F_selected_6003"] = eval_arm("F", lambda env: core3.decide(env, n_sims=8, depth=2), regimes)
    elif group == "neural3":
        cores = []
        for s in (6001, 6002, 6003):
            c = load_core(s)
            c.distributional_imagination = True
            cores.append(c)

        def ens_pol(env):
            votes = [c.decide(env, n_sims=8, depth=2) for c in cores]
            idxs = [v[0] for v in votes]
            best, bestc = idxs[0], 0
            for a in sorted(set(idxs)):
                if idxs.count(a) > bestc:
                    best, bestc = a, idxs.count(a)
            ps = [v[1] for v in votes if v[0] == best]
            params = [sum(p[i] for p in ps) / len(ps) for i in range(len(ps[0]))] if ps and ps[0] else []
            return best, list(params)
        rows["G_ensemble3"] = eval_arm("G", ens_pol, regimes)
        core3 = load_core(6003)
        core3.distributional_imagination = True
        variances = []
        from eval.baselines import draw_axes
        from env.economy import EconomyEnv, EconomyConfig
        for es in (1, 2):
            axes = draw_axes(1, 42 + es)
            env = EconomyEnv(EconomyConfig(seed=9500 + es))
            env.reset(axes=axes[0])
            for st in range(12):
                try:
                    act = core3.decide(env, n_sims=8, depth=2)
                    variances.append(pred_var(core3, env, act))
                    aidx, ap = act if isinstance(act, tuple) else (act, [])
                    env.step(aidx, list(ap) if ap else [])
                except Exception:
                    break
        thr = sorted(variances)[len(variances) // 2] if variances else float("inf")
        rows["_H_calibration"] = {"threshold": thr, "n": len(variances)}

        def h_pol(env):
            act = core3.decide(env, n_sims=8, depth=2)
            if pred_var(core3, env, act) > thr:
                return rules_policy(env)
            return act
        rows["H_abstain"] = eval_arm("H", h_pol, regimes)
    json.dump({"group": group, "rows": rows, "wall_time_s": time.time() - t0},
              open(f"data/phase4_{group}.json", "w"), indent=1)
    print(f"DONE {group}", flush=True)
    for k, v in rows.items():
        if isinstance(v, dict) and "in_distribution" in v:
            parts = []
            for r in v:
                if r.startswith("in_") or r.startswith("shifted"):
                    parts.append(f"{r}:{v[r]['survival']:.2f}")
            print(k + ": " + " ".join(parts), flush=True)


if __name__ == "__main__":
    main()
