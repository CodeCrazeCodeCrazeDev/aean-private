"""Post-routing repair scan: eliminations retested WITH hard regime routing.
The capacity/data-scaling eliminations were measured in the SOFT-gated regime
where extra capacity/data amplified interference; hard routing structurally
blocks interference, so per-expert data volume and capacity become logically
different variables. Single eval sets, same init per arm.

  routed_control:   n_experts=3, canonical mixed, routing ON
  routed_citdata3x: n_experts=3, canonical + 2x extra citizen data, routing ON
  routed_cap6:      n_experts=6, canonical mixed, routing ON

Promotion: citizen fit improves materially AND base does not degrade.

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

    extra_cit = collect_with_traits(12, seed=77, obs_extra=False)
    extra_cit = [p for p in extra_cit if not (p[0][0][16] == 0 and p[0][0][17] == 0)]
    print(f"extra citizen pairs {len(extra_cit)}", flush=True)

    def train_arm(n_experts, cit_weight, train_data):
        torch.manual_seed(700)
        tr = K3LoopTransition(19, 11, h=256, n_experts=n_experts, loop_passes=2, hist_k=5)
        tr.hard_regime_routing = True  # routing active during training
        class Shim: pass
        core = Shim(); core.transition = tr
        opt = torch.optim.AdamW(tr.parameters(), lr=1e-3)
        tr.train()
        hists = tr._reconstruct_histories(train_data) if tr.hist_dim else [None] * len(train_data)
        X = torch.stack([tr._input(o, a, p, hists[i]) for i, (o, a, p, r, d, n) in enumerate(train_data)])
        Y = torch.stack([tr._bins(n) - tr._bins(o) for o, a, p, r, d, n in train_data])
        W = torch.tensor([cit_weight if is_citizen(p) else 1.0 for p in train_data])
        for ep in range(60):
            perm = torch.randperm(len(X))
            for i in range(0, len(X), 64):
                idx = perm[i:i+64]
                err = ((tr(X[idx]) - Y[idx]) ** 2).mean(1)
                loss = (err * W[idx]).mean()
                opt.zero_grad(); loss.backward(); opt.step()
        return core

    rows = {}
    mixed3x = mixed + extra_cit
    for label, ne, cw, td in (("routed_control", 3, 1.0, mixed),
                              ("routed_citdata3x", 3, 1.0, mixed3x),
                              ("routed_cap6", 6, 1.0, mixed)):
        core = train_arm(ne, cw, td)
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
