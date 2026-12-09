"""Tests for awi-mech-v9: joint (d,j) window-assignment detector."""
import random

import pytest

from awi.pipeline import (_window_match_resid, scan_delivery_window,
                          RidgeWarehouse, PipeLagJitter)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)


def _cfg(weeks=24, **kw):
    return WarehouseConfig(weeks=weeks, seed=0, **kw)


def test_match_resid_zero_at_true_params():
    """Under true (d,j) every order matches inside its window."""
    recs = collect_warehouse_records(
        4, seed=120, cfg=_cfg(pipeline_delay=3, delay_jitter=2),
        policy_fn=order_probe_policy(random.Random(1)),
        explore_frac=0.5)
    eps, cur = [], None
    for r in recs:
        if r["week"] == 0:
            cur = {"O": [], "A": []}
            eps.append(cur)
        cur["O"].append(r["ordered"])
        cur["A"].append(r["arrived"])
    for ep in eps:
        assert _window_match_resid(ep["O"], ep["A"], 3, 2) < 0.15


def test_match_resid_high_at_wrong_lag():
    """Lag-1 hypothesis cannot match a delay-4 pipeline."""
    recs = collect_warehouse_records(
        4, seed=121, cfg=_cfg(pipeline_delay=4),
        policy_fn=order_probe_policy(random.Random(2)),
        explore_frac=0.5)
    ep = {"O": [r["ordered"] for r in recs if r["week"] >= 0][:24],
          "A": [r["arrived"] for r in recs if r["week"] >= 0][:24]}
    # first episode only (weeks 0..23 collected in order)
    good = _window_match_resid(ep["O"], ep["A"], 4, 0)
    bad = _window_match_resid(ep["O"], ep["A"], 1, 0)
    assert good < 0.15 and bad > 2.0 * good


def test_window_scan_recovers_joint():
    """Scan recovers (d,j) jointly under jitter."""
    recs = collect_warehouse_records(
        10, seed=130, cfg=_cfg(pipeline_delay=3, delay_jitter=2),
        policy_fn=order_probe_policy(random.Random(3)),
        explore_frac=0.5)
    prop, j_hat, grid = scan_delivery_window(recs)
    assert prop.decided == "promote"
    assert prop.lag == 3
    assert j_hat == 2


def test_window_scan_j0():
    recs = collect_warehouse_records(
        8, seed=131, cfg=_cfg(pipeline_delay=4),
        policy_fn=order_probe_policy(random.Random(4)),
        explore_frac=0.5)
    prop, j_hat, _ = scan_delivery_window(recs)
    assert prop.decided == "promote"
    assert prop.lag == 4 and j_hat == 0


def test_window_scan_rejects_shuffled():
    recs = collect_warehouse_records(
        8, seed=132, cfg=_cfg(pipeline_delay=3),
        policy_fn=order_probe_policy(random.Random(5)),
        explore_frac=0.5)
    rng = random.Random(133)
    eps, cur = [], []
    for r in recs:
        if r["week"] == 0 and cur:
            eps.append(cur)
            cur = []
        cur.append(r)
    eps.append(cur)
    shuffled = []
    for ep in eps:
        orders = [x["ordered"] for x in ep]
        perm = list(orders)
        rng.shuffle(perm)
        for x, o in zip(ep, perm):
            x = dict(x); x["ordered"] = o
            shuffled.append(x)
    prop, _, _ = scan_delivery_window(shuffled)
    # wide windows match decorrelated mass by luck (~0.2 resid), so
    # the absolute leg may pass — but the misaligned-margin leg must
    # refuse promotion. defer = calibrated uncertainty, acceptable;
    # promote on a no-mechanism control would be a specificity fail.
    assert prop.decided != "promote"


def test_end_to_end_joint_detection():
    """Detected (d,j) -> jitter compose beats stale under j=2."""
    rng = random.Random(6)
    train = collect_warehouse_records(
        10, seed=140, cfg=_cfg(pipeline_delay=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    stale = RidgeWarehouse.fit(train)
    probe = collect_warehouse_records(
        12, seed=141, cfg=_cfg(pipeline_delay=3, delay_jitter=2),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop, j_hat, _ = scan_delivery_window(probe)
    assert prop.decided in ("promote", "defer")
    det = PipeLagJitter.fit(probe, prop.lag, j_hat)
    ev = collect_warehouse_records(
        8, seed=142, cfg=_cfg(pipeline_delay=3, delay_jitter=2),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    ms = md = n = 0
    for r in ev:
        if r["next_arrived"] is None:
            continue
        real = RidgeWarehouse.to_bin(r["next_arrived"])
        ctx = {"ord_seq": r["ord_seq"]}
        ms += stale.next_bin(r, ctx) != real
        md += det.next_bin(r, ctx) != real
        n += 1
    assert n > 0 and md < ms
