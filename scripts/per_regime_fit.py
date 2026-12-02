"""Per-regime held-out transition fit: does the world model underfit
citizen-demand dynamics specifically? [NOT RUN pending VST weights]

Motivation: fast/slow asymmetry is robust across all interventions. If
held-out transition loss is much worse in citizen regimes, the deficit is
representational (underfitting nonlinear population dynamics); if loss is
uniform, the deficit is in value/search composition instead - different
repair targets."""
import sys, json
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)
import random

def measure(weights_path="data/vst_instance_3001_weights.pt", out_path="data/per_regime_fit_v1.json"):
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    import scripts.train_cont_cache as tcc
    from eval.baselines import rules_policy
    core = tcc.build_cont_core()
    sd = torch.load(weights_path)
    core.transition.load_state_dict(sd["transition"])
    hk = getattr(core.transition, "hist_k", 0)
    rng = random.Random(77)
    rows = {}
    for reg, cfg in (("in_distribution", EconomyConfig()),
                     ("shifted_tom", EconomyConfig(tom_competitors=True)),
                     ("shifted_citizens", EconomyConfig(citizen_population=64)),
                     ("shifted_both", EconomyConfig(tom_competitors=True, citizen_population=64))):
        pairs = wm.drop_reset_transients(wm.collect_pairs(8, seed=rng.randint(0, 10**6), cfg=cfg))
        tot, n = 0.0, 0
        for obs_t, a, p, r, done, obs_tp1 in pairs:
            if hk:
                core.transition.set_history([(a, 0.0)] * hk)  # approximate history
            pred = core.transition.next_cont(obs_t, a, list(p) if not isinstance(p, list) else p)
            tgt = torch.tensor(obs_tp1, dtype=torch.float32)
            pr = torch.tensor(pred[0] if isinstance(pred, (list, tuple)) else pred, dtype=torch.float32)
            tot += float(((pr - tgt) ** 2).mean()); n += 1
        rows[reg] = {"mse": round(tot / max(n, 1), 6), "n": n}
        print(f"  {reg}: mse {rows[reg]['mse']:.6f} (n={n})", flush=True)
    out = {"evidence_label": "[MEASURED] per-regime held-out transition fit", "rows": rows}
    json.dump(out, open(out_path, "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    measure()
