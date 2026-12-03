"""CEA-01 decisive replication: exact harness REPLAY cycle-1, then
paired evaluation original-vs-adapted under the harness eval protocol,
plus decision-divergence probing on eval trajectory states.

Resolves the central contradiction: diag_adapted_core (compressed repro)
shows ZERO behavioral divergence, yet harness REPLAY cycle-1 scored
shifted survival 0.22 vs FROZEN's paired 1.0. Either the exact-replica
model reproduces behavioral destruction (and divergence becomes
measurable) or the collapse measurement is noise/artifact.
"""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/cea01_replica_test.json"


def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes, run_episode

    out = {}
    print("loading fresh core...", flush=True)
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    # ---- exact harness cycle-1 collection: 8 in-dist episodes ----
    print("collecting 8 episodes (harness replica)...", flush=True)
    regime = EconomyConfig()
    added = 0
    for i in range(8):
        seed = 300 + 1 * 10 + i
        axes = draw_axes(1, 100 + seed)
        cfg = EconomyConfig(**{**vars(regime), "seed": 2000 + seed})
        env = EconomyEnv(cfg)
        env.reset(axes=axes[0])
        for _ in range(24):
            act = core.decide(env, n_sims=8, depth=2)
            a, p = act if isinstance(act, tuple) else (act, [])
            obs_t = env.obs_features()
            _, r, done, info = env.step(a, list(p))
            ea, ep = (10, [0.0] * 4) if info.get("gated") else (a, list(p))
            core.observe((obs_t, int(ea), list(ep), r, done, env.obs_features()))
            added += 1
            if done:
                break
    out["transitions_added"] = added
    print("added", added, flush=True)

    # ---- exact harness training ----
    loss = core.transition.train_pairs(list(core.buffer)[-1500:], epochs=2, lr=1e-3)
    out["train_loss"] = float(loss) if loss is not None else None
    torch.save(core, "data/replay_c1_core.pt")
    print("trained + saved replay_c1_core.pt", flush=True)

    # ---- paired eval, harness protocol: seeds 410-412, base 7000 ----
    def probe_eval(pol_fn, regime_cfg, seeds, seed_base, n_eps=3):
        survs, rets = [], []
        for es in seeds:
            axes = draw_axes(n_eps, 42 + es)
            for i, ax in enumerate(axes):
                cfg = EconomyConfig(**{**vars(regime_cfg), "seed": seed_base + es * 100 + i})
                env = EconomyEnv(cfg)
                o = run_episode(env, ax, pol_fn, 24)
                survs.append(not o.died)
                rets.append(o.total_reward)
        return {"survival": sum(survs) / len(survs), "return": sum(rets) / len(rets)}

    orig = torch.load("data/ens_core_6003.pt", weights_only=False)
    orig.distributional_imagination = True
    seeds = list(range(410, 413))
    res = {}
    for tag, c in (("orig", orig), ("replica", core)):
        pol = lambda e: c.decide(e, n_sims=8, depth=2)
        res[tag] = {
            "in_dist": probe_eval(pol, EconomyConfig(), seeds, 7000),
            "shifted": probe_eval(pol, EconomyConfig(citizen_population=64), seeds, 7000),
        }
        print(tag, res[tag], flush=True)
    out["paired_eval"] = res

    # ---- decision divergence on states harvested from replica eval episodes ----
    print("harvesting replica shifted-eval trajectory states...", flush=True)
    div_rows = []
    axes = draw_axes(3, 42 + 410)
    for ep_i in range(2):
        cfg = EconomyConfig(seed=7000 + 410 * 100 + ep_i, citizen_population=64)
        env = EconomyEnv(cfg)
        env.reset(axes=axes[ep_i])
        while env.state.cash > 0 and env.state.month < 24:
            snap = copy.deepcopy(env.snapshot())
            row = {"month": int(env.state.month)}
            for tag, c in (("orig", orig), ("replica", core)):
                e2 = EconomyEnv(cfg)
                e2.restore(copy.deepcopy(snap))
                d = c.decide(e2, n_sims=8, depth=2)
                row[tag] = int(d[0] if isinstance(d, tuple) else d)
                row[tag + "_p"] = [round(float(x), 3) for x in (d[1] if isinstance(d, tuple) and d[1] else [0.0]*4)][:4]
            div_rows.append(row)
            act = core.decide(env, n_sims=8, depth=2)
            a, p = act if isinstance(act, tuple) else (act, [])
            env.step(a, list(p))
    n = len(div_rows)
    out["trajectory_divergence"] = {
        "n_states": n,
        "action_divergence": sum(1 for r in div_rows if r["orig"] != r["replica"]) / max(1, n),
        "param_divergence": sum(1 for r in div_rows if r["orig_p"] != r["replica_p"]) / max(1, n),
        "rows": div_rows[:30],
    }
    print("divergence:", {k: v for k, v in out["trajectory_divergence"].items() if k != "rows"}, flush=True)

    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("DONE replica", flush=True)


if __name__ == "__main__":
    main()
