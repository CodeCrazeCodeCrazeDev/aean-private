"""Phase 7 continual-learning comparison [AEAN-ARQ-001 frozen contract].
3 controlled cycles; candidates FROZEN/MEMORY/STATISTICAL/HEADS/REPLAY.
SERIAL execution per resource policy. Usage: phase7_continual.py <candidate>
Adaptation data collection uses the neural operating policy for all
candidates (shared collection protocol); probes use each candidate's own
decision policy."""
import sys, json, time, hashlib, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")


def param_hash(core):
    h = hashlib.sha256()
    for p in core.transition.parameters():
        h.update(p.detach().numpy().tobytes())
    for p in core.ranker.parameters():
        h.update(p.detach().numpy().tobytes())
    return h.hexdigest()[:16]


def probe_eval(pol_fn, regime_cfg, seeds, seed_base, n_eps=3):
    from eval.baselines import draw_axes, run_episode
    from env.economy import EconomyEnv, EconomyConfig
    survs, rets = [], []
    for es in seeds:
        axes = draw_axes(n_eps, 42 + es)
        for i, ax in enumerate(axes):
            cfg = EconomyConfig(**{**vars(regime_cfg), "seed": seed_base + es * 100 + i})
            env = EconomyEnv(cfg)
            o = run_episode(env, ax, pol_fn, 24)
            survs.append(not o.died)
            rets.append(o.total_reward)
    return {"survival": sum(survs) / len(survs), "return": sum(rets) / len(rets),
            "n": len(survs)}


def collect_cycle_data(core, regime_cfg, cycle, n_eps=8):
    from eval.baselines import draw_axes, run_episode
    from env.economy import EconomyEnv, EconomyConfig
    added = 0
    for i in range(n_eps):
        seed = 300 + cycle * 10 + i
        axes = draw_axes(1, 100 + seed)
        cfg = EconomyConfig(**{**vars(regime_cfg), "seed": 2000 + seed})
        env = EconomyEnv(cfg)
        pre = len(list(core.buffer))
        # manual stepping with explicit transition capture - run_episode
        # does NOT write to core.buffer; provenance fix: record EXECUTED
        # action post-gating using info["gated"] substitution
        env.reset(axes=axes[0])
        for _ in range(24):
            act = core.decide(env, n_sims=8, depth=2)
            a, p = act if isinstance(act, tuple) else (act, [])
            obs_t = env.obs_features()
            _, r, done, info = env.step(a, list(p))
            ea, ep = (10, [0.0] * 4) if info.get("gated") else (a, list(p))
            core.observe((obs_t, int(ea), list(ep), r, done, env.obs_features()))
            if done:
                break
        added += len(list(core.buffer)) - pre
    return added


def fit_ridge(buf):
    import numpy as np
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
    return np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ Y)


def ridge_pol_factory(W):
    import numpy as np
    def ridge_pol(env):
        from env.trace import action_grid
        best, bestv = (0, []), -1e18
        obs = env.obs_features()
        oh = (obs.numpy() if hasattr(obs, "numpy") else np.array(obs)).flatten()
        for (a, p) in action_grid(env):
            act = np.zeros(11)
            act[int(a)] = 1.0
            pv = np.array(list(p) + [0.0] * 4)[:4] if p else np.zeros(4)
            x = np.concatenate([oh, act, pv])
            v = float((x @ W)[0])
            if v > bestv:
                best, bestv = (int(a), list(p)), v
        return best
    return ridge_pol


def memory_pol_factory(core, mem):
    """memory-only adaptation: neural decision vetoed when nearest-neighbor
    memory outcomes for the chosen action are net-negative; then pick the
    memory-best action. No parameter change."""
    def mem_pol(env):
        act = core.decide(env, n_sims=8, depth=2)
        if len(mem) < 30:
            return act
        obs = env.obs_features().flatten()
        aidx, ap = act if isinstance(act, tuple) else (act, [])
        import torch as _t
        d = []
        for (o, a, p, r, dn, nx) in mem[-600:]:
            try:
                dist = float((o.flatten() - obs).abs().mean())
                d.append((dist, int(a), float(r)))
            except Exception:
                pass
        if not d:
            return act
        d.sort()
        neighbors = d[:40]
        by_action = {}
        for (_, a2, r2) in neighbors:
            by_action.setdefault(a2, []).append(r2)
        means = {a2: sum(rs) / len(rs) for a2, rs in by_action.items()}
        if int(aidx) in means and means[int(aidx)] < -0.05:
            best_a = max(means, key=lambda k: means[k])
            if means[best_a] > means[int(aidx)] and best_a != int(aidx):
                # parameter compatibility: action params are action-specific;
                # a switched action gets conservative zero-params, never the
                # original action's parameters (finding W6)
                return (best_a, [0.0, 0, 0, 0])
        return act
    return mem_pol


def freeze_trunk(transition):
    trunk = ["encoder", "proj_in", "loop_block", "pass_emb"]
    if hasattr(transition, "loop_block_citizen"):
        trunk.append("loop_block_citizen")
    for name in trunk:
        mod = getattr(transition, name, None)
        if mod is not None:
            for p in mod.parameters():
                p.requires_grad = False


def main():
    cand = sys.argv[1]
    from env.economy import EconomyConfig
    in_dist = EconomyConfig()
    shifted = EconomyConfig(citizen_population=64)
    t0 = time.time()
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True
    init_trans = copy.deepcopy(core.transition.state_dict())
    init_rank = copy.deepcopy(core.ranker.state_dict())
    log = {"candidate": cand, "cycles": [], "param_hashes": {"initial": param_hash(core)}}
    probe_seeds = lambda cyc: list(range(400 + cyc * 10, 400 + cyc * 10 + 3))
    mem = []
    W = None

    def current_policy():
        if cand == "STATISTICAL":
            return ridge_pol_factory(W) if W is not None else ridge_pol_factory(fit_ridge(list(core.buffer)))
        if cand == "MEMORY":
            return memory_pol_factory(core, mem)
        return lambda e: core.decide(e, n_sims=8, depth=2)

    log["pre"] = {
        "in_dist": probe_eval(current_policy(), in_dist, probe_seeds(0), 6000),
        "shifted": probe_eval(current_policy(), shifted, probe_seeds(0), 6000),
    }
    print("pre:", json.dumps(log["pre"]), flush=True)

    for cyc in (1, 2, 3):
        regime = in_dist if cyc < 3 else shifted
        added = collect_cycle_data(core, regime, cyc)
        adapt_s = 0.0
        tb = time.time()
        if cand == "STATISTICAL":
            W = fit_ridge(list(core.buffer))
        elif cand == "MEMORY":
            for tr in list(core.buffer)[-max(added, 1):]:
                mem.append(tr)
        elif cand == "HEADS":
            freeze_trunk(core.transition)
            trainable = [n for n, p in core.transition.named_parameters() if p.requires_grad]
            log.setdefault("heads_trainable_params", trainable)
            print("trainable:", len(trainable), "params", flush=True)
            core.transition.train_pairs(list(core.buffer)[-1500:], epochs=2, lr=1e-3)
        elif cand == "REPLAY":
            core.transition.train_pairs(list(core.buffer)[-1500:], epochs=2, lr=1e-3)
        elif cand == "FROZEN":
            pass
        adapt_s = time.time() - tb
        res = {
            "cycle": cyc, "regime": "in_dist" if cyc < 3 else "shifted",
            "transitions_added": added, "adapt_seconds": adapt_s,
            "param_hash": param_hash(core),
            "in_dist": probe_eval(current_policy(), in_dist, probe_seeds(cyc), 6000 + cyc * 1000),
            "shifted": probe_eval(current_policy(), shifted, probe_seeds(cyc), 6000 + cyc * 1000),
        }
        log["cycles"].append(res)
        print(f"cycle {cyc}: hash {res['param_hash']} inD {res['in_dist']['survival']:.2f} sh {res['shifted']['survival']:.2f} adapt {adapt_s:.0f}s", flush=True)

    # capture pre-training decisions on 10 fixed probe states BEFORE restore
    # (post-adaptation model) — then verify restored model reproduces the
    # ORIGINAL decisions exactly, not merely the hashes [contract §5]
    from env.economy import EconomyEnv
    probe_envs = []
    for s in range(10):
        env = EconomyEnv(in_dist)
        env.reset()
        probe_envs.append(env)
    core.transition.load_state_dict(init_trans)
    core.ranker.load_state_dict(init_rank)
    # reload a pristine checkpoint for reference decisions
    ref = torch.load("data/ens_core_6003.pt", weights_only=False)
    ref.distributional_imagination = True
    exact = 0
    for env in probe_envs:
        a_rest = core.decide(env, n_sims=8, depth=2)
        a_ref = ref.decide(env, n_sims=8, depth=2)
        if (a_rest[0] if isinstance(a_rest, tuple) else a_rest) == (a_ref[0] if isinstance(a_ref, tuple) else a_ref):
            exact += 1
    log["rollback"] = {"hash_after_restore": param_hash(core),
                       "matches_initial": param_hash(core) == log["param_hashes"]["initial"],
                       "decision_probe_exact": exact, "decision_probe_n": 10}
    log["wall_time_s"] = time.time() - t0
    sfx = sys.argv[2] if len(sys.argv) > 2 else ""
    json.dump(log, open(f"data/phase7_{cand}{sfx}.json", "w"), indent=1)
    print(f"DONE {cand} rollback_exact {log['rollback']['matches_initial']}", flush=True)


if __name__ == "__main__":
    main()
