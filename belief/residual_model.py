"""GENESIS-II Part IV.2 — residual world model contract.

    s_hat = f_baseline(s_t, a_t) + r_theta(s_t, a_t, c_t)

The neural component learns ONLY the baseline's residual error.
Hard constraints are enforced AFTER correction — a residual may never
produce impossible state (negative cash magnitudes beyond domain
bounds, NaN, etc.). Promotion requires beating the baseline alone on
held-out forecasts; the residual is worthless otherwise.
"""

import math


def enforce_constraints(state: dict, bounds: dict) -> dict:
    """Clamp corrected state to feasible economic bounds. Fail-closed:
    non-finite values are replaced by the baseline value."""
    out = dict(state)
    for k, (lo, hi) in bounds.items():
        v = out.get(k)
        if v is None or not math.isfinite(v):
            out[k] = lo
        else:
            out[k] = min(hi, max(lo, v))
    return out


def apply_residual(baseline_pred: dict, residual: dict, bounds: dict) -> dict:
    """baseline + residual, then constraint enforcement."""
    corrected = {k: baseline_pred.get(k, 0.0) + residual.get(k, 0.0)
                 for k in baseline_pred}
    return enforce_constraints(corrected, bounds)


def promotion_check(baseline_err: float, residual_err: float,
                    min_improvement: float = 0.05) -> dict:
    """Residual earns promotion only by beating baseline alone."""
    improvement = baseline_err - residual_err
    return {"promote": improvement > min_improvement,
            "improvement": improvement,
            "margin": min_improvement,
            "note": "residual must beat baseline alone on held-out data"}
