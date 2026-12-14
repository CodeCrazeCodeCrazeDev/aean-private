"""power-v1 — small statistical adequacy primitives.

Pure, stdlib-only planning calculations used to audit whether a
preregistered measurement can plausibly support its intended decision.
These functions do not analyze observed outcomes, do not rewrite live
registries, and do not certify statistical adequacy. Normal-approximation
sample sizes are screening calculations; exact endpoint-specific review
remains required before real collection scale-up or qualification claims.
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Iterable

CONTRACT = "power-v1"


def _rate(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be in [0,1]")
    return float(value)


def _probability(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or not 0 < value < 1:
        raise ValueError(f"{name} must be in (0,1)")
    return float(value)


def _positive_int(value, name: str) -> int:
    if isinstance(value, bool) or type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _z(value, name: str = "z") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number")
    return float(value)


def wilson_halfwidth_at_rate(p: float, n: int, z: float = 1.96) -> float:
    """Planning half-width of a Wilson interval when the observed rate is
    exactly ``p``. This is a precision planning calculation, not a power
    calculation and not an observed confidence interval."""
    p = _rate(p, "p")
    n = _positive_int(n, "n")
    z = _z(z)
    den = 1.0 + z * z / n
    return z * math.sqrt(p * (1.0 - p) / n
                         + z * z / (4.0 * n * n)) / den


def wilson_width_at_rate(p: float, n: int, z: float = 1.96) -> float:
    return 2.0 * wilson_halfwidth_at_rate(p, n, z)


def n_for_wilson_width(p: float, target_width: float, z: float = 1.96,
                       max_n: int = 1_000_000) -> int:
    """Smallest integer n whose planning Wilson width is at most
    ``target_width``. The target is a declared precision floor; meeting it
    is not proof of power or scientific adequacy."""
    p = _rate(p, "p")
    if isinstance(target_width, bool) or not isinstance(
            target_width, (int, float)) or not math.isfinite(target_width) \
            or not 0 < target_width <= 1:
        raise ValueError("target_width must be in (0,1]")
    z = _z(z)
    max_n = _positive_int(max_n, "max_n")
    if wilson_width_at_rate(p, max_n, z) > target_width:
        raise ValueError("target_width unattainable within max_n")
    lo, hi = 1, max_n
    while lo < hi:
        mid = (lo + hi) // 2
        if wilson_width_at_rate(p, mid, z) <= target_width:
            hi = mid
        else:
            lo = mid + 1
    return lo


def required_n_one_proportion(p_alt: float, threshold: float, side: str,
                              alpha: float = 0.05,
                              power: float = 0.8) -> int:
    """Normal-approximation n for a one-sample proportion against a fixed
    threshold. ``side`` is ``greater`` or ``less`` and ``p_alt`` must lie on
    that side of the threshold. This is a planning approximation only."""
    p_alt = _rate(p_alt, "p_alt")
    threshold = _rate(threshold, "threshold")
    alpha = _probability(alpha, "alpha")
    power = _probability(power, "power")
    if side not in ("greater", "less"):
        raise ValueError("side must be 'greater' or 'less'")
    if side == "greater" and not p_alt > threshold:
        raise ValueError("p_alt must exceed threshold for side='greater'")
    if side == "less" and not p_alt < threshold:
        raise ValueError("p_alt must be below threshold for side='less'")
    z_a = NormalDist().inv_cdf(1.0 - alpha)
    z_b = NormalDist().inv_cdf(power)
    num = (z_a * math.sqrt(threshold * (1.0 - threshold))
           + z_b * math.sqrt(p_alt * (1.0 - p_alt)))
    diff = abs(p_alt - threshold)
    if num == 0.0:
        raise ValueError("degenerate zero-variance planning case")
    return int(math.ceil((num / diff) ** 2))


def required_n_two_proportions(p0: float, effect: float,
                               alpha: float = 0.05,
                               power: float = 0.8,
                               sides: int = 2) -> int:
    """Normal-approximation n per arm for a two-proportion difference.
    This is the canonical shared implementation of the formula used by
    scientific-discovery-v1; it remains a screening approximation.
    ``sides`` must match the preregistered analysis: use 1 only for a
    directional one-sided test declared before results; the default is
    the more conservative two-sided design."""
    p0 = _rate(p0, "p0")
    effect = _rate(effect, "effect")
    if effect <= 0:
        raise ValueError("effect must be positive")
    if p0 + effect >= 1.0:
        raise ValueError("p0 + effect must be below 1")
    alpha = _probability(alpha, "alpha")
    power = _probability(power, "power")
    if sides not in (1, 2):
        raise ValueError("sides must be 1 or 2")
    z_a = NormalDist().inv_cdf(1.0 - alpha / float(sides))
    z_b = NormalDist().inv_cdf(power)
    p1 = p0 + effect
    pbar = (p0 + p1) / 2.0
    num = (z_a * math.sqrt(2.0 * pbar * (1.0 - pbar))
           + z_b * math.sqrt(p0 * (1.0 - p0) + p1 * (1.0 - p1)))
    return int(math.ceil((num / effect) ** 2))


def _cluster_sizes(cluster_sizes: Iterable[int]) -> list[int]:
    if isinstance(cluster_sizes, (str, bytes)):
        raise ValueError("cluster_sizes must be an iterable of positive integers")
    try:
        sizes = list(cluster_sizes)
    except TypeError as exc:
        raise ValueError("cluster_sizes must be an iterable") from exc
    if not sizes:
        raise ValueError("cluster_sizes must not be empty")
    for size in sizes:
        _positive_int(size, "cluster size")
    return sizes


def design_effect(cluster_sizes: Iterable[int], rho: float) -> float:
    """Approximate cluster design effect for an individual-weighted mean
    using the size-weighted mean cluster size ``sum(n_i^2)/sum(n_i)``.
    Supports unequal cluster sizes. This is not a universal correction
    for cluster-weighted means, regression/GLS estimators or repeated-event
    denominators; negative correlation is out of contract even though some
    designs can support it. It is still an approximation, not a substitute
    for endpoint review."""
    sizes = _cluster_sizes(cluster_sizes)
    if isinstance(rho, bool) or not isinstance(rho, (int, float)) \
            or not math.isfinite(rho) or not 0 <= rho <= 1:
        raise ValueError("rho must be in [0,1]")
    total = sum(sizes)
    size_weighted_mean = sum(n * n for n in sizes) / total
    return 1.0 + (size_weighted_mean - 1.0) * float(rho)


def effective_n(cluster_sizes: Iterable[int], rho: float) -> float:
    """Approximate effective independent sample size under intra-cluster
    correlation ``rho`` for an individual-weighted mean. rho=0 returns N.
    At rho=1 balanced clusters reduce to the cluster count, while unequal
    clusters can reduce further because large clusters dominate the weights."""
    sizes = _cluster_sizes(cluster_sizes)
    return sum(sizes) / design_effect(sizes, rho)
