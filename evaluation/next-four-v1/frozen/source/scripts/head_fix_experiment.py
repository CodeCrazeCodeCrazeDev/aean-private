"""Cheapest forecast fix test: the probe audit showed a ridge readout
from the model's own hidden state beats the trained wm head (0.22-0.29
vs 0.30-0.46 miss). Two minimal-cost fixes, measured against the same
held-out baselines:

  warmstart -- fit the closed-form ridge probe on hidden states, copy
               its weights into wm_head (no gradient training at all)
  head_retrain -- freeze the backbone, retrain ONLY wm_head on cached
               hidden states (k epochs of linear CE -- seconds, not a
               model retrain)

Same protocol as forecast_baselines.py: mixed-regime train pairs
(seeds 0,1000,2000), held-out seed 9000 per config.

    PYTHONPATH=. python scripts/head_fix_experiment.py \
        --ckpt data/bakeoff_ckpt_19f.pt --out data/head_fix.json
"""
import argparse
import json

import numpy as np
import torch
import torch.nn.functional as Fn

from aean import AEANModel, aean_tiny
from aean.repr_align import probe_predict
from belief import featurize
from env.economy import (BINS_PER_FIELD, EconomyConfig, N_STATE_FIELDS,
                         with_action)
from training.wm_pretrain import collect_pairs

CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64),
           "both": EconomyConfig(tom_competitors=2,
                                 citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD


def hidden(model, pairs, batch=64):
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            H.append(model.backbone(inp)[:, -1])
    return torch.cat(H)


def neural_miss(model, pairs, batch=64):
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out.append(model(inp)["wm_logits"].argmax(-1).numpy())
    return np.concatenate(out)


def warmstart_head(model, Htr, Ytr, lam=1.0):
    """Closed-form ridge probe -> wm_head weights. The probe solves
    argmax_b x @ W_f[:,b]; wm_head computes logits = last @ W.T + b,
    so head.weight[f*B+b] = W_f[:d,b] and head.bias[f*B+b] = W_f[d,b]."""
    Xb = torch.cat([Htr, torch.ones(len(Htr), 1)], 1).double()
    Yt = torch.as_tensor(Ytr, dtype=torch.long)
    A = Xb.T @ Xb + lam * torch.eye(Xb.shape[1], dtype=torch.float64)
    pinv = torch.linalg.solve(A, Xb.T)
    with torch.no_grad():
        for f in range(F):
            W = pinv @ Fn.one_hot(Yt[:, f], B).double()      # (d+1,B)
            model.wm_head.weight[f * B:(f + 1) * B] = \
                W[:-1].T.float()
            model.wm_head.bias[f * B:(f + 1) * B] = \
                W[-1].float()


def retrain_head(model, Htr, Ytr, epochs=20, lr=1e-2, batch=256,
                 lam=1e-4, seed=0):
    """Head-only fine-tune on cached hidden states -- the rest of the
    model never sees a gradient."""
    head = model.wm_head
    for p in model.parameters():
        p.requires_grad_(False)
    for p in head.parameters():
        p.requires_grad_(True)
    opt = torch.optim.AdamW(head.parameters(), lr=lr,
                            weight_decay=lam)
    tgt = torch.as_tensor(Ytr, dtype=torch.long)
    g = torch.Generator().manual_seed(seed)
    n = len(Htr)
    for _ in range(epochs):
        perm = torch.randperm(n, generator=g)
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            logits = head(Htr[idx]).view(-1, F, B)
            loss = Fn.cross_entropy(logits.transpose(1, 2), tgt[idx])
            opt.zero_grad(); loss.backward(); opt.step()
    for p in model.parameters():
        p.requires_grad_(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--train-episodes", type=int, default=30)
    ap.add_argument("--test-episodes", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--head-epochs", type=int, default=20)
    ap.add_argument("--out", default="data/head_fix.json")
    args = ap.parse_args()

    def load():
        m = AEANModel(aean_tiny())
        m.load_state_dict(
            torch.load(args.ckpt, weights_only=True)["state"])
        return m.eval()

    model = load()
    tr = []
    for i, c in enumerate(list(CONFIGS.values())[:3]):
        tr += collect_pairs(args.train_episodes // 3, seed=i * 1000,
                            horizon=args.horizon, cfg=c)
    Htr = hidden(model, tr)
    _, _, Ytr = featurize(tr)
    print(f"train: {len(tr)} pairs, hidden {tuple(Htr.shape)}")

    # arm 2: head-only retrain (on a fresh copy of the checkpoint)
    model_re = load()
    retrain_head(model_re, Htr, Ytr, epochs=args.head_epochs)
    # arm 1: closed-form warm-start into a third copy
    model_ws = load()
    warmstart_head(model_ws, Htr, Ytr)

    report = {"ckpt": args.ckpt, "n_train": len(tr),
              "head_epochs": args.head_epochs,
              "basis": "simulated", "ground_truth": False,
              "configs": {}}
    for name, cfg in CONFIGS.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        _, cur, Yte = featurize(te)
        Hte = hidden(model, te)
        r = {
            "persist": float((cur != Yte).mean()),
            "neural": float((neural_miss(model, te) != Yte).mean()),
            "head_retrain":
                float((neural_miss(model_re, te) != Yte).mean()),
            "warmstart":
                float((neural_miss(model_ws, te) != Yte).mean()),
            "probe": float((probe_predict(Htr, Ytr, Hte)
                            != Yte).mean()),
        }
        report["configs"][name] = r
        print(f"=== {name} ({len(te)} pairs) ===")
        print("   " + "  ".join(f"{k}={v:.3f}" for k, v in r.items()))

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
