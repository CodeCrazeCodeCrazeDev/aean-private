"""IBR-1 X6: bounded data-scaling learning curves for forecast quality.

Does more transition data improve the neural world model's held-out
forecast quality, or is performance plateaued at current scale? Answers
H5 (data insufficiency) for the forecasting layer at fixed architecture
and training budget-per-scale.

Design controls (frozen in 03_FROZEN_EXPERIMENT_PROTOCOL.json):
  - identical architecture (aean_tiny) and epochs at every scale point
  - identical held-out test transitions for every scale point
  - identical collection seeds per scale; shifted_both never in training
  - persistence and ridge references on identical histories — the neural
    curve only counts if it crosses the trivial references
  - primary metric: mean per-field top-1 bin miss rate (lower better)

    PYTHONPATH=. python scripts/ibr_data_scaling.py --out data/ibr_x6_scaling.json
"""
import argparse
import json
import time

import numpy as np
import torch

from aean import AEANModel, aean_tiny
from belief import featurize, RidgeTransition
from env.economy import EconomyConfig
from training.wm_pretrain import collect_pairs, pretrain_wm

CONFIGS = [EconomyConfig(), EconomyConfig(tom_competitors=2),
           EconomyConfig(citizen_population=64)]


def neural_miss(model, pairs, batch=64):
    """Identical comparison to scripts/forecast_baselines.neural_predict —
    wm_logits argmax indices align with the de-offset bin indices that
    featurize() returns as Y."""
    from env.economy import with_action
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out.append(model(inp)["wm_logits"].argmax(-1).numpy())
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scales", default="10,20,40")
    ap.add_argument("--test-episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--out", default="data/ibr_x6_scaling.json")
    args = ap.parse_args()
    torch.set_num_threads(1)

    scales = [int(s) for s in args.scales.split(",")]

    # Identical held-out test set for every arm — mixed regimes, one
    # collection seed, never used in any training scale.
    test = []
    for i, cfg in enumerate(CONFIGS):
        test += collect_pairs(args.test_episodes // 3 + 1, seed=9000 + i,
                              horizon=args.horizon, cfg=cfg)
    Xte, cur, Yte = featurize(test)
    ridge_ref = {}
    results = {"run_config": vars(args), "test_transitions": len(test),
               "scales": []}

    for scale in scales:
        t0 = time.time()
        torch.manual_seed(0)
        train = []
        for i, cfg in enumerate(CONFIGS):
            train += collect_pairs(scale // 3 + 1, seed=i * 1000,
                                   horizon=args.horizon, cfg=cfg)
        model = AEANModel(aean_tiny())
        res = pretrain_wm(model, train, epochs=args.epochs)
        model.eval()

        pred = neural_miss(model, test)
        neural = (pred != Yte).mean(0)
        ridge = RidgeTransition.fit(train)
        from scripts.forecast_baselines import ridge_predict
        rid = (ridge_predict(ridge.W, Xte) != Yte).mean(0)
        pers = (cur != Yte).mean(0)
        row = {
            "train_episodes": scale,
            "train_transitions": len(train),
            "wm_loss_final": res["wm_loss_history"][-1],
            "mean_miss": {"neural": float(neural.mean()),
                          "ridge": float(rid.mean()),
                          "persistence": float(pers.mean())},
            "train_seconds": round(time.time() - t0, 1),
        }
        results["scales"].append(row)
        print(f"scale {scale}: neural {row['mean_miss']['neural']:.3f} "
              f"ridge {row['mean_miss']['ridge']:.3f} "
              f"persist {row['mean_miss']['persistence']:.3f} "
              f"({row['train_seconds']}s)", flush=True)

    with open(args.out, "w") as f:
        json.dump(results, f, indent=1)
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
