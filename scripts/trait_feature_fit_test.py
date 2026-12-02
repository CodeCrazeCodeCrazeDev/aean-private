"""Trait-sufficient-statistics representation test [fit-level, decisive-cheap]:
does augmenting observations with population trait-distribution moments
close the citizen-regime transition-fit gap?

Defect [REPO]: citizens carry latent traits (price_sens, quality_sens,
novelty, loyalty, risk_tol) whose DISTRIBUTION determines demand elasticity,
but obs exposes only subscriber-outcome aggregates (sub_rate, sat, at_risk).
Two populations identical in observables respond differently to the same
price/quality action - demand response is structurally unidentifiable from
current features. The ontology knows this decomposition; the network cannot.

Design: fit-level only, single variable. Same architecture, same data,
same init seed; control = 19 canonical features, treatment = 19 + 6 trait
moments (per-population mean/std of price_sens, quality_sens, loyalty).
Oracle-trait features are an upper-bound probe: if even perfect trait
knowledge does not improve fit, the direction dies cheaply; if it does,
the deployment question (in-rollout estimation = market research) becomes
worth solving. Citizen-regime data only."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def trait_moments(env):
    """population trait-distribution moments - the sufficient statistics of
    demand elasticity [REPO population.py]. Normalized to ~[0,1]."""
    if env.population is None:
        return [0.0] * 6
    cits = env.population.citizens
    n = max(len(cits), 1)
    def ms(f):
        vals = [getattr(c, f) for c in cits]
        m = sum(vals) / n
        v = sum((x - m) ** 2 for x in vals) / n
        return m, v ** 0.5
    out = []
    for f, scale in (("price_sens", 1.0), ("quality_sens", 1.0), ("loyalty", 1.0)):
        m, sd = ms(f)
        out += [min(1.0, m / scale / 2), min(1.0, sd / scale)]
    return out

def collect_with_traits(n_episodes, seed, horizon=24, explore_frac=0.5, obs_extra=False):
    """collect_pairs clone that appends trait moments to obs when obs_extra.
    Returns pairs whose obs vectors are widened; same schema otherwise."""
    import random
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import rules_policy
    from training.wm_pretrain import sample_axes, drop_reset_transients
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(citizen_population=64, horizon_months=horizon,
                                   seed=seed))
    pairs = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            if env.state.cash <= 0:
                break
            def obs():
                base = env.obs_features()[0].tolist()
                if obs_extra:
                    base = base + trait_moments(env)
                return torch.tensor([base], dtype=torch.float32)
            obs_t = obs()
            if rng.random() < explore_frac:
                a = rng.choice([0, 1, 2, 3, 4, 6, 9, 10])
                p = [rng.random(), rng.random(), rng.random(), rng.random()]
            else:
                a, p = rules_policy(env)
            _, r, done, _ = env.step(a, p)
            pairs.append((obs_t, a, p, r, done, obs()))
            if done:
                break
    return drop_reset_transients(pairs)

def main():
    from scripts.reset_transient_experiment import heldout_loss
    from ops.unified_core import K3LoopTransition
    t0 = time.time()
    print("collecting citizen data (control 19f / treatment 25f) ...", flush=True)
    train_ctl = collect_with_traits(14, seed=11, obs_extra=False)
    train_trt = collect_with_traits(14, seed=11, obs_extra=True)
    val_ctl = collect_with_traits(6, seed=99, obs_extra=False)[:300]
    val_trt = collect_with_traits(6, seed=99, obs_extra=True)[:300]
    print(f"train {len(train_ctl)} val {len(val_ctl)}", flush=True)
    rows = {}
    for label, n_in, trdata, vdata in (("control_19f", 19, train_ctl, val_ctl),
                                       ("traits_25f", 25, train_trt, val_trt)):
        torch.manual_seed(700)
        tr = K3LoopTransition(n_in, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
        # minimal core shim for heldout_loss interface
        class Shim:
            pass
        core = Shim()
        core.transition = tr
        # train transition model only
        opt = torch.optim.AdamW(tr.parameters(), lr=1e-3)
        tr.train()
        hists = tr._reconstruct_histories(trdata) if tr.hist_dim else [None] * len(trdata)
        X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(trdata)])
        Y = torch.stack([tr._bins(n) - tr._bins(o) for o, a, p, r, d, n in trdata])
        for ep in range(60):
            perm = torch.randperm(len(X))
            for i in range(0, len(X), 64):
                idx = perm[i:i+64]
                loss = ((tr(X[idx]) - Y[idx]) ** 2).mean()
                opt.zero_grad(); loss.backward(); opt.step()
        hl = heldout_loss(core, vdata)
        rows[label] = {"citizen_heldout_loss": round(hl, 6)}
        print(f"{label}: citizen heldout {hl:.6f}", flush=True)
    ctl, trt = rows["control_19f"]["citizen_heldout_loss"], rows["traits_25f"]["citizen_heldout_loss"]
    verdict = "representation-helps" if trt < ctl * 0.85 else "representation-insufficient"
    out = {"evidence_label": "[MEASURED] trait-moment representation fit test, citizen regime, fit-level",
           "rows": rows, "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/trait_fit_test_v1.json", "w"), indent=1)
    print(f"VERDICT: {verdict} (ctl {ctl:.4f} trt {trt:.4f})", flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
