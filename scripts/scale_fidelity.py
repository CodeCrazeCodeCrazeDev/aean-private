"""Scale-fidelity curve: does imagined-world action ranking improve with
capacity? The single most decision-relevant measurement in the repo.

Trains the world model at several sizes on the SAME shared pair corpus
and reports horizon-1 Spearman (imagined vs true-env action ranking)
per size. If rho is flat in params, the bottleneck is data/objective,
not scale -- and scaling alone won't buy judgment. If it climbs, the
3B bet is justified.

CPU-feasible: tiny (~2.1M) and mid (~10M) with short pretraining.
"""

import json
import random

import torch

from aean import AEANModel, aean_tiny, aean_mid, param_count
from training.wm_pretrain import (collect_pairs, collect_segments,
                                  pretrain_wm, measure_fidelity)
from env.economy import EconomyEnv, EconomyConfig


def run_size(cfg_fn, pairs, segs, episodes_note: str = ""):
    torch.manual_seed(0)
    model = AEANModel(cfg_fn())
    n_params = param_count(model)
    res = pretrain_wm(model, pairs, epochs=2, batch=64, segments=segs)
    env = EconomyEnv(EconomyConfig(horizon_months=36, seed=99))
    fid = measure_fidelity(model, env, n_states=6, horizon=6)
    return {"params": n_params,
            "params_M": round(n_params / 1e6, 1),
            "wm_loss_final": round(res["wm_loss_history"][-1], 3),
            "unrolled_2step": (round(res["unrolled_2step_loss"], 3)
                               if res["unrolled_2step_loss"] else None),
            "one_step_cash_acc": fid["one_step_cash_bin_acc"],
            "spearman_h1_fields": round(fid["mean_spearman_fields"], 3),
            "spearman_h1_value": round(fid["mean_spearman_value"], 3)}


if __name__ == "__main__":
    print("collecting shared supervision corpus (same data for all sizes)")
    pairs = collect_pairs(n_episodes=40, seed=0)
    segs = collect_segments(n_episodes=40, seed=0)
    print(f"{len(pairs)} pairs, {len(segs)} episodes")
    curve = []
    for name, fn in [("tiny", aean_tiny), ("mid", aean_mid)]:
        r = run_size(fn, pairs, segs)
        r["config"] = name
        curve.append(r)
        print(json.dumps(r))
    print(json.dumps({"curve": curve,
                      "note": "rho vs params; same corpus for all sizes"},
                     indent=2))
