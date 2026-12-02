"""Citizen-regime fit scaling test: is the 0.0352 citizen loss a data/capacity
deficit or the intrinsic noise floor of stochastic population dynamics?

Single variable: citizen-regime training data volume (1x canonical vs 3x).
Decisive reading: if citizen heldout loss drops materially with 3x data,
the deficit is representational and data-repairable -> decision-level test
warranted. If it plateaus, the gap is noise floor or capacity -> different
repair (uncertainty-aware planning / architecture)."""
import sys, json, time
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)

def main():
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    from training.wm_pretrain import collect_pairs, drop_reset_transients
    from scripts.reset_transient_experiment import build_core
    from scripts.per_regime_fit import heldout_loss
    from training.ranker_pretrain import pretrain_ranker
    t0 = time.time()
    obsf = lambda env: env.obs_features()
    cfg_cit = EconomyConfig(citizen_population=64, horizon_months=24)
    # shared held-out citizen eval set
    val = drop_reset_transients(collect_pairs(8, seed=99, horizon=24, cfg=cfg_cit,
                                              explore_frac=0.5, obs_fn=obsf))[:400]
    # base mixed data (canonical-ish backbone, same for both arms)
    base = drop_reset_transients(
        wm.collect_pairs_mixed(12, seed=11, horizon=24, explore_frac=0.8, obs_fn=obsf))
    cit1x = drop_reset_transients(collect_pairs(10, seed=101, horizon=24, cfg=cfg_cit,
                                                explore_frac=0.8, obs_fn=obsf))
    cit_extra = []
    for s in (102, 103, 104, 105, 106, 107):
        cit_extra += drop_reset_transients(collect_pairs(10, seed=s, horizon=24, cfg=cfg_cit,
                                                         explore_frac=0.8, obs_fn=obsf))
    print(f"base {len(base)} cit1x {len(cit1x)} extra {len(cit_extra)}", flush=True)
    rows = {}
    for label, data in (("canonical_1x", base + cit1x),
                        ("citizen_3x", base + cit1x + cit_extra + cit_extra[:len(cit1x)*2])):
        torch.manual_seed(700)
        core = build_core()
        core.observe_many(data)
        core.consolidate(wm_epochs=60)
        hl = heldout_loss(core, val)
        rows[label] = {"citizen_heldout_loss": round(hl, 6), "n_train": len(data)}
        print(f"{label}: citizen heldout {hl:.6f} (train n={len(data)})", flush=True)
    verdict = ("data-scaling-helps" if rows["citizen_3x"]["citizen_heldout_loss"]
               < rows["canonical_1x"]["citizen_heldout_loss"] * 0.9
               else "plateau-noise-floor-or-capacity")
    out = {"evidence_label": "[MEASURED] citizen-regime fit scaling, fit-level only",
           "rows": rows, "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/citizen_data_scaling_v1.json", "w"), indent=1)
    print(f"VERDICT: {verdict}", flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
