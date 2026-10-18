"""Does the neural world model beat trivial forecasters on the SAME
observation histories?  Isolates forecast quality from control.

Baselines per field (top-1 bin miss rate, lower is better):
  persistence : next_bin = current_bin
  ridge       : per-field multinomial-ish via ridge on one-hot(obs,action)
                -> argmax over bins (closed form, no torch training)
  neural      : trained AEAN world model checkpoint

    PYTHONPATH=. python scripts/forecast_baselines.py --ckpt data/bakeoff_ckpt_19f.pt
"""
import argparse
import numpy as np
import torch

from aean import AEANModel, aean_tiny
from env.economy import (EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD,
                         with_action)
from training.wm_pretrain import collect_pairs

FIELDS = ["cash", "quality", "team", "team_q", "reput", "tech_debt",
          "revenue", "burn", "churn", "month", "price", "equity",
          "customers", "regime", "comp_px", "share",
          "sub_frac", "sub_sat", "at_risk"]
CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD
fid = np.arange(F) * B


def featurize(pairs):
    X, Y, cur = [], [], []
    for obs, a, p, r, d, nxt in pairs:
        ob = obs[0].numpy() - fid                       # bins (F,)
        oh = np.zeros(F * B + 11 + 4)
        oh[np.arange(F) * B + ob] = 1.0
        oh[F * B + a] = 1.0
        oh[F * B + 11:] = p[:4]
        X.append(oh); cur.append(ob); Y.append(nxt[0].numpy() - fid)
    return np.array(X), np.array(cur), np.array(Y)


def ridge_fit(X, Y, lam=1.0):
    # one ridge regressor per (field, bin) -> score matrix, argmax bin
    Xb = np.hstack([X, np.ones((len(X), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    W = []
    for f in range(F):
        T = np.eye(B)[Y[:, f]]                          # one-hot targets
        W.append(np.linalg.solve(A, Xb.T @ T))          # (D+1, B)
    return W


def ridge_predict(W, X):
    Xb = np.hstack([X, np.ones((len(X), 1))])
    return np.stack([(Xb @ W[f]).argmax(1) for f in range(F)], 1)


def neural_predict(model, pairs):
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), 64):
            ch = pairs[i:i + 64]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out.append(model(inp)["wm_logits"].argmax(-1).numpy())
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--train-episodes", type=int, default=30)
    ap.add_argument("--test-episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=20)
    args = ap.parse_args()

    model = AEANModel(aean_tiny())
    model.load_state_dict(torch.load(args.ckpt, weights_only=False)["state"])
    model.eval()

    # ridge trains on the SAME mixed distribution the neural model saw
    # (seeds 0.. per config, combined condition held out), tests on a
    # held-out collection seed -- identical histories for every method
    tr = []
    for i, c in enumerate(CONFIGS.values()):
        tr += collect_pairs(args.train_episodes // 3, seed=i * 1000,
                            horizon=args.horizon, cfg=c)
    Xtr, _, Ytr = featurize(tr)
    W = ridge_fit(Xtr, Ytr)
    print(f"ridge trained on {len(tr)} transitions (mixed)\n")

    for name, cfg in {**CONFIGS,
                      "both": EconomyConfig(tom_competitors=2,
                                            citizen_population=64)}.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        Xte, cur, Yte = featurize(te)
        miss = {
            "persist": (cur != Yte).mean(0),
            "ridge": (ridge_predict(W, Xte) != Yte).mean(0),
            "neural": (neural_predict(model, te) != Yte).mean(0),
        }
        print(f"=== {name}: {len(te)} held-out transitions ===")
        print(f"{'field':<10}{'persist':>9}{'ridge':>9}{'neural':>9}")
        for f in range(F):
            best = min(miss, key=lambda k: miss[k][f])
            print(f"{FIELDS[f]:<10}{miss['persist'][f]:>9.3f}"
                  f"{miss['ridge'][f]:>9.3f}{miss['neural'][f]:>9.3f}"
                  f"   <- {best}")
        print(f"{'MEAN':<10}{miss['persist'].mean():>9.3f}"
              f"{miss['ridge'].mean():>9.3f}{miss['neural'].mean():>9.3f}\n")


if __name__ == "__main__":
    main()
