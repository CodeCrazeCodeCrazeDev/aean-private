"""RESET-TRANSIENT experiment: single variable - training data raw vs
reset-filtered (first-step off-manifold transitions removed). Same seeds,
architecture, epochs. Held-out loss on CLEAN dynamics only, computed
with the trainer's own input/target construction."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from training.wm_pretrain import collect_pairs, collect_pairs_mixed, drop_reset_transients
from env.economy import EconomyConfig
H = 24

def build_core():
    from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
    from aean.ranker import make_ranker
    core = UnifiedCognitiveCore(make_ranker("cont"))
    core.continuous = True
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    return core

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

def main():
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    raw = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8, obs_fn=obsf)
    raw += collect_pairs(10, seed=201, horizon=H,
                         cfg=EconomyConfig(citizen_population=64),
                         explore_frac=0.3, obs_fn=obsf)
    clean = drop_reset_transients(raw)
    print(f"train: raw {len(raw)} / clean {len(clean)}", flush=True)
    val = collect_pairs_mixed(8, seed=77, horizon=H, explore_frac=0.5, obs_fn=obsf)
    val_clean = drop_reset_transients(val)
    val_clean = val_clean[:400]
    print(f"val clean: {len(val_clean)}", flush=True)
    results = {}
    for label, data in (("raw", raw), ("clean", clean)):
        torch.manual_seed(700)
        core = build_core()
        core.observe_many(list(data))
        rec = core.consolidate(wm_epochs=60)
        hl = heldout_loss(core, val_clean)
        results[label] = {"wm_train_loss": rec["wm_final_loss"], "heldout_loss": hl}
        print(f"{label}: train {rec['wm_final_loss']:.5f} heldout {hl:.5f}", flush=True)
    results["verdict"] = ("adopt" if results["clean"]["heldout_loss"] <
                          results["raw"]["heldout_loss"] else "eliminate")
    results["evidence_label"] = "[MEASURED] reset-transient single-variable experiment"
    results["elapsed_s"] = round(time.time() - t0, 1)
    json.dump(results, open("data/reset_transient_experiment.json", "w"), indent=1)
    print("verdict:", results["verdict"], flush=True)

if __name__ == "__main__":
    main()
