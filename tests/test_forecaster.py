"""belief/forecaster: featurize must refuse corrupted supervision pairs.

collect_pairs records the PROPOSED (a, p) — env._gated may force WAIT
while the raw params still land in the pair. A NaN param would flow
into X and silently poison the closed-form ridge fit (np.argmax ranks
NaN as max -> every field predicts the NaN column); negative action or
bin indices would wrap into wrong one-hot slots."""
import numpy as np
import pytest
import torch

from belief.forecaster import featurize
from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

_OFFS = np.arange(N_STATE_FIELDS) * BINS_PER_FIELD


def _obs(b=3):
    return torch.from_numpy(_OFFS + b).long().unsqueeze(0)


def _pair(a=3, p=None, obs=None, nxt=None):
    return (obs if obs is not None else _obs(), a,
            [0.5, 0.5, 0.5, 0.5] if p is None else p, 0.0, False,
            nxt if nxt is not None else _obs(5))


def test_honest_pair_featurizes():
    X, cur, Y = featurize([_pair()])
    assert X.shape == (1, N_STATE_FIELDS * BINS_PER_FIELD + 11 + 4)
    assert cur[0].tolist() == [3] * N_STATE_FIELDS
    assert Y[0].tolist() == [5] * N_STATE_FIELDS


@pytest.mark.parametrize("pair", [
    _pair(p=[float("nan"), 0.5, 0.5, 0.5]),      # NaN param -> NaN weights
    _pair(p=[float("inf"), 0.5, 0.5, 0.5]),      # inf param
    _pair(p=[0.5] * 4 + [float("nan")]),         # corrupted unused tail
    _pair(a=-1),                                  # wraps into wrong slot
    _pair(a=11),                                  # action overflow
    _pair(a=True),                                # bool action
    _pair(obs=_obs(-2)),                          # under-range obs token
    _pair(nxt=_obs(BINS_PER_FIELD + 1)),          # over-range next token
])
def test_corrupted_pairs_raise(pair):
    with pytest.raises(ValueError):
        featurize([pair])
