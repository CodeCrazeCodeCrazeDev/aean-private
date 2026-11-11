"""Cross-channel consistency gate probe.

After JEPA-channel training, the decision state and the pooled
typed-state embedding are two converged views of the SAME underlying
state (arXiv:2610.39302's good views). Their agreement score --
cosine(predictor(decision_state), state_channel_embedding) -- is a
cheap input-familiarity check.

Important honesty note: both channels derive from the same obs, so a
corrupted token stream corrupts both views -- this gate cannot detect
corruption of a single channel. What it CAN flag are states whose
configuration is off the learned view-manifold: impossible field
combinations, extreme values, shifted regimes -- i.e. OOD input, not
tampered input.

Protocol: train a jepa-channel model on mixed regimes, then score
held-out states under clean and off-manifold conditions. A gate would
flag scores below a clean-data quantile.

    PYTHONPATH=. python scripts/channel_gate_probe.py \
        --episodes 24 --epochs 3 --out data/channel_gate.json
"""
import argparse
import json
import random

import numpy as np
import torch
import torch.nn.functional as Fn

from aean import AEANModel, aean_tiny
from aean.jepa import state_channel_embedding
from env.economy import (BINS_PER_FIELD, EconomyConfig, N_STATE_FIELDS,
                         with_action)
from training.wm_pretrain import collect_pairs, collect_pairs_mixed, \
    pretrain_wm

CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD
_OFFS = torch.arange(F) * B


def scores(model, predictor, pairs, obs_fn=None, batch=64):
    """cosine(pred(h_tok), h_state) per pair."""
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            obs_list = [obs_fn(c[0]) if obs_fn else c[0] for c in ch]
            obs = torch.stack(obs_list)                     # (B,1,F)
            inp = torch.cat([with_action(o, c[1], c[2])
                             for o, c in zip(obs_list, ch)])
            h = model.backbone(inp)[:, -1]
            t = state_channel_embedding(model, obs, _OFFS, B)
            out.append(Fn.cosine_similarity(
                predictor(h), t, dim=-1).numpy())
    return np.concatenate(out)


def make_corruptor(kind, seed=0):
    rng = random.Random(seed)

    def fn(obs):
        o = obs.clone()
        if kind == "bin_flip":
            f_ = rng.randrange(F)
            o[0, f_] = f_ * B + rng.randrange(B)
        elif kind == "field_zero":
            o[0, rng.randrange(F)] = rng.randrange(F) * B
        elif kind == "scramble3":
            for f_ in rng.sample(range(F), 3):
                o[0, f_] = f_ * B + rng.randrange(B)
        elif kind == "extreme":
            for f_ in range(F):
                o[0, f_] = f_ * B + (B - 1)
        return o
    return fn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--test-episodes", type=int, default=4)
    ap.add_argument("--jepa-weight", type=float, default=0.5)
    ap.add_argument("--sigreg-weight", type=float, default=0.05)
    ap.add_argument("--quantile", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/channel_gate.json")
    args = ap.parse_args()

    train = collect_pairs_mixed(args.episodes, seed=args.seed,
                                horizon=args.horizon)
    torch.manual_seed(args.seed)
    model = AEANModel(aean_tiny())
    hist = pretrain_wm(model, train, epochs=args.epochs,
                       jepa_weight=args.jepa_weight,
                       jepa_mode="channel",
                       sigreg_weight=args.sigreg_weight)
    model.eval()
    pred = hist["jepa_predictor"]
    print(f"trained: {len(train)} pairs, "
          f"jepa loss {hist['jepa_loss_history']}")

    conditions = ["clean", "bin_flip", "field_zero", "scramble3",
                  "extreme"]
    report = {"episodes": args.episodes, "epochs": args.epochs,
              "jepa_weight": args.jepa_weight,
              "quantile": args.quantile, "basis": "simulated",
              "ground_truth": False, "configs": {}}
    for name, cfg in CONFIGS.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        raw = {}
        for cond in conditions:
            fn = make_corruptor(cond, seed=7) if cond != "clean" else None
            raw[cond] = scores(model, pred, te, obs_fn=fn)
        thr = round(float(np.quantile(raw["clean"], args.quantile)), 4)
        res = {"flag_threshold": thr}
        for cond, s in raw.items():
            res[cond] = {"mean": round(float(s.mean()), 4),
                         "p05": round(float(np.quantile(s, 0.05)), 4),
                         "flag_rate": round(float((s < thr).mean()), 4)}
        report["configs"][name] = res
        print(f"=== {name} ({len(te)} pairs, thr={thr:.3f}) ===")
        for cond in conditions:
            r = res[cond]
            print(f"  {cond:<11} mean={r['mean']:.3f} "
                  f"flag_rate={r['flag_rate']:.3f}")

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
