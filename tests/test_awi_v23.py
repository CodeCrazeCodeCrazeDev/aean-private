"""awi-mech-v23: cross-ontology detector transfer (economy -> window
matching via derived flow-pairs)."""
from awi.collect import collect_records
from awi.pipeline import economy_flow_pairs, scan_delivery_window
from env.economy import EconomyConfig

WAIT = lambda env: (10, [0.0] * 4)


def _econ(D, seed=10, n=6, policy=WAIT, explore=0.0):
    cfg = EconomyConfig(horizon_months=20, settle_delay_months=D)
    return collect_records(n, seed=seed * 1000 + 6000, horizon=20,
                           cfg=cfg, policy_fn=policy,
                           explore_frac=explore)


def test_adapter_shapes():
    eps = economy_flow_pairs(_econ(3))
    assert eps and all(set(ep) == {"O", "A"} for ep in eps)
    assert all(len(ep["O"]) == len(ep["A"]) for ep in eps)


def test_window_transfers_on_clean_channel():
    eps = economy_flow_pairs(_econ(3, seed=11))
    prop, j_hat, _ = scan_delivery_window(eps, max_jitter=3)
    assert prop.decided == "promote"
    assert prop.lag == 3


def test_window_no_false_lag_on_nolag():
    eps = economy_flow_pairs(_econ(1, seed=12))
    prop, j_hat, _ = scan_delivery_window(eps, max_jitter=3)
    # D=1 is a real lag — promote at lag 1 or defer, never a
    # fabricated larger lag
    assert prop.lag <= 1 or prop.decided != "promote"


def test_holey_channel_degrades_not_fakes():
    # founder policy creates skip/gated months -> holes in A; the
    # scan must not fabricate a confident promote on the broken
    # channel (defer/reject or off-lag argmin are both acceptable —
    # the claim is that it does NOT silently promote a wrong lag)
    eps = economy_flow_pairs(_econ(3, seed=13, policy=None,
                                   explore=0.5))
    prop, j_hat, _ = scan_delivery_window(eps, max_jitter=3)
    assert not (prop.decided == "promote" and prop.lag != 3)
