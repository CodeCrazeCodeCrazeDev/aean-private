"""awi-mech-v12: episodic whale-churn scan + composed arm."""
import random

import numpy as np

from awi.collect import collect_records, as_pairs
from awi.constructor import (scan_whale_churn, WhaleChurnRidge,
                             WHALE_CHURN_FIELD)
from env.economy import EconomyConfig


def _recs(w, seed=30, n=12, horizon=20):
    return collect_records(n, seed=seed, horizon=horizon,
                           cfg=EconomyConfig(horizon_months=horizon,
                                             whale_fraction_override=w))


def test_scan_fires_under_whales():
    prop = scan_whale_churn(_recs(0.4))
    assert prop.decided in ("promote", "defer")
    assert prop.n >= 1
    assert prop.err > 0.05


def test_scan_rejects_clean_economy():
    prop = scan_whale_churn(_recs(0.0))
    assert prop.decided != "promote"
    assert prop.n == 0


def test_spike_count_scales_with_whale_fraction():
    p_lo = scan_whale_churn(_recs(0.2, seed=31))
    p_hi = scan_whale_churn(_recs(0.4, seed=31))
    # per-segment-month fire prob = w*0.02 -> event count scales with w
    # (median spike excess is a noisy statistic under few events)
    assert p_hi.n >= p_lo.n
    assert p_hi.decided == "promote"


def test_composed_arm_bumps_churn_bin():
    recs = _recs(0.4, seed=32)
    arm = WhaleChurnRidge.fit(recs, as_pairs(recs), w_hat=1.0)
    assert arm.bump == int(round(0.02 * 16))
    base = WhaleChurnRidge.fit(recs, as_pairs(recs), w_hat=0.0)
    assert base.bump == 0
    r = recs[0]
    nb = arm.next_bins(r["obs"], r["action"], r["params"])
    nb0 = base.next_bins(r["obs"], r["action"], r["params"])
    assert nb[WHALE_CHURN_FIELD] >= nb0[WHALE_CHURN_FIELD]
    diff = nb != nb0
    assert diff.sum() <= 1  # only the churn field may move


def test_bump_sub_bin_at_realistic_w():
    recs = _recs(0.4, seed=33)
    arm = WhaleChurnRidge.fit(recs, as_pairs(recs), w_hat=0.4)
    assert arm.bump == 0  # 0.02*0.16*16 = 0.05 rounds to 0
