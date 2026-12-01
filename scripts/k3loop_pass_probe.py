"""Per-pass refinement diagnostic: does loop refinement improve heldout
fit or amplify error? Cheap - training + MSE only, no PUCT.
Compares: K3Loop eval-time passes=1 vs passes=2, drift magnitudes,
and plain-MoE control on identical data."""
import json, sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import K3LoopTransition
from env.economy import EconomyConfig
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

H = 24

def batch_xy(pairs, dev="cpu"):
    xs = torch.tensor([p[0] for p in pairs], dtype=torch.float32)
    ys = torch.tensor([p[2] for p in pairs], dtype=torch.float32)
    acts = torch.tensor([p[1] for p in pairs], dtype=torch.long)
    return xs, acts, ys

def mse_of(model, pairs, passes=None):
    xs, acts, ys = batch_xy(pairs)
    with torch.no_grad():
        if passes is not None:
            out = model.forward(xs, acts, passes=passes)
        else:
            out = model.forward(xs, acts)
        pred = out["next_bins"] if isinstance(out, dict) and "next_bins" in out else out[0] if isinstance(out, tuple) else out
    return float(((pred - ys) ** 2).mean())

def main():
    train = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    for seed in (101, 102):
        train += collect_pairs(10, seed=seed, horizon=H,
                               cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    train += collect_pairs(10, seed=104, horizon=H,
                           cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8)
    heldout = collect_pairs(4, seed=777, horizon=H,
                            cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    out = {}
    for name, cls_kw in (("k3loop", dict(loop_passes=2)),):
        m = K3LoopTransition(19, 11, **cls_kw)
        # replicate core training path
        m.train_pairs(train, epochs=80)
        r = {"mse_pass1": mse_of(m, heldout, passes=1),
             "mse_pass2": mse_of(m, heldout, passes=2),
             "mse_train_p2": mse_of(m, train[:2000], passes=2)}
        # drift magnitudes at eval
        xs, acts, _ = batch_xy(heldout)
        with torch.no_grad():
            o = m.forward(xs, acts, passes=2)
            if "drift" in o:
                r["drift_per_pass"] = [float(d.abs().mean()) for d in o["drift"]]
            elif "drifts" in o:
                r["drift_per_pass"] = [float(d.abs().mean()) for d in o["drifts"]]
        out[name] = r
        print(name, json.dumps(r), flush=True)
    json.dump(out, open("data/k3loop_pass_probe.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
