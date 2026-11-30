"""Calibration measurement for the binned-forecast providers — the metrics
the econ-WM baseline left unmeasured: forecast bias, proper probabilistic
scores (Brier, log-score) and mass-set coverage (prediction-interval
analogue). Same collection protocol and held-out histories as
forecast_baselines.py, so the numbers are directly comparable.

    PYTHONPATH=. python scripts/forecast_calibration.py \
        --ckpt data/bakeoff_ckpt_19f.pt --output data/forecast_calibration_v1.json
"""
import argparse
import json
import time

import numpy as np
import torch

from aean import AEANModel, aean_tiny
from aean.repr_align import _as_np
from belief import featurize, RidgeTransition
from belief.forecast_scoring import summarize_fields
from env.economy import (EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD,
                         with_action)
from scripts.forecast_baselines import (FIELDS, CONFIGS, hidden_states)
from training.wm_pretrain import collect_pairs

F, B = N_STATE_FIELDS, BINS_PER_FIELD


def _softmax(scores: np.ndarray) -> np.ndarray:
    scores = scores - scores.max(-1, keepdims=True)
    e = np.exp(scores)
    return e / e.sum(-1, keepdims=True)


def persist_probs(cur: np.ndarray, n_bins=B) -> tuple:
    """Degenerate provider: all mass on the current bin."""
    cur = np.asarray(cur, dtype=int)
    n, n_fields = cur.shape
    probs = np.zeros((n, n_fields, n_bins))
    probs[np.arange(n)[:, None], np.arange(n_fields)[None, :], cur] = 1.0
    return probs, cur.copy()


def ridge_scores(W, X) -> np.ndarray:
    Xb = np.hstack([X, np.ones((len(X), 1))])
    return np.stack([Xb @ W[f] for f in range(F)], 1)   # (n, F, B)


def ridge_probs(W, X) -> tuple:
    s = ridge_scores(W, X)
    p = _softmax(s)
    return p, p.argmax(-1)


def neural_probs(model, pairs) -> tuple:
    logits = []
    with torch.no_grad():
        for i in range(0, len(pairs), 64):
            ch = pairs[i:i + 64]
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in ch])
            logits.append(model(inp)["wm_logits"].numpy())
    logits = np.concatenate(logits)                     # (n, F, B)
    p = _softmax(logits)
    return p, p.argmax(-1)


def probe_probs(Htr, Ytr, Hte, lam: float = 1.0) -> tuple:
    """Same closed-form ridge readout as probe_predict, but returning the
    per-field score matrix for calibration scoring."""
    Xtr, Xte, Ytr = _as_np(Htr), _as_np(Hte), np.asarray(Ytr, dtype=np.int64)
    Xb = np.hstack([Xtr, np.ones((len(Xtr), 1))])
    Xtb = np.hstack([Xte, np.ones((len(Xte), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    pinv = np.linalg.solve(A, Xb.T)
    scores = np.stack([Xtb @ (pinv @ np.eye(B)[Ytr[:, f]])
                       for f in range(Ytr.shape[1])], 1)
    p = _softmax(scores)
    return p, p.argmax(-1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="data/bakeoff_ckpt_19f.pt")
    ap.add_argument("--train-episodes", type=int, default=30)
    ap.add_argument("--test-episodes", type=int, default=8)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--output", default="data/forecast_calibration_v1.json")
    args = ap.parse_args()
    t0 = time.time()

    model = AEANModel(aean_tiny())
    provenance = {"ckpt": args.ckpt}
    try:
        model.load_state_dict(
            torch.load(args.ckpt, weights_only=True)["state"])
        provenance["source"] = "historical bakeoff checkpoint"
    except (KeyError, FileNotFoundError):
        # The historical bakeoff WM checkpoint is a documented unavailable
        # fixture. Train an equivalent-scale WM on the same collection
        # protocol instead of silently substituting the LM stand-in.
        from training.wm_pretrain import pretrain_wm
        provenance["source"] = ("fresh aean_tiny WM trained for this run "
                                "(historical ckpt unavailable); not the "
                                "historical artifact")
        tr_pre = []
        for i, c in enumerate(CONFIGS.values()):
            tr_pre += collect_pairs(10, seed=i * 1000, horizon=args.horizon,
                                    cfg=c)
        pretrain_wm(model, tr_pre)
        provenance["train_transitions"] = len(tr_pre)
    model.eval()

    tr = []
    for i, c in enumerate(CONFIGS.values()):
        tr += collect_pairs(args.train_episodes // 3, seed=i * 1000,
                            horizon=args.horizon, cfg=c)
    ridge = RidgeTransition.fit(tr)
    Xtr, _, Ytr = featurize(tr)
    Htr = hidden_states(model, tr)

    results = {"artifact": "forecast-calibration-v1",
           "provenance": provenance,
           "evidence_label": "[MEASURED synthetic-local]",
           "ckpt": args.ckpt, "horizon": args.horizon,
           "train_episodes": args.train_episodes,
           "test_episodes": args.test_episodes,
           "metrics": {"miss_rate": "argmax bin wrong, lower better",
                       "bias": "mean(pred_bin - actual_bin), signed",
                       "brier": "multiclass Brier, proper, lower better",
                       "log_score": "negative log-likelihood, proper",
                       "cover_0.5/cover_0.9": "mass-set coverage, want >= q"},
           "regimes": {}}
    for name, cfg in {**CONFIGS,
                      "both": EconomyConfig(tom_competitors=2,
                                            citizen_population=64)}.items():
        te = collect_pairs(args.test_episodes, seed=9000,
                           horizon=args.horizon, cfg=cfg)
        Xte, cur, Yte = featurize(te)
        Hte = hidden_states(model, te)
        pp, pb = persist_probs(cur)
        rp, rb = ridge_probs(ridge.W, Xte)
        np_, nb = neural_probs(model, te)
        qp, qb = probe_probs(Htr, Ytr, Hte)
        summ = summarize_fields(
            {"persist": pp, "ridge": rp, "neural": np_, "probe": qp},
            {"persist": pb, "ridge": rb, "neural": nb, "probe": qb},
            Yte.astype(int), FIELDS)
        results["regimes"][name] = {"n_transitions": len(te), **summ}
        print(f"=== {name} ({len(te)} transitions) ===")
        print(f"{'provider':<10}{'miss':>8}{'bias':>8}{'brier':>8}"
              f"{'logNLL':>8}{'cov50':>8}{'cov90':>8}")
        for prov in ("persist", "ridge", "neural", "probe"):
            m = summ[prov]["mean"]
            print(f"{prov:<10}{m['miss_rate']:>8.3f}{m['bias']:>8.3f}"
                  f"{m['brier']:>8.3f}{m['log_score']:>8.3f}"
                  f"{m['cover_0.5']:>8.3f}{m['cover_0.9']:>8.3f}")
        print()
    results["wall_seconds"] = round(time.time() - t0, 1)
    with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(results, fh, indent=1)
    print(f"results -> {args.output}")


if __name__ == "__main__":
    main()
