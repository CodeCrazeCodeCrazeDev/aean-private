"""awi-mech-v20: broken conservation — delivery drops."""
import random

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_leaky, to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W = 26


def _probe(cfg, seed=30, n=12):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_drop_env_leaks_orders():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, drop_prob=1.0,
                          demand_mu=0, demand_sd=0, seed=7)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=0.0)
    for w in range(W):
        env.step(10.0 if w == 2 else 0.0)
    # p=1.0: nothing ever lands
    assert all(rec["arrived"] == 0.0 for rec in env.trajectory)


def test_leaky_scan_recovers_lag_and_p():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, drop_prob=0.3,
                          seed=5)
    recs = _probe(cfg, seed=31)
    prop, j_hat, p_hat, _ = scan_delivery_window_leaky(recs)
    assert prop.lag == 3
    # p_hat is the least-leakage allowance needed to get under the
    # promote threshold — a noisy lower bound on true p (0.3 here):
    # the claim is that SOME leakage is needed, not the exact rate
    assert p_hat > 0.0


def test_leaky_scan_no_false_leak_on_clean():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3), seed=32)
    prop, j_hat, p_hat, _ = scan_delivery_window_leaky(recs)
    # parsimony: least-leakage explanation wins on clean data
    assert p_hat == 0.0


def test_leaky_scan_no_false_leak_on_jitter():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_jitter=1, seed=9), seed=33)
    prop, j_hat, p_hat, _ = scan_delivery_window_leaky(recs,
                                                     max_jitter=2)
    # jitter explains the support without invoking drops
    assert p_hat == 0.0
    assert j_hat >= 1 or prop.decided != "promote"


def test_whole_scan_residual_floor_tracks_p():
    # the order-side leak shows as an elevated best-residual on the
    # plain scan even when the true lag argmins
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  drop_prob=0.3, seed=11), seed=34)
    prop, j_hat, grid = scan_delivery_window(recs)
    best = min(grid.values())
    assert best > 0.05  # cannot fully match — mass leaks
