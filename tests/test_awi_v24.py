"""awi-mech-v24: masked window-matching under holey derived arrival
channels."""
from awi.collect import collect_records
from awi.pipeline import (economy_flow_pairs,
                          scan_delivery_window_masked)
from env.economy import EconomyConfig

WAIT = lambda env: (10, [0.0] * 4)


def _econ(D, seed=10, n=6, policy=WAIT, explore=0.0):
    cfg = EconomyConfig(horizon_months=20, settle_delay_months=D)
    return collect_records(n, seed=seed * 1000 + 6000, horizon=20,
                           cfg=cfg, policy_fn=policy,
                           explore_frac=explore)


def test_masked_exact_lag_clean_channel():
    eps = economy_flow_pairs(_econ(3, seed=11))
    prop, j_hat, scored, _ = scan_delivery_window_masked(eps,
                                                       max_jitter=3)
    assert prop.decided == "promote" and prop.lag == 3


def test_masked_repairs_holey_channel():
    # the v23 failure cell: founder policy, true lag 3 — masked
    # matcher must promote at 3 (or defer honestly), never at a
    # wrong lag
    eps = economy_flow_pairs(_econ(3, seed=13, policy=None,
                                   explore=0.5))
    prop, j_hat, scored, _ = scan_delivery_window_masked(eps,
                                                       max_jitter=3)
    assert prop.lag == 3 or prop.decided != "promote"


def test_masked_no_phantom_jitter():
    # v23's false flag: t12 d2 founder promoted (2,3) — masked
    # matcher must not fabricate jitter on a stationary cell
    eps = economy_flow_pairs(_econ(2, seed=12, policy=None,
                                   explore=0.5))
    prop, j_hat, scored, _ = scan_delivery_window_masked(eps,
                                                       max_jitter=3)
    assert not (prop.decided == "promote" and j_hat > 0)


def test_mask_absent_is_backward_compatible():
    # episodes without M behave identically to unmasked matching
    eps = [{"O": [0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            "A": [0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0]}]
    prop, j_hat, scored, _ = scan_delivery_window_masked(
        eps, max_jitter=2, min_scored=1)
    assert prop.decided == "promote" and prop.lag == 3


def test_evidence_floor_defers():
    # heavy mask -> too few verifiable orders -> defer, not promote
    eps = [{"O": [1.0] * 8,
            "A": [0.0] * 3 + [1.0] * 5,
            "M": [False] * 6 + [True] * 2}]
    prop, j_hat, scored, _ = scan_delivery_window_masked(eps,
                                                       max_jitter=2)
    assert prop.decided != "promote"
