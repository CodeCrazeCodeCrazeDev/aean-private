"""Hard-regime-routing fit test: does ontology-structured routing repair
cross-regime interference where capacity and loss-weighting failed?
Same protocol as interference_repair_fit: identical mixed data, init,
eval sets. Promotion: citizen ~0.01x AND base ~0.01x in one model."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def main():
    from scripts.reset_transient_experiment import heldout_loss
    from scripts.trait_feature_fit_test import collect_with_traits
    from ops.unified_core import K3LoopTransition
    import training.wm_pretrain as wm
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    mixed = wm.drop_reset_transients(
        wm.collect_pairs_mixed(15, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    cit_val = collect_with_traits(6, seed=99, obs_extra=False)[:300]
    base_val = wm.drop_reset_transients(
        wm.collect_pairs(6, seed=98, horizon=24, explore_frac=0.5, obs_fn=obsf))[:300]

    def train_arm(hard, loop=False):
        torch.manual_seed(700)
        tr = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5)
        tr.hard_regime_routing = hard
        if loop:
            tr.hard_loop_routing = True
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
        return core

    rows = {}
    for label, hard, lp in (("expert_routing", True, False),
                            ("full_routing", True, True)):
        core = train_arm(hard, lp)
        hl_cit = heldout_loss(core, cit_val)
        hl_base = heldout_loss(core, base_val)
        rows[label] = {"citizen": round(hl_cit, 6), "base": round(hl_base, 6)}
        print(f"{label}: citizen {hl_cit:.6f} base {hl_base:.6f}", flush=True)
    out = {"evidence_label": "[MEASURED] hard-regime-routing fit test",
           "rows": rows, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/loop_routing_fit_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
