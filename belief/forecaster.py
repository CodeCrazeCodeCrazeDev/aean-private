"""Non-neural next-state transitions for planning.

Two transition models, both deterministic and O(us):
  PersistTransition: next_bins = current_bins  (the trivial baseline that
                     beats the neural WM on 17-18/19 fields)
  RidgeTransition:   per-field one-hot ridge over (obs, action, params),
                     closed-form fit on the SAME (obs,action,next) pairs
                     the neural WM trains on -- so a planner bakeoff
                     isolates the transition model, not the data.

Used by scripts/forecast_baselines.py for forecast-quality isolation and
by eval/baselines.py's puct_det policy for the E1 experiment.
"""
import numpy as np
import torch

from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F, B = N_STATE_FIELDS, BINS_PER_FIELD
_FIELD_OFFSETS = np.arange(F) * B
_N_ACTIONS = 11


def featurize(pairs):
    """(obs,action,params,reward,done,next) tuples -> feature matrix X,
    current-bin matrix cur, next-bin matrix Y. Bins are de-offset."""
    X, cur, Y = [], [], []
    for obs, a, p, r, d, nxt in pairs:
        pv = np.asarray(p, dtype=float)
        ob = obs[0].numpy() - _FIELD_OFFSETS
        nb = nxt[0].numpy() - _FIELD_OFFSETS
        # A corrupted pair must be loud here: NaN params land in X and
        # silently poison the closed-form fit (argmax ranks NaN max),
        # and negative action/bin indices wrap into wrong one-hot slots.
        if (not np.isfinite(pv).all() or isinstance(a, bool)
                or int(a) != a or not 0 <= int(a) < _N_ACTIONS
                or (ob < 0).any() or (ob >= B).any()
                or (nb < 0).any() or (nb >= B).any()):
            raise ValueError("corrupted supervision pair: non-finite "
                             "params or out-of-range action/bin tokens")
        oh = np.zeros(F * B + _N_ACTIONS + 4)
        oh[np.arange(F) * B + ob] = 1.0
        oh[F * B + int(a)] = 1.0
        oh[F * B + _N_ACTIONS:] = pv[:4]
        X.append(oh)
        cur.append(ob)
        Y.append(nb)
    return np.array(X), np.array(cur), np.array(Y)


def _features_one(obs, a, p):
    ob = obs[0].numpy() - _FIELD_OFFSETS
    oh = np.zeros(F * B + _N_ACTIONS + 4 + 1)
    oh[np.arange(F) * B + ob] = 1.0
    oh[F * B + a] = 1.0
    oh[F * B + _N_ACTIONS:F * B + _N_ACTIONS + 4] = \
        np.asarray(p, dtype=float)[:4]
    oh[-1] = 1.0                                       # bias
    return oh


class PersistTransition:
    """next state = current state. Fitted on nothing."""

    def next_bins(self, obs, a, p):
        return obs[0].numpy() - _FIELD_OFFSETS

    def next_tokens(self, obs, a, p):
        return obs.clone()


class RidgeTransition:
    """Closed-form ridge: one regressor per (field, bin) -> argmax."""

    def __init__(self, W):
        self.W = W                                      # list[F] of (D+1, B)

    @classmethod
    def fit(cls, pairs, lam=1.0):
        X, _, Y = featurize(pairs)
        Xb = np.hstack([X, np.ones((len(X), 1))])
        A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
        W = [np.linalg.solve(A, Xb.T @ np.eye(B)[Y[:, f]])
             for f in range(F)]
        return cls(W)

    def next_bins(self, obs, a, p):
        x = _features_one(obs, a, p)
        return np.array([(x @ self.W[f]).argmax() for f in range(F)])

    def next_tokens(self, obs, a, p):
        bins = self.next_bins(obs, a, p)
        return torch.from_numpy(bins + _FIELD_OFFSETS)\
            .to(dtype=obs.dtype, device=obs.device).unsqueeze(0)


class NoiseTransition:
    """Uniform-random next-state bins. The H2 control for E1: if PUCT
    over pure noise matches PUCT over the learned transition, then the
    learned dynamics contribute nothing — only the heads and the search
    structure do. Dead flag lands on cash bin 0 ~1/16 of the time."""

    def __init__(self, seed: int = 0):
        self._rng = np.random.default_rng(seed)

    def next_bins(self, obs, a, p):
        return self._rng.integers(0, B, size=F)

    def next_tokens(self, obs, a, p):
        bins = self.next_bins(obs, a, p)
        return torch.from_numpy(bins + _FIELD_OFFSETS)\
            .to(dtype=obs.dtype, device=obs.device).unsqueeze(0)
