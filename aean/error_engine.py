"""Prediction-error engine -- where the world model meets reality.

Design ideas 9, 10, 11, 20:
  - every prediction is logged against what actually happened
  - errors are CLASSIFIED, not just backpropagated: different fields
    failing means different components are wrong
  - predicted uncertainty is checked against realized error (calibration)
  - large unexplained errors get priority weight in retraining and can
    flag ontology gaps (persistent errors on fields the causal graph
    says are driven by things we never touch -> missing variable)

Error taxonomy (field-level, honest and mechanical -- not a learned
classifier at this scale):
  dynamics_error      -- physical/financial fields miss (cash, revenue,
                         burn, customers, month)
  agent_model_error   -- competitor/market fields miss (competitor_price,
                         share, churn)
  regime_error        -- macro field misses (regime)
  structural_error    -- slow fields drift (team_quality, reputation,
                         tech_debt, equity) -- causal skeleton may be
                         missing an edge
  unknown_unknown     -- observed bin never seen in training data for
                         that field, or error persists across windows
                         while epistemic uncertainty claimed low
"""

import json
from collections import deque
from dataclasses import dataclass, field

import torch

from .worldstate import FIELD_SCHEMA

FIELD_ERROR_TYPE = {}
for f, (grp, name, ts, _) in enumerate(FIELD_SCHEMA):
    FIELD_ERROR_TYPE[f] = (
        "dynamics_error" if grp == "firm" and ts == "fast" else
        "agent_model_error" if grp == "market" else
        "regime_error" if grp == "global" and name == "regime" else
        "structural_error" if ts == "slow" else
        "dynamics_error")


@dataclass
class PredictionRecord:
    """One prediction held against its realized outcome."""
    month: int
    action: int
    pred_bins: list          # per-field predicted bin (argmax); -1 if unmeasurable
    pred_conf: list          # per-field argmax probability (calibration input)
    realized_bins: list | None = None
    errors: dict | None = None       # field_name -> |pred - real|
    basis: str = "simulated-vs-realized"
    # The model emitted non-finite probabilities -- no measurable
    # prediction exists to score. The record is kept for audit pairing
    # but excluded from error/calibration EMAs so one unmeasurable row
    # cannot poison them permanently (EMAs never recover from NaN).
    unmeasurable: bool = False


class ErrorEngine:
    """Logs predictions vs reality, types the errors, tracks per-field
    calibration, and emits priority weights + unknown-unknown flags."""

    def __init__(self, window: int = 256):
        self.records = deque(maxlen=window)
        self.field_err_ema = [0.0] * len(FIELD_SCHEMA)
        self.field_cal_err = [0.0] * len(FIELD_SCHEMA)   # |pred conf err|
        self.seen_bins = [set() for _ in FIELD_SCHEMA]   # obs stats seen
        self.ema_alpha = 0.15
        self.unknown_flags = []

    def register_prediction(self, month: int, action: int,
                            pred_probs: torch.Tensor) -> PredictionRecord:
        """Log what the model predicted BEFORE reality arrives.
        pred_probs: (F, bins) softmax output. A non-finite tensor
        registers an unmeasurable record (flagged, audit-paired) --
        fabricating argmax bins over NaN would silently poison the
        error and calibration EMAs."""
        if not pred_probs.isfinite().all():
            rec = PredictionRecord(
                month=month, action=action,
                pred_bins=[-1] * pred_probs.shape[0],
                pred_conf=[float("nan")] * pred_probs.shape[0],
                unmeasurable=True)
        else:
            conf, pred = pred_probs.max(-1)
            rec = PredictionRecord(month=month, action=action,
                                   pred_bins=pred.tolist(),
                                   pred_conf=conf.tolist())
        self.records.append(rec)
        return rec

    def observe_realized(self, rec: PredictionRecord,
                         realized_tokens: torch.Tensor) -> dict:
        """Compare the logged prediction to what happened. Returns a
        typed error report; updates calibration + novelty state."""
        from env.economy import BINS_PER_FIELD
        if rec.unmeasurable:
            # No measurable prediction exists to score: record the
            # realized observation, skip error/calibration EMA updates
            # (abs(NaN) would poison them permanently) and say so.
            nf0 = min(len(FIELD_SCHEMA), realized_tokens.shape[1])
            rec.realized_bins = [
                (realized_tokens[0, f].item() - f * BINS_PER_FIELD)
                for f in range(nf0)]
            return {"month": rec.month, "action": rec.action,
                    "unmeasurable_prediction": True,
                    "field_errors": {}, "error_types": {},
                    "basis": "realized", "ground_truth": False,
                    "substrate": "caller_supplied"}
        nf = min(len(FIELD_SCHEMA), realized_tokens.shape[1],
                 len(rec.pred_bins))   # tolerate shorter/legacy records
        real_bins = [(realized_tokens[0, f].item() - f * BINS_PER_FIELD)
                     for f in range(nf)]
        rec.realized_bins = real_bins
        errors, typed = {}, {}
        for f, (grp, name, ts, sc) in enumerate(FIELD_SCHEMA[:nf]):
            err = abs(rec.pred_bins[f] - real_bins[f])
            errors[name] = err
            typed[name] = FIELD_ERROR_TYPE[f]
            self.field_err_ema[f] = (
                (1 - self.ema_alpha) * self.field_err_ema[f]
                + self.ema_alpha * err)
            # calibration: predicted conf vs realized correctness
            correct = 1.0 if err == 0 else 0.0
            self.field_cal_err[f] = (
                (1 - self.ema_alpha) * self.field_cal_err[f]
                + self.ema_alpha * abs(rec.pred_conf[f] - correct))
            self.seen_bins[f].add(real_bins[f])
            if real_bins[f] not in self._known_bins(f) and err > 2:
                self.unknown_flags.append(
                    {"month": rec.month, "field": name,
                     "realized_bin": real_bins[f],
                     "kind": "novel_bin_with_error",
                     "basis": "realized"})
        rec.errors = errors
        mean_err = sum(errors.values()) / len(errors)
        return {
            "month": rec.month, "action": rec.action,
            "field_errors": errors, "error_types": typed,
            "worst_field": max(errors, key=errors.get),
            "mean_bin_error": mean_err,
            # The engine compares a prediction against whatever tokens the
            # caller realized -- it cannot verify those tokens are real-
            # world ground truth (synthetic env output is not). Provenance
            # of the input is the caller's claim; worldsystem.py tags its
            # reports substrate="synthetic_economy", ground_truth=False.
            "basis": "realized",
            "ground_truth": False,
            "substrate": "caller_supplied",
        }

    def _known_bins(self, f: int) -> set:
        """Bins this field has taken in training data -- novel ones are
        unknown-unknown candidates."""
        return self.seen_bins[f] if len(self.seen_bins[f]) > 4 else \
            set(range(16))   # not enough history to call anything novel

    def priority_weights(self) -> dict:
        """Idea 20: learn hardest from largest errors. Per-field error
        EMA -> sampling weights for retraining focus."""
        tot = sum(self.field_err_ema) + 1e-6
        return {FIELD_SCHEMA[f][1]: self.field_err_ema[f] / tot
                for f in range(len(FIELD_SCHEMA))}

    def calibration_report(self) -> dict:
        """Is predicted confidence honest? |conf - correct| per field;
        high value = overconfident (or underconfident) model."""
        return {FIELD_SCHEMA[f][1]: round(self.field_cal_err[f], 3)
                for f in range(len(FIELD_SCHEMA))}

    def unknown_unknowns(self) -> list:
        return list(self.unknown_flags)
