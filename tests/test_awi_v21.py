"""awi-mech-v21: unified mechanism-class detector."""
import random

from awi.pipeline import classify_delivery
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

W, S, THR = 26, 13, 18.0


def _probe(cfg, seed=30, n=14):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def _flags(cfg, seed=30):
    return classify_delivery(_probe(cfg, seed=seed),
                             thr=THR, split_week=S)["flags"]


def test_stationary_class():
    assert _flags(WarehouseConfig(weeks=W, pipeline_delay=3)) == \
        ["stationary"]


def test_jitter_class():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=3,
                               delay_jitter=1, seed=41), seed=41)
    assert "jitter" in f and "leaky" not in f


def test_conditional_class():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=5,
                               delay_fast=2, delay_fast_min=THR,
                               seed=42), seed=42)
    assert "conditional" in f and "latent" not in f


def test_latent_class():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=3,
                               delay_lane_options=(2, 5), seed=43),
               seed=43)
    assert "latent" in f and "conditional" not in f


def test_drift_class():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=3,
                               delay_step_week=S, delay_step_to=5),
               seed=44)
    assert "drift" in f


def test_leaky_class():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=3,
                               drop_prob=0.3, seed=45), seed=45)
    assert "leaky" in f


def test_compound_step_jitter():
    f = _flags(WarehouseConfig(weeks=W, pipeline_delay=3,
                               delay_step_week=S, delay_step_to=5,
                               delay_jitter=1, seed=46), seed=46)
    assert "drift" in f
