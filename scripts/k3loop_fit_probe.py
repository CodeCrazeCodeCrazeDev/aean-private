"""Fit-level discriminator for the fused K3Loop v2 vs plain-MoE control:
heldout MSE, train/heldout overfit gap, refinement drift, gate entropy.
Cheap - no PUCT. Gate criterion: if K3Loop-v2 heldout fit is not at
least comparable to MoE control, do not spend the 40-min decision eval."""
import json, sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import MoETransitionModel, K3LoopTransition
from env.economy import EconomyConfig
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

H = 24

def load_data():
    train = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    for seed in (101, 102):
        train += collect_pairs(10, seed=seed, horizon=H,
                               cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    train += collect_pairs(10, seed=104, horizon=H,
                           cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8)
    heldout = collect_pairs(4, seed=777, horizon=H,
                            cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    return train, heldout

def tensors(model, pairs):
    X = torch.stack([model._input(o, a, p) for o, a, p, r, d, n in pairs])
    Y = torch.stack([model._bins(n) - model._bins(o)
                     for o, a, p, r, d, n in pairs])
    return X, Y

def mse(model, pairs):
    X, Y = tensors(model, pairs)
    with torch.no_grad():
        return float(((model(X) - Y) ** 2).mean())

def main():
    train, heldout = load_data()
    out = {}
    for name, m in (("moe_control", MoETransitionModel(19, 11, h=256)),
                    ("k3loop_v2", K3LoopTransition(19, 11, loop_passes=2))):
        m.train_pairs(train, epochs=80)
        Xh, _ = tensors(m, heldout)
        r = {"heldout_mse": mse(m, heldout),
             "train_mse": mse(m, train[:2000]),
             "gate_entropy": m.gate_entropy(Xh)}
        if hasattr(m, "last_drifts"):
            mse(m, heldout)  # repopulate drifts
            r["drift_per_pass"] = m.last_drifts
        r["overfit_ratio"] = r["heldout_mse"] / max(r["train_mse"], 1e-9)
        out[name] = r
        print(name, json.dumps(r), flush=True)
    out["evidence_label"] = "[MEASURED synthetic-local]"
    json.dump(out, open("data/k3loop_fit_probe.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
