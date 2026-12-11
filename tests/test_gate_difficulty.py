"""Tests for eval/gate_difficulty.py — pure statistics, no training."""

import math
import random

from eval import gate_difficulty as gd


def test_rankdata_handles_ties_with_average_ranks():
    ranks = gd.rankdata([10.0, 20.0, 20.0, 40.0])
    assert ranks[0] == 1.0
    assert ranks[1] == 2.5 and ranks[2] == 2.5  # tied pair shares the mean rank
    assert ranks[3] == 4.0


def test_spearman_perfect_monotone_positive_and_negative():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert abs(gd.spearman(xs, [10, 20, 30, 40, 50]) - 1.0) < 1e-9
    assert abs(gd.spearman(xs, [50, 40, 30, 20, 10]) + 1.0) < 1e-9


def test_spearman_zero_variance_returns_zero_not_crash():
    assert gd.spearman([1.0, 1.0, 1.0], [2.0, 3.0, 4.0]) == 0.0


def test_spearman_uncorrelated_noise_small():
    rng = random.Random(0)
    xs = [rng.random() for _ in range(400)]
    ys = [rng.random() for _ in range(400)]
    assert abs(gd.spearman(xs, ys)) < 0.15


def test_bigram_surprisal_common_pair_lower_than_rare():
    train = bytes([65, 66] * 500 + [65, 67])  # 'AB' frequent, 'AC' rare
    table = gd.bigram_surprisal_table(train)
    assert table[65][66] < table[65][67]          # frequent pair less surprising
    assert all(v > 0 for row in table for v in row)


def test_position_demean_removes_position_level_means():
    # position 0 consistently high, position 1 low — after demeaning,
    # per-position means are zero
    rows = [[5.0, 1.0], [6.0, 2.0], [7.0, 3.0]]
    out = gd.position_demean(rows, 2)
    pos0 = [out[0], out[2], out[4]]
    pos1 = [out[1], out[3], out[5]]
    assert abs(sum(pos0)) < 1e-9 and abs(sum(pos1)) < 1e-9


def test_position_controlled_recovers_signal_masked_by_position_shift():
    # difficulty and beta both rise within each row, but position means
    # differ strongly; the controlled correlation must be strongly positive
    rows_beta, rows_diff = [], []
    rng = random.Random(1)
    for w in range(8):
        base = rng.uniform(0, 5)  # per-window shift
        diff = [base + 0.5 * p + rng.uniform(-0.1, 0.1) for p in range(20)]
        beta = [0.1 + 0.3 * d + rng.uniform(-0.02, 0.02) for d in diff]
        rows_beta.append(beta)
        rows_diff.append(diff)
    rows = dict(beta1=rows_beta, beta2=rows_beta,
                bigram=rows_diff, model_ce=rows_diff)
    out = gd.analyze_rows(rows)
    assert out['beta1_vs_bigram']['position_controlled'] > 0.9


def test_summarize_sign_uniformity_rule():
    pos = {'beta1_vs_bigram': {'position_controlled': 0.3, 'pooled': 0.1}}
    neg = {'beta1_vs_bigram': {'position_controlled': -0.2, 'pooled': 0.1}}
    assert gd.summarize({11: pos, 23: dict(pos), 37: dict(pos)})['consistent_with_annotation'] is True
    assert gd.summarize({11: pos, 23: neg, 37: dict(pos)})['consistent_with_annotation'] is False


def test_protocol_constants_pinned():
    assert gd.PROTOCOL_ID == 'gate-difficulty-v1'
    assert gd.SEEDS == (11, 23, 37)
