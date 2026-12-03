"""CEA-01 follow-up: trajectory-manifold diagnostic (H5).

The probe diagnostic found ZERO decision divergence on rules-played probe
states despite confirmed prediction damage. Hypothesis H5: destruction is
a closed-loop trajectory phenomenon - damage concentrates in states the
adapted policy itself visits, which rules-constructed probes never sample.

Method: harvest states from closed-loop episodes run by EACH core in the
collapse regime (shifted citizens), then measure decision divergence and
counterfactual prediction error ON those harvested states, paired.
"""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/cea01_trajectory_diag.json"


def harvest(core, seed_base, n_episodes=2, citizens=True):
    """run closed-loop episodes, snapshotting env at every month."""
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes
    states = []
    for ep in range(n_episodes):
        seed = seed_base + ep
        axes = draw_axes(1, 7000 + seed)
        cfg = EconomyConfig(seed=seed, citizen_population=64 if citizens else 0)
        env = EconomyEnv(cfg)
        env.reset(axes=axes[0])
        while env.state.cash > 0 and env.state.month < env.cfg.horizon_months:
            states.append({"month": int(env.state.month),
                           "cash": float(env.state.cash),
                           "snap": copy.deepcopy(env.snapshot()),
                           "obs": env.obs_features().flatten().clone(),
                           "seed": seed})
            act = core.decide(env, n_sims=8, depth=2)
            a, p = act if isinstance(act, tuple) else (act, [])
            env.step(a, list(p))
        states.append({"final_cash": float(env.state.cash),
                       "final_month": int(env.state.month),
                       "terminal": True, "seed": seed})
    return states


def main():
    from env.economy import EconomyEnv, EconomyConfig
    from env.trace import action_grid

    out = {}
    orig = torch.load("data/ens_core_6003.pt", weights_only=False)
    orig.distributional_imagination = True
    adap = torch.load("data/diag_adapted_core.pt", weights_only=False)
    adap.distributional_imagination = True

    print("harvesting orig-core trajectories (shifted)...", flush=True)
    traj_orig = harvest(orig, 9100)
    print("harvesting adap-core trajectories (shifted)...", flush=True)
    traj_adap = harvest(adap, 9100)

    def episode_summ(traj):
        terms = [t for t in traj if t.get("terminal")]
        return [(t["final_month"], round(t["final_cash"], 2)) for t in terms]

    out["episode_outcomes"] = {"orig": episode_summ(traj_orig),
                               "adap": episode_summ(traj_adap)}
    print("outcomes:", out["episode_outcomes"], flush=True)

    # paired decision divergence + prediction error on harvested states
    def probe_states(traj, label):
        recs = []
        real_states = [t for t in traj if not t.get("terminal")]
        for t in real_states:
            env = EconomyEnv(EconomyConfig(seed=t["seed"], citizen_population=64))
            env.restore(copy.deepcopy(t["snap"]))
            row = {"month": t["month"], "cash": round(t["cash"], 3)}
            for tag, core in (("orig", orig), ("adap", adap)):
                e = EconomyEnv(EconomyConfig(seed=t["seed"], citizen_population=64))
                e.restore(copy.deepcopy(t["snap"]))
                d = core.decide(e, n_sims=8, depth=2)
                row[tag] = int(d[0] if isinstance(d, tuple) else d)
                row[tag + "_params"] = [round(float(x), 3) for x in (d[1] if isinstance(d, tuple) and d[1] else [0.0] * 4)][:4]
            # counterfactual prediction error at this state: WAIT action
            snap = env.snapshot()
            a, p = 10, [0.0] * 4
            env.step(a, p)
            real_next = env.obs_features()
            env.restore(snap)
            with torch.no_grad():
                po = orig.transition.next_cont(t["obs"].unsqueeze(0), a, p)
                pa = adap.transition.next_cont(t["obs"].unsqueeze(0), a, p)
            row["err_orig"] = float((po.flatten() - real_next.flatten()).abs().mean())
            row["err_adap"] = float((pa.flatten() - real_next.flatten()).abs().mean())
            recs.append(row)
        return recs

    print("probing orig-trajectory states...", flush=True)
    ro = probe_states(traj_orig, "orig")
    print("probing adap-trajectory states...", flush=True)
    ra = probe_states(traj_adap, "adap")

    import statistics
    def summarize(recs, label):
        n = len(recs)
        action_div = sum(1 for r in recs if r["orig"] != r["adap"]) / max(1, n)
        param_div = sum(1 for r in recs if r["orig"] == r["adap"] and r["orig_params"] != r["adap_params"]) / max(1, n)
        return {
            "n_states": n,
            "action_divergence": round(action_div, 3),
            "param_divergence_given_same_action": round(param_div, 3),
            "err_orig_mean": round(statistics.mean(r["err_orig"] for r in recs), 5),
            "err_adap_mean": round(statistics.mean(r["err_adap"] for r in recs), 5),
            "err_ratio": round(statistics.mean(r["err_adap"] for r in recs) / max(1e-9, statistics.mean(r["err_orig"] for r in recs)), 3),
            "rows": recs,
        }

    out["on_orig_trajectory"] = summarize(ro, "orig")
    out["on_adap_trajectory"] = summarize(ra, "adap")
    print("on orig traj:", {k: v for k, v in out["on_orig_trajectory"].items() if k != "rows"}, flush=True)
    print("on adap traj:", {k: v for k, v in out["on_adap_trajectory"].items() if k != "rows"}, flush=True)

    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("DONE traj", flush=True)


if __name__ == "__main__":
    main()
