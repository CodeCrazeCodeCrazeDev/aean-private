"""awi-mech-v14: order-size-conditional delay."""
import random

from awi.pipeline import (scan_delivery_window_conditional,
                          PipeLagConditional, to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W, THR = 26, 18.0


def _probe(cfg, seed=30, n=12):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_conditional_env_books_lanes():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR, demand_mu=0, demand_sd=0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=0.0)
    # week 2: big order 25 -> lands wk4; week 3: small order 8 -> wk8
    for w in range(W):
        env.step(25.0 if w == 2 else 8.0 if w == 3 else 0.0)
    traj = env.trajectory
    assert traj[4]["arrived"] == 25.0
    assert traj[8]["arrived"] == 8.0


def test_cond_scan_recovers_lanes():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=5,
                                  delay_fast=2, delay_fast_min=THR))
    prop, pair, _jh, _ = scan_delivery_window_conditional(recs, thr=THR)
    assert prop.decided in ("promote", "defer")
    assert pair == (2, 5)


def test_cond_scan_rejects_uniform():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3), seed=31)
    prop, pair, _jh, _ = scan_delivery_window_conditional(recs, thr=THR)
    assert pair[0] == pair[1] or prop.decided != "promote"


def test_pipe_conditional_predicts():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR)
    recs = _probe(cfg, seed=32)
    arm = PipeLagConditional.fit(recs, 2, 5, THR)
    miss = [arm.next_bin(r, {"ord_seq": r["ord_seq"]})
            != to_arrived_bin(r["next_arrived"]) for r in recs
            if r.get("next_arrived") is not None]
    assert sum(miss) / len(miss) < 0.05
