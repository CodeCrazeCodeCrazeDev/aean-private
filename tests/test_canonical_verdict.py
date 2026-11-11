"""Unit tests for the canonical rules-vs-ranker verdict harness.

These cover the pure statistics and the downside-metric cell runner --
not the full protocol run, which is a measured experiment, not a test.
"""
import math

import pytest

from scripts.canonical_verdict import (ci95, holm_adjust,
                                       norm_p_two_sided, run_cell)


def test_ci95_brackets_and_nan():
    assert ci95(0.5, 0.1) == pytest.approx([0.304, 0.696])
    assert ci95(0.5, float("nan")) is None


def test_norm_p_two_sided():
    assert norm_p_two_sided(0.0, 1.0) == pytest.approx(1.0)
    # mean = 2*se -> z = 2 -> p ~= 0.0455
    assert norm_p_two_sided(0.2, 0.1) == pytest.approx(0.0455, abs=1e-3)
    assert math.isnan(norm_p_two_sided(0.2, 0.0))
    assert math.isnan(norm_p_two_sided(0.2, float("nan")))


def test_holm_adjust_stepdown():
    # classic Holm example: raw p sorted; smallest gets x4, next x3...
    adj = holm_adjust([0.01, 0.04, 0.04, 0.20])
    assert adj[0] == pytest.approx(0.04)         # 4 * .01
    assert adj[1] == pytest.approx(0.12)         # 3 * .04
    assert adj[2] == pytest.approx(0.12)
    assert adj[3] == pytest.approx(0.20)         # 1 * .20, monotone


def test_holm_adjust_nan_and_caps():
    adj = holm_adjust([0.001, float("nan"), 0.9])
    assert adj[0] == pytest.approx(0.003)
    assert math.isnan(adj[1])
    assert adj[2] <= 1.0


def test_run_cell_reports_downside_metrics():
    from eval.baselines import draw_axes, rules_policy
    from env.economy import EconomyConfig
    axes = draw_axes(2, 123)
    cell = run_cell(rules_policy, axes,
                    EconomyConfig(horizon_months=12), horizon=12,
                    seed_base=5000)
    assert cell["episodes"] and len(cell["episodes"]) == 2
    assert 0.0 <= cell["survival"] <= 1.0
    assert 0.0 <= cell["p_cash_neg"] <= 1.0
    # death by cash<=0 must appear in the downside metric
    for e in cell["episodes"]:
        assert not e["neg_cash"] or e["died"]
    # paired determinism: same axes + seed -> identical outcomes
    # (dec_ms is wall time, excluded by construction)
    cell2 = run_cell(rules_policy, axes,
                     EconomyConfig(horizon_months=12), horizon=12,
                     seed_base=5000)
    strip = lambda eps: [{k: v for k, v in e.items() if k != "dec_ms"}
                         for e in eps]
    assert strip(cell["episodes"]) == strip(cell2["episodes"])
