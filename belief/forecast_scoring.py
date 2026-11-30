"""Proper scoring and calibration for binned forecast providers.

The econ world-model baseline reports bin-miss rates but leaves forecast
bias, prediction-interval coverage and proper probabilistic scores
unmeasured (documented gaps in audit/econ_wm_baseline_v1.json). This
module supplies the missing measurements for the binned-forecast task
shape used across the environment evaluation suite: every provider emits
a categorical distribution over BINS_PER_FIELD discrete bins per field,
the environment emits a realized bin per field.

Metrics per (provider, field):

  miss_rate     -- fraction where the argmax bin was wrong
  bias          -- mean(predicted_bin - actual_bin), signed bin units:
                   systematic over/under-forecast, not just error size
  brier         -- multiclass Brier score, proper: rewards calibrated
                   probability mass, not just the argmax
  log_score     -- negative log-likelihood of the realized bin, proper:
                   punishes confident wrongness without bound
  cover_{q}     -- mass-set coverage: fraction of realizations inside the
                   smallest bin set accumulating >= q of predicted mass.
                   q=0.9 is the prediction-set analogue of a 90%
                   prediction interval. A provider covering well below q
                   is overconfident; well above q is uselessly wide.

Degenerate providers (persistence emits a one-hot) score real but
extreme values — that is the honest answer: an unhedged forecast cannot
fake calibration.

All functions are pure and operate on numpy arrays.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12


def brier_multiclass(probs: np.ndarray, actual: np.ndarray) -> float:
    """Mean multiclass Brier score over rows. probs: (n, k) row
    stochastic; actual: (n,) integer class indices."""
    probs = np.asarray(probs, dtype=float)
    actual = np.asarray(actual, dtype=int)
    onehot = np.zeros_like(probs)
    onehot[np.arange(len(actual)), actual] = 1.0
    return float(((probs - onehot) ** 2).sum(1).mean())


def log_score(probs: np.ndarray, actual: np.ndarray) -> float:
    """Mean negative log-likelihood of the realized class."""
    probs = np.asarray(probs, dtype=float)
    actual = np.asarray(actual, dtype=int)
    p = np.clip(probs[np.arange(len(actual)), actual], EPS, 1.0)
    return float(-np.log(p).mean())


def bin_bias(pred_bin: np.ndarray, actual: np.ndarray) -> float:
    """Signed mean (predicted - actual) in bin units."""
    return float((np.asarray(pred_bin, dtype=float)
                  - np.asarray(actual, dtype=float)).mean())


def mass_set_coverage(probs: np.ndarray, actual: np.ndarray,
                      mass: float) -> float:
    """Fraction of realizations inside the smallest set of bins that
    accumulates at least `mass` of predicted probability — the discrete
    prediction-interval analogue."""
    probs = np.asarray(probs, dtype=float)
    actual = np.asarray(actual, dtype=int)
    covered = 0
    order = np.argsort(-probs, axis=1)
    sorted_desc = np.take_along_axis(probs, order, axis=1)
    cumsum = sorted_desc.cumsum(1)
    for i in range(len(actual)):
        k = int(np.searchsorted(cumsum[i], mass - EPS)) + 1
        if actual[i] in set(order[i, :k].tolist()):
            covered += 1
    return covered / max(1, len(actual))


def summarize_provider(probs: np.ndarray, pred_bin: np.ndarray,
                       actual: np.ndarray,
                       masses=(0.5, 0.9)) -> dict:
    """All metrics for one provider on one field."""
    out = {"n": int(len(actual)),
           "miss_rate": float((np.asarray(pred_bin) != actual).mean()),
           "bias": bin_bias(pred_bin, actual),
           "brier": brier_multiclass(probs, actual),
           "log_score": log_score(probs, actual)}
    for q in masses:
        out[f"cover_{q}"] = mass_set_coverage(probs, actual, q)
    return out


def summarize_fields(field_probs: dict, field_pred: dict,
                     actual: np.ndarray, field_names: list,
                     masses=(0.5, 0.9)) -> dict:
    """Per-field and mean summaries for every provider.

    field_probs: provider -> (n, n_fields, k) probability array
    field_pred:  provider -> (n, n_fields) argmax bin array
    actual:      (n, n_fields) realized bins
    """
    out = {}
    for provider in field_pred:
        per_field = {}
        means = {}
        for f, name in enumerate(field_names):
            s = summarize_provider(field_probs[provider][:, f, :],
                                   field_pred[provider][:, f],
                                   actual[:, f], masses)
            per_field[name] = s
            for key, val in s.items():
                if key != "n":
                    means.setdefault(key, []).append(val)
        out[provider] = {"fields": per_field,
                         "mean": {k: float(np.mean(v))
                                  for k, v in means.items()}}
    return out
