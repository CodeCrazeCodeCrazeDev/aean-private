"""Interference repair fit test: capacity vs optimization vs control.
Single eval set, same init, canonical-mixed training data throughout.

  control_3exp:    n_experts=3, uniform loss (canonical)
  capacity_6exp:   n_experts=6, uniform loss
  citupweight_3exp: n_experts=3, citizen-source transitions weighted 3x

Measured per regime: citizen heldout AND non-citizen heldout (a repair that
helps citizens but destroys tom is interference-shifting, not repair).
Promotion: citizen fit improves materially AND non-citizen does not degrade."""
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
    print("collecting ...", flush=True)
    mixed = wm.drop_reset_transients(
        wm.collect_pairs_mixed(15, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    cit_val = collect_with_traits(6, seed=99, obs_extra=False)[:300]
    # non-citizen eval: in-distribution base config
    base_val = wm.drop_reset_transients(
        wm.collect_pairs(6, seed=98, horizon=24, explore_frac=0.5, obs_fn=obsf))[:300]
    # citizen-source mask within mixed: round-robin configs means every 3rd
    # episode is citizens - identify by nonzero citizen observable fields
    # (sub_rate>0). tag pairs by obs field 16-18 nonzero.
    def is_citizen(pair):
        return bool((pair[0][0][16] > 0) or (pair[0][0][17] > 0))
    print(f"mixed {len(mixed)} citval {len(cit_val)} baseval {len(base_val)}", flush=True)

    def train_arm(n_experts, cit_weight):
        torch.manual_seed(700)
        tr = K3LoopTransition(19, 11, h=256, n_experts=n_experts, loop_passes=2, hist_k=5)
        class Shim: pass
        core = Shim(); core.transition = tr
        opt = torch.optim.AdamW(tr.parameters(), lr=1e-3)
        tr.train()
        hists = tr._reconstruct_histories(mixed) if tr.hist_dim else [None] * len(mixed)
        X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(mixed)])
        Y = torch.stack([tr._bins(n) - tr._bins(o) for o, a, p, r, d, n in mixed])
        W = torch.tensor([cit_weight if is_citizen(p) else 1.0 for p in mixed])
        for ep in range(60):
            perm = torch.randperm(len(X))
            for i in range(0, len(X), 64):
                idx = perm[i:i+64]
                err = ((tr(X[idx]) - Y[idx]) ** 2).mean(1)
                loss = (err * W[idx]).mean()
                opt.zero_grad(); loss.backward(); opt.step()
        return core

    rows = {}
    for label, ne, cw in (("control_3exp", 3, 1.0),
                          ("capacity_6exp", 6, 1.0),
                          ("citupweight_3exp", 3, 3.0)):
        core = train_arm(ne, cw)
        hl_cit = heldout_loss(core, cit_val)
        hl_base = heldout_loss(core, base_val)
        rows[label] = {"citizen": round(hl_cit, 6), "base": round(hl_base, 6)}
        print(f"{label}: citizen {hl_cit:.6f} base {hl_base:.6f}", flush=True)
    out = {"evidence_label": "[MEASURED] interference repair fit test",
           "rows": rows, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/interference_repair_fit_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
