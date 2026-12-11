"""Tests for eval/indexer_quality.py — statistics only, no training."""

import torch

from eval import indexer_quality as iq


def _mk(T=6, K=2):
    # causal target: attention mass concentrated on position 0 for all queries
    target = torch.zeros(T, T)
    for t in range(T):
        target[t, : t + 1] = 1.0 / (t + 1)
        target[t, 0] += 0.5
        target[t] = target[t] / target[t].sum()
    idx = torch.zeros(T, K, dtype=torch.long)
    val = torch.zeros(T, K, dtype=torch.bool)
    return target, idx, val


def test_coverage_trained_high_when_selection_hits_mass():
    target, idx, val = _mk()
    T, K = idx.shape
    for t in range(T):                      # select position 0 always — where the mass is
        idx[t, 0] = 0
        val[t, 0] = t >= 0
        if K > 1:
            idx[t, 1] = min(1, t)
            val[t, 1] = t >= 1
    st = iq.coverage_stats(None, target, idx, val)
    assert st['trained'] > st['random']
    assert st['oracle'] >= st['trained'] - 1e-9


def test_coverage_random_positions_near_random_baseline():
    target, idx, val = _mk()
    # select the LAST causal position always — mass is concentrated at 0,
    # uniform elsewhere: trained coverage should be near/below oracle and
    # the pipeline must not crash on edge positions
    T, K = idx.shape
    for t in range(T):
        for j in range(K):
            idx[t, j] = max(0, t - j)
            val[t, j] = (t - j) >= 0
    st = iq.coverage_stats(None, target, idx, val)
    assert 0.0 <= st['trained'] <= st['oracle'] + 1e-9
    assert st['random'] > 0.0
    assert st['queries'] == T - 1           # t=0 skipped (single causal position)


def test_summarize_ratio_logic():
    blk = {'trained': 0.6, 'random': 0.2, 'oracle': 0.8,
           'trained_over_random': 3.0, 'trained_over_oracle': 0.75,
           'headroom_normalized': 0.67}
    per_seed = {11: {'b0': dict(blk)}, 23: {'b0': dict(blk)}, 37: {'b0': dict(blk)}}
    out = iq.summarize(per_seed)
    assert out['selective_everywhere'] is True
    assert abs(out['mean_trained_over_random'] - 3.0) < 1e-9
    per_seed[23]['b0'] = dict(blk, trained_over_random=1.1)
    assert iq.summarize(per_seed)['selective_everywhere'] is False


def test_protocol_constants_pinned():
    assert iq.PROTOCOL_ID == 'indexer-quality-v1'
    assert iq.SEEDS == (11, 23, 37)
