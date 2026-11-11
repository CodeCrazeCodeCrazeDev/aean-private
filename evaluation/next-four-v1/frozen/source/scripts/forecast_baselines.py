"""Does the neural world model beat trivial forecasters on the SAME
observation histories?  Isolates forecast quality from control.

Baselines per field (top-1 bin miss rate, lower is better):
  persistence : next_bin = current_bin
  ridge       : per-field multinomial-ish via ridge on one-hot(obs,action)
                -> argmax over bins (closed form, no torch training)
  neural      : trained AEAN world model checkpoint
  probe       : ridge readout FROM the model's own hidden state
                (fit on the same train pairs) -- the PRH audit's
                complementary test: how much transition structure the
                representation linearly contains vs what the trained
                head actually uses

    PYTHONPATH=. python scripts/forecast_baselines.py --ckpt data/bakeoff_ckpt_19f.pt
"""
import argparse
import numpy as np
import torch

from aean import AEANModel, aean_tiny
from aean.repr_align import probe_predict
from env.economy import (EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD,
                         with_action)
from belief import featurize, RidgeTransition
from training.wm_pretrain import collect_pairs

FIELDS = ["cash", "quality", "team", "team_q", "reput", "tech_debt",
          "revenue", "burn", "churn", "month", "price", "equity",
          "customers", "regime", "comp_px", "share",
          "sub_frac", "sub_sat", "at_risk"]
CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD


def ridge_predict(W, X):
    Xb = np.hstack([X, np.ones((len(X), 1))])
    return np.stack([(Xb @ W[f]).argmax(1) for f in range(F)], 1)


def hidden_states(model, pairs, batch=64):
    """Backbone decision-state (last position) per pair -- the input a
    probe reads from, same states the wm head was trained on."""
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            H.append(model.backbone(inp)[:, -1].numpy())
    return np.concatenate(H)


def neural_predict(model, pairs, contrast=None):
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), 64):
            ch = pairs[i:i + 64]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out.append(model(inp, contrast=contrast)
                       ["wm_logits"].argmax(-1).numpy())
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--train-episodes", type=int, default=30)
    ap.add_argument("--test-episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--contrast", default="",
                    help="depth-contrastive decode 'layer,alpha' "
                         "(LoopCD-style): wm logits = logsoftmax(final)"
                         " - alpha*logsoftmax(layer)")
    args = ap.parse_args()
    contrast = (tuple(float(x) for x in args.contrast.split(","))
                if args.contrast else None)
    if contrast:
        contrast = (int(contrast[0]), contrast[1])

    model = AEANModel(aean_tiny())
    model.load_state_dict(torch.load(args.ckpt, weights_only=True)["state"])
    model.eval()

    # ridge trains on the SAME mixed distribution the neural model saw
    # (seeds 0.. per config, combined condition held out), tests on a
    # held-out collection seed -- identical histories for every method
    tr = []
    for i, c in enumerate(CONFIGS.values()):
        tr += collect_pairs(args.train_episodes // 3, seed=i * 1000,
                            horizon=args.horizon, cfg=c)
    ridge = RidgeTransition.fit(tr)
    Xtr, _, Ytr = featurize(tr)
    W = ridge.W
    print(f"ridge trained on {len(tr)} transitions (mixed)")
    Htr = hidden_states(model, tr)
    print(f"hidden states extracted: {Htr.shape}\n")

    for name, cfg in {**CONFIGS,
                      "both": EconomyConfig(tom_competitors=2,
                                            citizen_population=64)}.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        Xte, cur, Yte = featurize(te)
        Hte = hidden_states(model, te)
        miss = {
            "persist": (cur != Yte).mean(0),
            "ridge": (ridge_predict(W, Xte) != Yte).mean(0),
            "neural": (neural_predict(model, te, contrast)
                       != Yte).mean(0),
            "probe": (probe_predict(Htr, Ytr, Hte) != Yte).mean(0),
        }
        print(f"=== {name}: {len(te)} held-out transitions ===")
        print(f"{'field':<10}{'persist':>9}{'ridge':>9}{'neural':>9}"
              f"{'probe':>9}")
        for f in range(F):
            best = min(miss, key=lambda k: miss[k][f])
            print(f"{FIELDS[f]:<10}{miss['persist'][f]:>9.3f}"
                  f"{miss['ridge'][f]:>9.3f}{miss['neural'][f]:>9.3f}"
                  f"{miss['probe'][f]:>9.3f}   <- {best}")
        print(f"{'MEAN':<10}{miss['persist'].mean():>9.3f}"
              f"{miss['ridge'].mean():>9.3f}{miss['neural'].mean():>9.3f}"
              f"{miss['probe'].mean():>9.3f}\n")


if __name__ == "__main__":
    main()
