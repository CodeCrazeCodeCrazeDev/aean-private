"""awi-mech-v22: three-way compound + lane-aware drift/leak scans."""
import random

from awi.pipeline import (classify_delivery,
                          scan_delivery_conditional_leaky,
                          scan_delivery_conditional_segments)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

W, S, THR = 26, 13, 18.0


def _probe(cfg, seed=30, n=14):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_cond_segments_detect_lane_masked_step():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR, delay_step_week=S,
                          delay_step_to=6, delay_jitter=1, seed=51)
    seg = scan_delivery_conditional_segments(
        _probe(cfg, seed=51), thr=THR, split_week=S, max_jitter=2)
    lo_p, lo_pair, lo_j, _ = seg["early"]
    hi_p, hi_pair, hi_j, _ = seg["late"]
    assert seg["drift"] is True
    assert lo_pair[0] == hi_pair[0]  # fast lane stable
    assert hi_pair[1] == lo_pair[1] + 1  # slow lane stepped


def test_cond_segments_clean_on_stationary_lanes():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR, delay_jitter=1,
                          seed=52)
    seg = scan_delivery_conditional_segments(
        _probe(cfg, seed=52), thr=THR, split_week=S, max_jitter=2)
    assert seg["drift"] is False


def test_cond_leaky_no_false_leak_on_jittered_lanes():
    # the pooled leaky scan false-fired here (v22 finding); the
    # lane-aware version must not
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR, delay_jitter=1,
                          seed=53)
    prop, pair, j, p, _ = scan_delivery_conditional_leaky(
        _probe(cfg, seed=53), thr=THR, max_jitter=2)
    assert p == 0.0 or prop.decided != "promote"


def test_classify_threeway_fires_union_or_subset():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_fast=2,
                          delay_fast_min=THR, delay_step_week=S,
                          delay_step_to=6, delay_jitter=1, seed=54)
    out = classify_delivery(_probe(cfg, seed=54), thr=THR,
                            split_week=S)
    got = set(out["flags"])
    assert "jitter" in got
    assert "leaky" not in got  # lane-aware suppression
    assert len(got & {"conditional", "drift"}) >= 1
