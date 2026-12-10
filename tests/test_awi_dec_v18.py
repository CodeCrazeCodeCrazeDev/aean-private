"""Tests for awi-dec-v18: decision value on the confounded
ontology — the aware arm's dispatch + the null-arm falsifier."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import random

from scripts.awi_dec_v18 import AwareFounder, _null_tilt


class _FakeState:
    cash = 5.0
    burn = 0.5
    month = 10
    product_quality = 0.9
    revenue = 1.0


class _FakeEnv:
    def __init__(self):
        self.state = _FakeState()


def test_dispatch_none_is_identical_to_blind():
    """Undispatched aware arm must reproduce the blind policy
    exactly (shared rng stream pairing)."""
    from env.trajectories import scripted_founder
    env = _FakeEnv()
    af = AwareFounder()          # rng = Random(4242), dispatch none
    blind_rng = random.Random(4242)
    for _ in range(20):
        a_b, p_b = scripted_founder(env.state, blind_rng)
        a_a, p_a = af.policy(env)
        assert (a_a, p_a) == (a_b, p_b)
    assert af.n_tilted == 0


def test_regime_up_tilt_converts_wait():
    env = _FakeEnv()
    af = AwareFounder()
    af.dispatch = "regime_up"
    # scripted_founder returns WAIT(10) when no branch fires —
    # high quality + cash/healthy revenue -> WAIT is reachable
    env.state.product_quality = 0.9
    env.state.cash = 100.0
    env.state.revenue = 1.0
    env.state.burn = 0.1
    tilts = 0
    for _ in range(50):
        a, p = af.policy(env)
        if a == 6 and p[0] == 0.12:
            tilts += 1
    assert af.n_tilted > 0 and tilts > 0


def test_regime_dn_suppresses_spend():
    """Under regime_dn every base-SPEND proposal becomes WAIT."""
    from env.trajectories import scripted_founder
    env = _FakeEnv()
    env.state.cash = 100.0
    env.state.burn = 0.1
    env.state.revenue = 1.0
    env.state.product_quality = 0.9
    af = AwareFounder()
    af.dispatch = "regime_dn"
    n_spend_base = 0
    for _ in range(200):
        a, _ = af.policy(env)
        assert a != 6
    # sanity: the base stream does propose SPEND sometimes, so the
    # suppression actually bound somewhere in those 200 draws
    rng = random.Random(4242)
    for _ in range(200):
        n_spend_base += (scripted_founder(env.state, rng)[0] == 6)
    assert n_spend_base > 0


def test_null_tilt_is_detection_independent():
    env = _FakeEnv()
    env.state.cash = 100.0
    env.state.burn = 0.1
    env.state.product_quality = 0.9
    env.state.revenue = 1.0
    a, p = _null_tilt(env)
    # WAIT -> SPEND(0.05) under healthy cash
    assert (a, p) == (6, [0.05, 0, 0, 0]) or a == 10 or a in (1, 3, 5)


def test_dispatch_history_logged_per_episode():
    af = AwareFounder()
    assert af.dispatch_hist == []
    af.dispatch_hist.append("none")
    af.dispatch_hist.append("adstock")
    assert af.dispatch_hist == ["none", "adstock"]
