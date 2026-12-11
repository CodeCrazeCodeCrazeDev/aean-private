"""Tests for awi-mech-v6: warehouse pipeline family (Environment B)."""
import random

import pytest

from awi.pipeline import (scan_delivery_lag, RidgeWarehouse,
                          PersistWarehouse, PipeLagTransition,
                          validate_warehouse)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records,
                           order_probe_policy)


def _cfg(weeks=20, **kw):
    return WarehouseConfig(weeks=weeks, seed=0, **kw)


def test_pipeline_delays_order_arrival():
    """An order at week t lands at t+D, not at once."""
    env = WarehouseEnv(_cfg(pipeline_delay=3, demand_sd=0.0))
    env.reset(demand_mu=0.0)                      # no demand: isolate
    oh0 = env.on_hand
    env.step(10.0)                                 # order 10 at week 0
    assert env.arrived == 0.0                      # not immediate
    env.step(0.0); env.step(0.0); env.step(0.0)
    assert env.arrived == 10.0                     # lands at week 3
    assert env.on_hand == pytest.approx(oh0 + 10.0)


def test_identity_holds_in_records():
    """Conservation: arrived_t == ordered_{t-D} in collected records."""
    recs = collect_warehouse_records(
        3, seed=5, cfg=_cfg(pipeline_delay=2),
        policy_fn=order_probe_policy(random.Random(1)),
        explore_frac=0.6)
    for r in recs[1:]:
        j = r["week"] - 2
        if j >= 0:
            assert r["arrived"] == pytest.approx(r["ord_seq"][j])


def test_scan_recovers_lag():
    rng = random.Random(2)
    recs = collect_warehouse_records(
        10, seed=30, cfg=_cfg(weeks=20, pipeline_delay=4),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop = scan_delivery_lag(recs)
    assert prop.decided == "promote"
    assert prop.lag == 4


def test_scan_rejects_on_base_delay():
    """Delay-1 control: must not invent a large lag."""
    rng = random.Random(3)
    recs = collect_warehouse_records(
        10, seed=31, cfg=_cfg(weeks=20, pipeline_delay=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop = scan_delivery_lag(recs)
    assert prop.lag <= 1 or prop.decided == "reject"


def test_pipe_beats_stale_on_arrival():
    """Load-bearing surface: predicting next week's arrived — hidden
    until it lands. The stale ridge learned lag-1; the pipe identity
    is exact at the true delay."""
    rng = random.Random(4)
    train = collect_warehouse_records(
        10, seed=40, cfg=_cfg(weeks=20, pipeline_delay=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    stale = RidgeWarehouse.fit(train)
    probe = collect_warehouse_records(
        8, seed=41, cfg=_cfg(weeks=20, pipeline_delay=4),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop = scan_delivery_lag(probe)
    lag = prop.lag if prop.decided == "promote" else 4
    pipe = PipeLagTransition.fit(probe, lag)
    ev = collect_warehouse_records(
        6, seed=42, cfg=_cfg(weeks=20, pipeline_delay=4),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    ms = mp = n = 0
    for r in ev:
        if r["next_arrived"] is None:
            continue
        real = RidgeWarehouse.to_bin(r["next_arrived"])
        ctx = {"ord_seq": r["ord_seq"]}
        ms += stale.next_bin(r, ctx) != real
        mp += pipe.next_bin(r, ctx) != real
        n += 1
    assert n > 0 and mp < ms
