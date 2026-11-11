"""Platonic Representation Hypothesis audit: where does the learned
world model's representation converge with (or diverge from) the other
representations of the same underlying state in this repo?

Same held-out transitions for every comparison (seed 9000, as in
forecast_baselines.py).  Measurements, per economy config:

  hidden_vs_ridge    mutual-kNN curve + linear CKA between the backbone
                     decision state h(s,a) and the closed-form ridge
                     featurization -- does the net encode the structure
                     the trivial forecaster exploits?
  per_field          CKA(h, one-hot of CURRENT bin) and CKA(h, one-hot of
                     NEXT bin) per field -- which fields' transition
                     structure is represented at all
  layer_convergence  CKA(block_i last position, final last position) --
                     earliest layer whose representation has converged
  ensemble           pairwise CKA between head-induced logit spaces --
                     the 'shared backbone is not independent evidence'
                     caveat, measured
  state_channel      alignment between the token-path decision state and
                     the pooled typed-state-encoder token -- do the two
                     input channels of the same state converge?
  stitch             Procrustes + ridge-map residuals between the two
                     spaces -- how much of each is expressible in the
                     other

    PYTHONPATH=. python scripts/repr_alignment.py \
        --ckpt data/bakeoff_ckpt_19f.pt --out data/repr_alignment.json
"""
import argparse
import json

import numpy as np
import torch

from aean import AEANModel, aean_tiny
from aean.repr_align import (knn_preserve_curve, linear_cka,
                             linear_stitch_residual, mutual_knn,
                             orthogonal_procrustes,
                             pair_free_stitch_residual,
                             probe_field_accuracy)
from belief import featurize
from env.economy import (BINS_PER_FIELD, EconomyConfig, N_STATE_FIELDS,
                         with_action)
from training.wm_pretrain import collect_pairs

FIELDS = ["cash", "quality", "team", "team_q", "reput", "tech_debt",
          "revenue", "burn", "churn", "month", "price", "equity",
          "customers", "regime", "comp_px", "share",
          "sub_frac", "sub_sat", "at_risk"]
CONFIGS = {"aggregate": EconomyConfig(),
           "tom": EconomyConfig(tom_competitors=2),
           "citizens": EconomyConfig(citizen_population=64),
           "both": EconomyConfig(tom_competitors=2,
                                 citizen_population=64)}
F, B = N_STATE_FIELDS, BINS_PER_FIELD


def hidden_states(model, pairs, batch=64):
    """(N,d) backbone last-position states + per-block last-position
    states for the same inputs the wm head reads."""
    H, prevs = [], None
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            out, prev = model.backbone(inp, return_prev=True)
            H.append(out[:, -1].numpy())
            if prevs is None:
                prevs = [[] for _ in prev]
            for j, p in enumerate(prev):
                prevs[j].append(p[:, -1].numpy())
    return np.concatenate(H), [np.concatenate(p) for p in prevs]


def state_channel_states(model, pairs, batch=64):
    """Pooled typed-state-token output for the same (obs,a,p) inputs --
    the state token is appended after the action suffix, so its position
    IS the last position when state is supplied."""
    offs = np.arange(F) * B
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            st = torch.cat([
                ((c[0] - torch.tensor(offs)).float() / B
                 ).unsqueeze(1) for c in ch])          # (B,1,F) in [0,1)
            H.append(model.backbone(inp, state=st)[:, -1].numpy())
    return np.concatenate(H)


def ensemble_spaces(model, pairs, batch=64):
    """Per-head logit matrices (N, F*B) -- each head maps the shared
    decision state into its own output representation."""
    H, _ = hidden_states(model, pairs, batch)
    ht = torch.from_numpy(H).float()
    heads = [model.wm_head, *model.wm_ensemble_heads]
    with torch.no_grad():
        return [h(ht).numpy() for h in heads]


def pairwise_cka(spaces):
    n = len(spaces)
    return {(i, j): linear_cka(spaces[i], spaces[j])
            for i in range(n) for j in range(i + 1, n)}


def onehot(bins):
    m = np.zeros((len(bins), B))
    m[np.arange(len(bins)), bins] = 1.0
    return m


def audit_config(model, name, cfg, episodes, horizon, k,
                 probe_train=None, model_b=None):
    pairs = collect_pairs(episodes, seed=9000, horizon=horizon, cfg=cfg)
    Xr, cur, nxt = featurize(pairs)
    H, prevs = hidden_states(model, pairs)
    Hs = state_channel_states(model, pairs)

    per_field = []
    for f in range(F):
        per_field.append({
            "field": FIELDS[f],
            "cka_current_bin": round(linear_cka(H, onehot(cur[:, f])), 4),
            "cka_next_bin": round(linear_cka(H, onehot(nxt[:, f])), 4),
            # a field with ~1 distinct bin in the sample has no structure
            # to align -- CKA ~0 then means degenerate, not unrepresented
            "n_unique_current": int(len(set(cur[:, f].tolist()))),
            "n_unique_next": int(len(set(nxt[:, f].tolist()))),
        })

    heads = ensemble_spaces(model, pairs)
    pw = pairwise_cka(heads)
    head_knn = [round(mutual_knn(heads[i], heads[j], k), 4)
                for i in range(len(heads)) for j in range(i + 1, len(heads))]

    _, proc_h2r = orthogonal_procrustes(H, Xr)
    _, proc_r2h = orthogonal_procrustes(Xr, H)

    out = {
        "n_pairs": len(pairs),
        "hidden_vs_ridge": {
            "mutual_knn": {str(kk): round(v, 4)
                           for kk, v in knn_preserve_curve(H, Xr).items()},
            "cka": round(linear_cka(H, Xr), 4),
            "procrustes_resid_h_to_ridge": round(proc_h2r, 4),
            "procrustes_resid_ridge_to_h": round(proc_r2h, 4),
            "linear_stitch_resid_ridge_to_h":
                round(linear_stitch_residual(Xr, H), 4),
        },
        "per_field": per_field,
        "layer_convergence": [
            round(linear_cka(p, H), 4) for p in prevs],
        "ensemble": {
            "mean_pairwise_head_cka":
                round(float(np.mean(list(pw.values()))), 4),
            "min_pairwise_head_cka":
                round(min(pw.values()), 4),
            "mean_pairwise_head_mutual_knn":
                round(float(np.mean(head_knn)), 4),
            "n_heads": len(heads),
        },
        "state_channel": {
            "cka_pooled_state_vs_token_state":
                round(linear_cka(Hs, H), 4),
            "mutual_knn": round(mutual_knn(Hs, H, 10), 4),
        },
    }

    if probe_train is not None:
        Htr, Xr_tr, cur_tr, nxt_tr = probe_train
        out["probe"] = {
            # ridge readout from each space -> next-bin accuracy; the
            # complementary test to CKA (information vs geometry)
            "from_hidden_mean_acc":
                round(float(probe_field_accuracy(
                    Htr, nxt_tr, H, nxt).mean()), 4),
            "from_ridge_mean_acc":
                round(float(probe_field_accuracy(
                    Xr_tr, nxt_tr, Xr, nxt).mean()), 4),
            "persistence_mean_acc":
                round(float((cur == nxt).mean()), 4),
            "per_field_hidden": [
                {"field": FIELDS[f],
                 "acc": round(float(a), 4)}
                for f, a in enumerate(probe_field_accuracy(
                    Htr, nxt_tr, H, nxt))],
        }

    if model_b is not None:
        Hb, _ = hidden_states(model_b, pairs)
        out["checkpoint_alignment"] = {
            "cka": round(linear_cka(H, Hb), 4),
            "mutual_knn": round(mutual_knn(H, Hb, k), 4),
            # pair-free map recovery (no sample correspondence used to
            # fit it; evaluated here on the true pairs): compare with
            # the paired Procrustes residual to see what 'no pairs'
            # costs
            "procrustes_resid_paired":
                round(orthogonal_procrustes(H, Hb)[1], 4),
            "stitch_resid_pair_free":
                round(pair_free_stitch_residual(H, Hb), 4),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--episodes", type=int, default=6)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--configs", default="aggregate,tom,citizens,both")
    ap.add_argument("--train-episodes", type=int, default=12,
                    help="mixed-regime episodes to fit ridge probes")
    ap.add_argument("--ckpt-b", default="",
                    help="second checkpoint for cross-checkpoint "
                         "alignment, or 'init' for an untrained model")
    ap.add_argument("--out", default="data/repr_alignment.json")
    args = ap.parse_args()

    model = AEANModel(aean_tiny())
    model.load_state_dict(torch.load(args.ckpt, weights_only=True)["state"])
    model.eval()

    model_b = None
    if args.ckpt_b:
        torch.manual_seed(0)
        model_b = AEANModel(aean_tiny())
        if args.ckpt_b != "init":
            model_b.load_state_dict(
                torch.load(args.ckpt_b, weights_only=True)["state"])
        model_b.eval()

    # probe-train set: same mixed regime protocol as forecast_baselines
    probe_train = None
    if args.train_episodes > 0:
        tr = []
        for i, c in enumerate(list(CONFIGS.values())[:3]):
            tr += collect_pairs(max(1, args.train_episodes // 3),
                                seed=i * 1000, horizon=args.horizon,
                                cfg=c)
        Htr, _ = hidden_states(model, tr)
        Xr_tr, cur_tr, nxt_tr = featurize(tr)
        probe_train = (Htr, Xr_tr, cur_tr, nxt_tr)
        print(f"probe train: {len(tr)} pairs (mixed)")

    report = {"ckpt": args.ckpt, "ckpt_b": args.ckpt_b or None,
              "episodes_per_config": args.episodes,
              "horizon": args.horizon, "metric": "mutual-knn + linear CKA"
              " (Huh et al. 2024 / Kornblith 2019)",
              "basis": "simulated", "ground_truth": False, "configs": {}}
    for name in args.configs.split(","):
        r = audit_config(model, name, CONFIGS[name],
                         args.episodes, args.horizon, args.k,
                         probe_train=probe_train, model_b=model_b)
        report["configs"][name] = r
        hr = r["hidden_vs_ridge"]
        print(f"=== {name} ({r['n_pairs']} pairs) ===")
        print(f"  hidden~ridge  cka={hr['cka']:.3f} "
              f"mknn={hr['mutual_knn']} "
              f"stitch_resid={hr['procrustes_resid_ridge_to_h']:.3f}")
        print(f"  layer->final cka: {r['layer_convergence']}")
        e = r["ensemble"]
        print(f"  ensemble heads ({e['n_heads']}): mean cka="
              f"{e['mean_pairwise_head_cka']:.3f} min="
              f"{e['min_pairwise_head_cka']:.3f} mknn="
              f"{e['mean_pairwise_head_mutual_knn']:.3f}")
        s = r["state_channel"]
        print(f"  state-channel: cka={s['cka_pooled_state_vs_token_state']:.3f}"
              f" mknn={s['mutual_knn']:.3f}")
        worst = sorted(r["per_field"], key=lambda d: d["cka_next_bin"])[:4]
        print(f"  least-represented next fields: "
              + ", ".join(f"{w['field']}={w['cka_next_bin']:.2f}"
                          for w in worst))
        if "probe" in r:
            p = r["probe"]
            print(f"  probe next-bin acc: hidden={p['from_hidden_mean_acc']:.3f}"
                  f" ridge={p['from_ridge_mean_acc']:.3f}"
                  f" persist={p['persistence_mean_acc']:.3f}")
        if "checkpoint_alignment" in r:
            ca = r["checkpoint_alignment"]
            print(f"  vs ckpt_b: cka={ca['cka']:.3f} "
                  f"mknn={ca['mutual_knn']:.3f} "
                  f"stitch paired={ca['procrustes_resid_paired']:.3f} "
                  f"pair-free={ca['stitch_resid_pair_free']:.3f}")
        print()

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
