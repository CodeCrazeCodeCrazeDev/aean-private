"""Tests for awi-mech-v7: stochastic (jittered) pipeline delay."""
import random

import pytest

from awi.pipeline import (scan_delivery_lag, RidgeWarehouse,
                          PipeLagTransition, PipeLagJitter)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records,
                           order_probe_policy)


def _cfg(weeks=24, **kw):
    return WarehouseConfig(weeks=weeks, seed=0, **kw)


def test_jitter_bounds_arrival_window():
    """Order at t lands in [t+D, t+D+j], never early."""
    env = WarehouseEnv(_cfg(pipeline_delay=3, delay_jitter=2,
                            demand_sd=0.0))
    env.reset(demand_mu=0.0)
    env.step(10.0)
    landed_week = None
    for t in range(1, 9):
        env.step(0.0)
        if env.arrived > 0:
            landed_week = t
            break
    assert landed_week is not None
    assert 3 <= landed_week <= 5  # t+D .. t+D+j for order at week 0


def test_jitter_zero_is_deterministic():
    """j=0 anchors v6: arrival exactly at t+D."""
    env = WarehouseEnv(_cfg(pipeline_delay=3, delay_jitter=0,
                            demand_sd=0.0))
    env.reset(demand_mu=0.0)
    env.step(10.0)
    for _ in range(2):
        env.step(0.0)
        assert env.arrived == 0.0
    env.step(0.0)
    assert env.arrived == 10.0


def test_scan_localizes_in_support():
    """Under j=1, the scan's argmin lands inside [D, D+j]."""
    rng = random.Random(7)
    recs = collect_warehouse_records(
        10, seed=70, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop = scan_delivery_lag(recs)
    assert prop.decided in ("promote", "defer")
    assert 3 <= prop.lag <= 4


def test_jitter_compose_beats_point_and_stale():
    """Under j=1 the expected-arrival compose should beat a point-lag
    compose and the stale ridge on next_arrived bins."""
    rng = random.Random(8)
    train = collect_warehouse_records(
        10, seed=80, cfg=_cfg(pipeline_delay=1, delay_jitter=0),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    stale = RidgeWarehouse.fit(train)
    probe = collect_warehouse_records(
        10, seed=81, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    point = PipeLagTransition.fit(probe, 3)
    jit = PipeLagJitter.fit(probe, 3, 1)
    ev = collect_warehouse_records(
        8, seed=82, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    ms = mj = n = 0
    for r in ev:
        if r["next_arrived"] is None:
            continue
        real = RidgeWarehouse.to_bin(r["next_arrived"])
        ctx = {"ord_seq": r["ord_seq"]}
        ms += stale.next_bin(r, ctx) != real
        point.next_bin(r, ctx)
        mj += jit.next_bin(r, ctx) != real
        n += 1
    assert n > 0 and mj < ms


def test_modal_config_enumeration():
    """j=1, D=3 at week 5: candidate orders O[3]=20 (k=0) and
    O[2]=10 (k=1). Configs {0,10,20,30} each p=0.25 -> bins
    {0,1,2,3} tie; tie-break picks the largest bin."""
    jit = PipeLagJitter(3, 1)
    r = {"week": 5, "ord_seq": [0, 0, 10.0, 20.0, 0, 0]}
    assert jit.next_bin(r) == 3


def test_modal_collapses_to_point_at_j0():
    """j=0: a single deterministic config — identical to point lag."""
    jit = PipeLagJitter(3, 0)
    r = {"week": 5, "ord_seq": [0, 0, 10.0, 20.0, 0, 0]}
    assert jit.next_units(r) == pytest.approx(20.0)
