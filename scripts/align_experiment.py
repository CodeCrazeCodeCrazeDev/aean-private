"""Preregistered PRH experiment: does a differentiable CKA alignment loss
move the world model's representation toward the belief-state geometry --
and does that change forecast accuracy?

Paired protocol: identical model init (same seed before construction),
identical data order (pretrain_wm seeds its shuffle rng internally),
identical pairs -- ONLY align_weight differs between arms.

Measured on held-out transitions (seed 9000, same as forecast_baselines):
  * 1-step top-1 bin miss per model vs persistence
  * hidden~ridge CKA / mutual-kNN per arm
  * ridge probe from hidden -> next bins (the information test CKA
    cannot give)
  * cross-arm decision-state alignment

    PYTHONPATH=. python scripts/align_experiment.py \
        --episodes 36 --epochs 3 --aux cka --align-weight 0.5 \
        --out data/align_experiment.json

    PYTHONPATH=. python scripts/align_experiment.py \
        --aux jepa --jepa-weight 0.5 --jepa-mode channel \
        --sigreg-weight 0.05 --out data/jepa_experiment.json
"""
import argparse
import json

import numpy as np
import torch

from aean import AEANModel, aean_tiny
from aean.repr_align import (linear_cka, mutual_knn, probe_field_accuracy)
from belief import featurize
from env.economy import (BINS_PER_FIELD, EconomyConfig, N_STATE_FIELDS,
                         with_action)
from training.wm_pretrain import (collect_pairs, collect_pairs_mixed,
                                  pretrain_wm)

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
            H.append(model.backbone(inp)[:, -1].numpy())
    return np.concatenate(H)


def state_channel_states(model, pairs, batch=64):
    """Pooled state-token output when the typed state path is fed the
    same obs -- the second 'view' of the channel JEPA."""
    offs = np.arange(F) * B
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            st = torch.cat([
                ((c[0] - torch.tensor(offs)).float() / B
                 ).unsqueeze(1) for c in ch])
            H.append(model.backbone(inp, state=st)[:, -1].numpy())
    return np.concatenate(H)


def neural_predict(model, pairs, batch=64):
    out = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out.append(model(inp)["wm_logits"].argmax(-1).numpy())
    return np.concatenate(out)


def build_model(seed):
    torch.manual_seed(seed)
    return AEANModel(aean_tiny())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=36)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--test-episodes", type=int, default=5)
    ap.add_argument("--aux", default="none",
                    choices=["none", "cka", "jepa"],
                    help="auxiliary representation objective for arm B")
    ap.add_argument("--align-weight", type=float, default=0.5)
    ap.add_argument("--jepa-weight", type=float, default=0.5)
    ap.add_argument("--jepa-mode", default="channel",
                    choices=["channel", "temporal"])
    ap.add_argument("--sigreg-weight", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/align_experiment.json")
    ap.add_argument("--save-ckpt", default="")
    args = ap.parse_args()

    train = collect_pairs_mixed(args.episodes, seed=args.seed,
                                horizon=args.horizon)
    print(f"train: {len(train)} mixed pairs")

    base = build_model(args.seed)
    h_base = pretrain_wm(base, train, epochs=args.epochs)
    torch.save({"state": base.state_dict()}, args.out + ".base.pt")

    aux_kw = {"align_weight": args.align_weight} if args.aux == "cka" \
        else {"jepa_weight": args.jepa_weight,
              "jepa_mode": args.jepa_mode,
              "sigreg_weight": args.sigreg_weight} if args.aux == "jepa" \
        else {}
    align = build_model(args.seed)
    h_align = pretrain_wm(align, train, epochs=args.epochs, **aux_kw)
    if args.save_ckpt:
        torch.save({"state": align.state_dict(),
                    "align_weight": args.align_weight}, args.save_ckpt)

    # probe-train features per arm (probe is fit where it will read from)
    Htr_b, Htr_a = hidden(base, train), hidden(align, train)
    Xr_tr, _, nxt_tr = featurize(train)

    report = {"episodes": args.episodes, "epochs": args.epochs,
              "aux": args.aux, "aux_kwargs": aux_kw, "seed": args.seed,
              "n_train": len(train),
              "basis": "simulated", "ground_truth": False,
              "train": {"base_wm_loss": h_base["wm_loss_history"][-1],
                        "align_wm_loss": h_align["wm_loss_history"][-1],
                        "align_loss": h_align["align_loss_history"],
                        "jepa_loss": h_align["jepa_loss_history"]},
              "configs": {}}

    for name, cfg in CONFIGS.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        Xr, cur, nxt = featurize(te)
        Hb, Ha = hidden(base, te), hidden(align, te)
        miss_b = (neural_predict(base, te) != nxt).mean(0).mean()
        miss_a = (neural_predict(align, te) != nxt).mean(0).mean()
        r = {
            "n_pairs": len(te),
            "miss": {"persist": float((cur != nxt).mean()),
                     "base": float(miss_b),
                     "align": float(miss_a)},
            "align_to_ridge": {
                "base": {"cka": round(linear_cka(Hb, Xr), 4),
                         "mknn": round(mutual_knn(Hb, Xr, 10), 4)},
                "align": {"cka": round(linear_cka(Ha, Xr), 4),
                          "mknn": round(mutual_knn(Ha, Xr, 10), 4)}},
            "probe_acc": {
                "from_base": round(float(probe_field_accuracy(
                    Htr_b, nxt_tr, Hb, nxt).mean()), 4),
                "from_align": round(float(probe_field_accuracy(
                    Htr_a, nxt_tr, Ha, nxt).mean()), 4),
                "from_ridge": round(float(probe_field_accuracy(
                    Xr_tr, nxt_tr, Xr, nxt).mean()), 4)},
            "cross_arm": {"cka": round(linear_cka(Hb, Ha), 4),
                          "mknn": round(mutual_knn(Hb, Ha, 10), 4)},
            "state_channel_cka": {
                "base": round(linear_cka(
                    state_channel_states(base, te), Hb), 4),
                "aux": round(linear_cka(
                    state_channel_states(align, te), Ha), 4)},
        }
        report["configs"][name] = r
        print(f"=== {name} ({r['n_pairs']} pairs) ===")
        print(f"  miss: persist={r['miss']['persist']:.3f} "
              f"base={r['miss']['base']:.3f} "
              f"align={r['miss']['align']:.3f}")
        print(f"  cka~ridge: base={r['align_to_ridge']['base']['cka']:.3f} "
              f"align={r['align_to_ridge']['align']['cka']:.3f}   "
              f"probe: base={r['probe_acc']['from_base']:.3f} "
              f"align={r['probe_acc']['from_align']:.3f} "
              f"ridge={r['probe_acc']['from_ridge']:.3f}")
        print(f"  cross-arm: cka={r['cross_arm']['cka']:.3f}  "
              f"state-channel cka: base="
              f"{r['state_channel_cka']['base']:.3f} aux="
              f"{r['state_channel_cka']['aux']:.3f}")

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
