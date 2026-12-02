"""Per-regime held-out transition fit: does the world model underfit
citizen-demand dynamics specifically? Uses the canonical heldout_loss
interface from reset_transient_experiment (delta prediction, reconstructed
histories) so numbers are comparable to the campaign's fit measurements."""
import sys, json
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)
import random

def heldout_loss(core, val_pairs):
    tr = core.transition
    tr.eval()
    hists = tr._reconstruct_histories(val_pairs) if tr.hist_dim else [None] * len(val_pairs)
    X = torch.stack([tr._input(o, a, p, hists[i])
                     for i, (o, a, p, r, d, n) in enumerate(val_pairs)])
    Y = torch.stack([tr._bins(n) - tr._bins(o)
                     for o, a, p, r, d, n in val_pairs])
    with torch.no_grad():
        err = ((tr(X) - Y) ** 2).mean(1)
    return float(err.mean())

def measure(weights_path="data/vst_instance_3001_weights.pt", out_path="data/per_regime_fit_v1.json"):
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    from scripts.reset_transient_experiment import build_core
    core = build_core()
    sd = torch.load(weights_path)
    core.transition.load_state_dict(sd["transition"])
    rng = random.Random(77)
    obsf = lambda env: env.obs_features()
    rows = {}
    for reg, cfg in (("in_distribution", EconomyConfig()),
                     ("shifted_tom", EconomyConfig(tom_competitors=True)),
                     ("shifted_citizens", EconomyConfig(citizen_population=64)),
                     ("shifted_both", EconomyConfig(tom_competitors=True, citizen_population=64))):
        pairs = wm.drop_reset_transients(
            wm.collect_pairs(8, seed=rng.randint(0, 10**6), horizon=24, cfg=cfg,
                             explore_frac=0.5, obs_fn=obsf))
        rows[reg] = {"heldout_loss": round(heldout_loss(core, pairs[:400]), 6), "n": min(len(pairs), 400)}
        print(f"  {reg}: loss {rows[reg]['heldout_loss']:.6f} (n={rows[reg]['n']})", flush=True)
    out = {"evidence_label": "[MEASURED] per-regime held-out transition fit, vst instance 3001",
           "rows": rows}
    json.dump(out, open(out_path, "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    measure()
