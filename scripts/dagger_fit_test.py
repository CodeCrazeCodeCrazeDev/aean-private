"""DAGGER-style distribution-matching test v2 [corrected: episode-level
train/eval split - v1 evaluated on training data, void]. The remedy for the
action-manifold extrapolation hypothesis. Original docstring:
confirmed action-manifold extrapolation deficit (2.28x) [MEASURED].
Fit-level gate: does adding on-policy transitions to training close the
on-policy error without degrading explore-fit? Decision confirm follows
if promoted. Adapted from action_manifold_fit.py; original docstring:
does the transition model predict as well under the neural policy's OWN
action distribution as under the explore-policy distribution it trained on?
Fit-level transfer blocker discriminator. If on-policy fit is much worse
than explore-fit, one-step heldout fit is irrelevant to planning quality -
the planner queries actions outside the training manifold and the real
deficit is action-conditional extrapolation."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def main():
    from scripts.reset_transient_experiment import heldout_loss
    from scripts.trait_feature_fit_test import collect_with_traits
    from ops.unified_core import K3LoopTransition
    from env.economy import EconomyConfig, EconomyEnv
    import training.wm_pretrain as wm
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    print("collecting mixed training data ...", flush=True)
    mixed = wm.drop_reset_transients(
        wm.collect_pairs_mixed(15, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    citval_explore = collect_with_traits(6, seed=99, obs_extra=False)[:300]
    print(f"mixed {len(mixed)} explore-eval {len(citval_explore)}", flush=True)

    torch.manual_seed(700)
    tr = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
    tr.hard_regime_routing = True
    class Shim: pass
    core = Shim(); core.transition = tr
    opt = torch.optim.AdamW(tr.parameters(), lr=1e-3)
    tr.train()
    hists = tr._reconstruct_histories(mixed) if tr.hist_dim else [None] * len(mixed)
    X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(mixed)])
    Y = torch.stack([tr._bins(n) - tr._bins(o) for o, a, p, r, d, n in mixed])
    for ep in range(60):
        perm = torch.randperm(len(X))
        for i in range(0, len(X), 64):
            idx = perm[i:i+64]
            loss = ((tr(X[idx]) - Y[idx]) ** 2).mean()
            opt.zero_grad(); loss.backward(); opt.step()
    fit_explore = heldout_loss(core, citval_explore)
    print(f"fit on EXPLORE-distribution citizen transitions: {fit_explore:.6f}", flush=True)

    # on-policy eval transitions: a greedy policy using the model's own reward-free
    # one-step lookahead - approximates the planner's action distribution cheaply
    # (full PUCT eval would cost hours; the action DISTRIBUTION is what matters)
    print("collecting on-policy citizen transitions ...", flush=True)
    tr.eval()
    onpol = []
    rngseeds = (211, 212, 213, 214, 215, 216)
    torch.manual_seed(0)  # env construction determinism
    for sd in rngseeds:
        env = EconomyEnv(EconomyConfig(citizen_population=64, horizon_months=24, seed=sd * 1000 + 7))
        env.reset(axes=None)
        while True:
            obs_t = env.obs_features()
            # model-guided greedy action: sample candidate actions, pick the one
            # whose imagined next-state cash+revenue is highest
            best_a, best_p, best_score = 10, [0.0]*4, -1e9
            import random as _r
            rr = _r.Random(sd)
            for _ in range(12):
                a = rr.choice([0, 1, 2, 3, 4, 5, 10])
                p = [rr.random() for _ in range(4)]
                with torch.no_grad():
                    x = tr._input(obs_t, a, p, None)
                    delta = tr(x.unsqueeze(0) if x.dim() == 1 else x)
                    nxt = tr._bins(obs_t) + delta
                    score = float(nxt[0, 0] + nxt[0, 6])  # cash + revenue bins
                if score > best_score:
                    best_a, best_p, best_score = a, p, score
            _, r, done, _ = env.step(best_a, best_p)
            onpol.append((obs_t, best_a, best_p, r, done, env.obs_features(), sd))
            if done:
                break
    train_seeds = {211, 212, 213, 214}
    onpol_tr = [p[:6] for p in onpol if p[6] in train_seeds]
    onpol_ev = [p[:6] for p in onpol if p[6] not in train_seeds]
    print(f"on-policy pairs {len(onpol)} (train {len(onpol_tr)} eval {len(onpol_ev)})", flush=True)
    fit_onpol = heldout_loss(core, onpol_ev[:300])
    print(f"fit on ON-POLICY citizen transitions: {fit_onpol:.6f}", flush=True)
    ratio = fit_onpol / max(fit_explore, 1e-9)
    print(f"RATIO on-policy/explore: {ratio:.2f}", flush=True)

    # DAGGER iteration: retrain from same init with on-policy data added
    print("retraining with on-policy data added (same init) ...", flush=True)
    torch.manual_seed(700)
    tr2 = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
    tr2.hard_regime_routing = True
    core2 = Shim(); core2.transition = tr2
    opt2 = torch.optim.AdamW(tr2.parameters(), lr=1e-3)
    tr2.train()
    aug = mixed + onpol_tr
    hists2 = tr2._reconstruct_histories(aug) if tr2.hist_dim else [None] * len(aug)
    X2 = torch.stack([tr2._input(o, a, p, hists2[i]) for i, (o, a, p, r, d, n) in enumerate(aug)])
    Y2 = torch.stack([tr2._bins(n) - tr2._bins(o) for o, a, p, r, d, n in aug])
    for ep in range(60):
        perm = torch.randperm(len(X2))
        for i in range(0, len(X2), 64):
            idx = perm[i:i+64]
            loss = ((tr2(X2[idx]) - Y2[idx]) ** 2).mean()
            opt2.zero_grad(); loss.backward(); opt2.step()
    fit2_explore = heldout_loss(core2, citval_explore)
    fit2_onpol = heldout_loss(core2, onpol_ev[:300])
    print(f"RETRAINED fit explore {fit2_explore:.6f} onpolicy {fit2_onpol:.6f} "
          f"(baseline {fit_explore:.6f}/{fit_onpol:.6f})", flush=True)
    verdict = ("PROMOTED - on-policy gap closed, explore intact"
               if fit2_onpol < fit_onpol * 0.7 and fit2_explore < fit_explore * 1.2
               else "REJECTED or partial")
    print(f"VERDICT: {verdict}", flush=True)
    json.dump({"baseline": {"explore": fit_explore, "onpolicy": fit_onpol},
               "dagger": {"explore": fit2_explore, "onpolicy": fit2_onpol},
               "verdict": verdict, "n_onpolicy_pairs": len(onpol),
               "wall_time_s": time.time() - t0},
              open("data/dagger_fit_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
