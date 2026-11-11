"""Residual-CUSUM shift detector — E2's non-neural arm.

The uncertainty head is a lagging detector: it reads ~0.25 while the
obs still looks aggregate-normal, and only flags ~5 steps after the
emergent dynamics diverge. A cheaper, earlier signal is the *forecast
residual stream* of the deterministic transition: when realized next
states consistently miss the ridge/persistence forecast in one
direction, the regime has shifted even if single-step error is small.

CUSUM per field:  S_t = max(0, S_{t-1} + miss_t - drift_allowance)
flag when any field's S exceeds h or the pooled S exceeds h_pool.
A CUSUM on bin misses detects distribution shift without needing the
uncertainty head to know it is wrong.

Usage:
    cusum = ResidualCusum()
    for obs, a, p, r, d, nxt in episode:
        hit = cusum.update(transition, obs, a, p, nxt)   # bool
"""
import numpy as np

from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F = N_STATE_FIELDS


class ResidualCusum:
    """Per-field two-sided CUSUM on 0/1 forecast misses.

    drift_allowance: expected miss rate under the trained regime (the
    detector's reference). flag when S_f > h for any field.
    """

    def __init__(self, drift_allowance: float = 0.15, h: float = 2.0,
                 h_pool: float = 6.0, min_miss_bins: int = 1):
        self.drift = drift_allowance
        self.h = h
        self.h_pool = h_pool
        # off-by-one misses are mostly quantisation noise; a real
        # dynamics shift produces misses several bins wide. Requiring
        # |pred - real| >= min_miss_bins is what separates the two.
        self.min_miss_bins = min_miss_bins
        self.S = np.zeros(F)
        self.t = 0
        self.hits = []                                   # (step, field) log

    def update(self, transition, obs, a, p, nxt) -> bool:
        pred = transition.next_bins(obs, a, p)
        real = nxt[0].numpy() - np.arange(F) * BINS_PER_FIELD
        miss = (np.abs(pred - real) >= self.min_miss_bins).astype(float)
        self.S = np.maximum(0.0, self.S + miss - self.drift)
        fired = self.S > self.h
        for f in np.nonzero(fired)[0].tolist():
            self.hits.append((self.t, f))
        self.t += 1
        return bool(fired.any() or self.S.sum() > self.h_pool)

    @property
    def shifted(self) -> bool:
        return bool((self.S > self.h).any()
                    or self.S.sum() > self.h_pool)

    def reset(self):
        self.S[:] = 0.0
        self.t = 0
        self.hits = []
