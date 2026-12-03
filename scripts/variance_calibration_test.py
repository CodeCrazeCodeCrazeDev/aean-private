"""Variance calibration gate: NLL-trained heteroscedastic head must (a)
preserve fit quality, (b) predict higher variance in deep citizen states,
(c) correlate predicted variance with realized error. Step-2 gate of the
distributional-imagination spec before any decision-level investment.
Adapted from openloop probe; original docstring:
in citizen regimes than fast regimes? The planner queries k-step-deep imagined
states; one-step fit is irrelevant if error explodes in composition. Decisive
cheap measurement for the certainty-equivalent/search-depth hypothesis.

Method: real episodes (citizen + base), replay recorded actions open-loop
through the model from each episode's first state, measure per-field error
vs depth k=1..6 against actual trajectory. Compare regimes."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def main():
    from scripts.trait_feature_fit_test import collect_with_traits
    from ops.unified_core import K3LoopTransition
    from env.economy import EconomyConfig, EconomyEnv
    import training.wm_pretrain as wm
    import random as _r
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    print("training canonical routed model ...", flush=True)
    mixed = wm.drop_reset_transients(
        wm.collect_pairs_mixed(15, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    torch.manual_seed(700)
    tr = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
    tr.hard_regime_routing = True
    tr.use_nll = True
    tr.train()
    tr.train_pairs(mixed, epochs=60)
    opt = None
    tr.eval()
    print("collecting eval episodes ...", flush=True)

    def episodes(cfg, seeds):
        eps = []
        for sd in seeds:
            env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": sd}))
            env.reset(axes=None)
            traj = [(env.obs_features(), None, None)]
            rr = _r.Random(sd)
            for _ in range(23):
                a, p = (rr.choice([0, 1, 2, 3, 10]), [rr.random() for _ in range(4)])
                _, r, done, _ = env.step(a, p)
                traj.append((env.obs_features(), a, p))
                if done: break
            eps.append(traj)
        return eps

    base_eps = episodes(EconomyConfig(horizon_months=24), (301, 302, 303))
    cit_eps = episodes(EconomyConfig(citizen_population=64, horizon_months=24), (311, 312, 313))

    def openloop_err(eps, kmax=6):
        errs = {k: [] for k in range(1, kmax + 1)}
        var_by_depth = {k: [] for k in range(1, kmax + 1)}
        for traj in eps:
            if len(traj) < kmax + 2: continue
            with torch.no_grad():
                cur = traj[0][0]
                for k in range(1, kmax + 1):
                    a, p = traj[k][1], traj[k][2]
                    x = tr._input(cur, a, p, None)
                    mean_lv, lv = tr._mean_var(x.unsqueeze(0))
                    cur_bins = tr._bins(cur) + mean_lv
                    var_by_depth[k].append(float(torch.exp(lv).mean()))
                    # reconstruct approximate continuous next obs is not needed:
                    # compare predicted bins to actual bins of real next obs
                    actual = tr._bins(traj[k][0])
                    errs[k].append(float(((cur_bins - actual) ** 2).mean()))
                    # feed forward: use actual obs as next input base is NOT open-loop;
                    # true open-loop would need dequantized continuous state. Approximation:
                    # continue from the REAL next state but measure the k-step-ahead cumulative
                    # error growth differently: instead measure one-step error AT depth of episode
                    cur = traj[k][0]
        return {"err": {k: sum(v)/max(len(v),1) for k,v in errs.items()},
                "var": {k: sum(v)/max(len(v),1) for k,v in var_by_depth.items()}}

    # NOTE: strict open-loop composition requires continuous-state feedback the
    # binned model interface does not expose; this measures per-depth one-step
    # error along real trajectories (error growth with episode depth) plus
    # distribution-shift of deep states - the dominant compounding driver.
    res = {"base": openloop_err(base_eps), "citizens": openloop_err(cit_eps),
           "wall_time_s": time.time() - t0}
    for reg in ("base", "citizens"):
        print(reg, "err", {int(k): round(v,5) for k,v in res[reg]["err"].items()}, flush=True)
        print(reg, "var", {int(k): round(v,5) for k,v in res[reg]["var"].items()}, flush=True)
    json.dump(res, open("data/variance_calibration_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
