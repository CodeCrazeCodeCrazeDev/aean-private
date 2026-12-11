"""Tests for awi-mech-v8: relaxed relative-dip detection gate."""
import random

import pytest

from awi.pipeline import (scan_delivery_lag, scan_delivery_lag_relaxed,
                          relaxed_gate, RidgeWarehouse, PipeLagJitter)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)


def _cfg(weeks=24, **kw):
    return WarehouseConfig(weeks=weeks, seed=0, **kw)


def test_relaxed_gate_promotes_deterministic():
    """Exact identity still promotes under the relaxed gate."""
    recs = collect_warehouse_records(
        8, seed=100, cfg=_cfg(pipeline_delay=3),
        policy_fn=order_probe_policy(random.Random(9)),
        explore_frac=0.5)
    prop, j_hat = scan_delivery_lag_relaxed(recs)
    assert prop.decided == "promote"
    assert prop.lag == 3
    assert j_hat == 0


def test_relaxed_gate_localizes_jittered():
    """j=1 jitter: relaxed gate promotes/defers with argmin in
    support [D, D+j] — where the exact gate rejected."""
    recs = collect_warehouse_records(
        10, seed=101, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
        policy_fn=order_probe_policy(random.Random(10)),
        explore_frac=0.5)
    prop, j_hat = scan_delivery_lag_relaxed(recs)
    assert prop.decided in ("promote", "defer")
    assert 3 <= prop.lag <= 4
    assert j_hat >= 0


def test_relaxed_gate_rejects_shuffled():
    """Shuffled order->arrival correspondence destroys the dip."""
    recs = collect_warehouse_records(
        8, seed=102, cfg=_cfg(pipeline_delay=3),
        policy_fn=order_probe_policy(random.Random(11)),
        explore_frac=0.5)
    rng = random.Random(103)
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
    decided, d_star, ratio, _ = relaxed_gate(
        scan_delivery_lag(shuffled).scores)
    assert decided == "reject"


def test_gate_flat_scores_reject():
    """No dip at all (uniform scores) -> reject."""
    decided, d_star, ratio, _ = relaxed_gate({d: 10.0 for d in range(9)})
    assert decided == "reject"
    assert d_star == 0


def test_gate_dip_below_argmin_zero():
    """argmin at lag 0 can never promote (no delayed mechanism)."""
    scores = {0: 1.0, 1: 9.0, 2: 9.0, 3: 9.0}
    decided, _, _, _ = relaxed_gate(scores)
    assert decided == "reject"


def test_end_to_end_repaired_detection():
    """Relaxed detect -> jitter compose beats stale under j=1."""
    rng = random.Random(12)
    train = collect_warehouse_records(
        10, seed=110, cfg=_cfg(pipeline_delay=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    stale = RidgeWarehouse.fit(train)
    probe = collect_warehouse_records(
        12, seed=111, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
        policy_fn=order_probe_policy(rng), explore_frac=0.5)
    prop, j_hat = scan_delivery_lag_relaxed(probe)
    assert prop.decided in ("promote", "defer")
    det = PipeLagJitter.fit(probe, prop.lag, j_hat)
    ev = collect_warehouse_records(
        8, seed=112, cfg=_cfg(pipeline_delay=3, delay_jitter=1),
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
