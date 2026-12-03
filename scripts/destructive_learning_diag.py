"""Destructive-learning root-cause diagnostic (Task 5). Reproduces the
REPLAY cycle-1 adaptation compactly, then paired diagnostics original-vs-
adapted on identical states/transitions. Bounded: 4 collection episodes."""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes
    out = {}
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True
    orig_trans = copy.deepcopy(core.transition.state_dict())

    # reproduce damaging adaptation: collect in-dist then train (replay recipe)
    added = 0
    for i in range(4):
        seed = 300 + 10 + i
        axes = draw_axes(1, 100 + seed)
        env = EconomyEnv(EconomyConfig(seed=2000 + seed))
        env.reset(axes=axes[0])
        for _ in range(24):
            act = core.decide(env, n_sims=8, depth=2)
            a, p = act if isinstance(act, tuple) else (act, [])
            obs_t = env.obs_features()
            _, r, done, info = env.step(a, list(p))
            ea, ep = (10, [0.0]*4) if info.get("gated") else (a, list(p))
            core.observe((obs_t, int(ea), list(ep), r, done, env.obs_features()))
            added += 1
            if done:
                break
    out["collection"] = {"transitions": added}

    # pre-training measurements on heldout-style transitions per regime
    buf = list(core.buffer)
    def pred_err(transition, pairs):
        errs = []
        with torch.no_grad():
            for (o, a, p, r, d, nx) in pairs:
                try:
                    pred = transition.next_cont(o, int(a), list(p))
                    errs.append(float((pred.flatten() - nx.flatten()).abs().mean()))
                except Exception:
                    pass
        return sum(errs)/max(1,len(errs))
    # regime separation via citizen fields 16-18 of obs
    def regime_split(pairs):
        cit = [t for t in pairs if float(t[0].flatten()[16:].abs().sum()) > 0]
        noncit = [t for t in pairs if float(t[0].flatten()[16:].abs().sum()) == 0]
        return noncit, cit
    test_pairs = buf[int(len(buf)*0.8):][:300]
    noncit, cit = regime_split(test_pairs)
    out["pre_adapt"] = {"mae_noncit": pred_err(core.transition, noncit),
                        "mae_citizen": pred_err(core.transition, cit),
                        "n_citizen_pairs": len(cit), "n_noncit": len(noncit)}

    # decisions before adaptation on fixed probe states (paired)
    probe_states = []
    for cfg, tag in ((EconomyConfig(seed=777), "inD"), (EconomyConfig(seed=778, citizen_population=64), "cit")):
        env = EconomyEnv(cfg)
        env.reset()
        probe_states.append((tag, env))
    pre_decisions = {tag: (core.decide(env, n_sims=8, depth=2)[0] if isinstance(core.decide(env, n_sims=8, depth=2), tuple) else core.decide(env, n_sims=8, depth=2)) for tag, env in probe_states}

    # execute the damaging training
    loss = core.transition.train_pairs(list(core.buffer)[-1500:], epochs=2, lr=1e-3)
    out["training"] = {"final_loss": float(loss) if loss is not None else None}

    # post measurements, identical pairs/states
    out["post_adapt"] = {"mae_noncit": pred_err(core.transition, noncit),
                         "mae_citizen": pred_err(core.transition, cit)}
    post_decisions = {tag: (core.decide(env, n_sims=8, depth=2)[0] if isinstance(core.decide(env, n_sims=8, depth=2), tuple) else core.decide(env, n_sims=8, depth=2)) for tag, env in probe_states}
    out["decision_agreement"] = {tag: int(pre_decisions[tag] == post_decisions[tag]) for tag, _ in probe_states}
    # parameter drift norm
    drift = 0.0
    for (n, p), (n2, q) in zip(core.transition.state_dict().items(), orig_trans.items()):
        drift += float((p - q).norm())
    out["param_drift_total_norm"] = drift
    # variance calibration shift
    with torch.no_grad():
        o, a, p, r, d, nx = test_pairs[0]
        x = core.transition._input(o, int(a), list(p)).unsqueeze(0)
        _, lv = core.transition._mean_var(x)
        out["post_mean_pred_var"] = float(lv.exp().mean())
    torch.save(core, "data/diag_adapted_core.pt")
    out["adapted_checkpoint"] = "data/diag_adapted_core.pt"
    json.dump(out, open("data/destructive_diag.json", "w"), indent=1)
    print(json.dumps(out, default=str)[:600], flush=True)
    print("DONE diag", flush=True)

if __name__ == "__main__":
    main()
