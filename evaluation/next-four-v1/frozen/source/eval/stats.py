"""Shared evaluation statistics for the model eval track.

These are the same estimators `scripts/canonical_verdict.py` freezes
into canonical-verdict-v1 (paired normal-approx two-sided p, 95% CI,
Holm step-down across the policy family). They live here so a new track
can reuse them without importing a script; the canonical script keeps
its own copies on purpose -- changing it means changing PROTOCOL_ID.
"""
import math


def ci95(mean: float, se: float) -> list | None:
    return [mean - 1.96 * se, mean + 1.96 * se] \
        if not math.isnan(se) else None


def norm_p_two_sided(mean: float, se: float) -> float:
    """Two-sided p for H0: mean == 0 under a normal approximation."""
    if se is None or math.isnan(se) or se <= 0:
        return float("nan")
    z = abs(mean) / se
    return math.erfc(z / math.sqrt(2))


def holm_adjust(pvals: list) -> list:
    """Holm step-down: adjusted p-values in original order. NaNs last."""
    n = len(pvals)
    order = sorted(range(n),
                   key=lambda i: (math.isnan(pvals[i]), pvals[i]))
    adj = [float("nan")] * n
    best = 0.0
    for rank, i in enumerate(order):
        if math.isnan(pvals[i]):
            break
        best = max(best, (n - rank) * pvals[i])
        adj[i] = min(1.0, best)
    return adj


def mean_se(xs: list) -> tuple:
    """(mean, standard error); se is NaN for n < 2."""
    if not xs:
        return float("nan"), float("nan")
    m = sum(xs) / len(xs)
    if len(xs) < 2:
        return m, float("nan")
    var = sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
    return m, math.sqrt(var / len(xs))
