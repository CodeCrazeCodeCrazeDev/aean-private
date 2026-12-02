"""Interference-confirm experiment: is the citizen-regime fit deficit
cross-regime interference in mixed training rather than intrinsic
unpredictability? Plus gate-specialization analysis: does the MoE gate
actually specialize experts by regime?

Design: identical architecture, same init seed, same epochs.
  arm A: citizen-only training data
  arm B: canonical-mixed training data (citizen+tom+base)
Both evaluated on the SAME held-out citizen eval set. Then: gate-activation
analysis on arm B - mean expert weights per regime; high specialization
(orthogonal weight vectors) would contradict simple capacity starvation,
uniform weights support it."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def main():
    from scripts.reset_transient_experiment import heldout_loss
    from scripts.trait_feature_fit_test import collect_with_traits
    from ops.unified_core import K3LoopTransition
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    print("collecting data ...", flush=True)
    cit_train = collect_with_traits(14, seed=11, obs_extra=False)
    val = collect_with_traits(6, seed=99, obs_extra=False)[:300]
    mixed = wm.drop_reset_transients(
        wm.collect_pairs_mixed(15, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    print(f"cit {len(cit_train)} mixed {len(mixed)} val {len(val)}", flush=True)

    def train_arm(data):
        torch.manual_seed(700)
        tr = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
        class Shim: pass
        core = Shim(); core.transition = tr
        opt = torch.optim.AdamW(tr.parameters(), lr=1e-3)
        tr.train()
        hists = tr._reconstruct_histories(data) if tr.hist_dim else [None] * len(data)
        X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(data)])
        Y = torch.stack([tr._bins(n) - tr._bins(o) for o, a, p, r, d, n in data])
        for ep in range(60):
            perm = torch.randperm(len(X))
            for i in range(0, len(X), 64):
                idx = perm[i:i+64]
                loss = ((tr(X[idx]) - Y[idx]) ** 2).mean()
                opt.zero_grad(); loss.backward(); opt.step()
        return core, tr

    rows = {}
    models = {}
    for label, data in (("citizen_only", cit_train), ("canonical_mixed", mixed)):
        core, tr = train_arm(data)
        hl = heldout_loss(core, val)
        rows[label] = {"citizen_heldout_loss": round(hl, 6), "n_train": len(data)}
        models[label] = tr
        print(f"{label}: citizen heldout {hl:.6f} (n={len(data)})", flush=True)
    # gate specialization analysis on the mixed model: mean expert weights
    # per regime's transitions
    tr = models["canonical_mixed"]
    tr.eval()
    gate_rows = {}
    for reg, data in (("citizen", cit_train[:150]), ("mixed", mixed[:150])):
        hists = tr._reconstruct_histories(data) if tr.hist_dim else [None] * len(data)
        X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(data)])
        with torch.no_grad():
            w = torch.softmax(tr.gate(tr._embed(X) if hasattr(tr, "_embed") else X), dim=-1)
        gate_rows[reg] = [round(float(x), 3) for x in w.mean(0)]
        print(f"gate weights {reg}: {gate_rows[reg]}", flush=True)
    interference = rows["canonical_mixed"]["citizen_heldout_loss"] > rows["citizen_only"]["citizen_heldout_loss"] * 1.3
    out = {"evidence_label": "[MEASURED] interference confirm + gate specialization",
           "rows": rows, "gate_weights": gate_rows,
           "interference_confirmed": bool(interference),
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/interference_confirm_v1.json", "w"), indent=1)
    print(f"INTERFERENCE {'CONFIRMED' if interference else 'NOT CONFIRMED'}", flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
