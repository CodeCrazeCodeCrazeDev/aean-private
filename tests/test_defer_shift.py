"""Defer-under-shift gate mechanics (defer-shift-v1).

The gate's contract: stay silent in-distribution, defer to rules once
realized transitions consistently miss the residual forecast. These
tests pin the wiring without paying env-episode costs.
"""
import numpy as np
import torch
from types import SimpleNamespace

from belief import ResidualCusum
from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F, B = N_STATE_FIELDS, BINS_PER_FIELD


def _obs(bin_id: int = 3) -> torch.Tensor:
    return torch.tensor([[f * B + bin_id for f in range(F)]])


def test_cusum_silent_in_dist_fires_on_divergence():
    class MatchT:
        def next_bins(self, obs, a, p):
            return obs[0].numpy() - np.arange(F) * B
    class MissT:
        def next_bins(self, obs, a, p):
            return np.zeros(F, dtype=int)
    cu = ResidualCusum(drift_allowance=np.full(F, 0.10), h=2.0,
                       h_pool=float("inf"))
    o, n = _obs(3), _obs(3)
    for _ in range(8):
        assert not cu.update(MatchT(), o, 0, [0.0] * 4, n)
    assert not cu.shifted
    cu.reset()
    fired = [cu.update(MissT(), o, 0, [0.0] * 4, n)
             for _ in range(8)]
    assert cu.shifted and any(fired)
    # per-field hits carry field ids -- the shift is attributable
    assert {f for _, f in cu.hits} == set(range(F))


def _fake_env(action_record):
    """Minimal env surface: obs_tokens + the fields rules_policy and
    the month counter the gate logs hits against."""
    class FakeEnv:
        def __init__(self):
            self.state = SimpleNamespace(
                cash=1.0, burn=0.01, product_quality=0.9,
                revenue=0.0, team=3.0, churn=0.5, month=0)
        def obs_tokens(self):
            return _obs(3)
    return FakeEnv()


def test_gate_defers_to_rules_once_shifted():
    from scripts.defer_shift_probe import puct_defer_cusum

    class AlwaysMiss:
        def next_bins(self, obs, a, p):
            return np.zeros(F, dtype=int)

    calls = {"puct": 0}

    def fake_puct_factory(env):
        calls["puct"] += 1
        return 1, [0.1] * 4

    import scripts.defer_shift_probe as probe
    orig = probe.puct_search
    probe.puct_search = lambda model, **kw: fake_puct_factory
    try:
        policy = puct_defer_cusum(
            model=None, transition=AlwaysMiss(),
            allowance=np.full(F, 0.05), h=1.5)
        policy.reset()
        env = _fake_env(None)
        actions = [policy(env)[0] for _ in range(6)]
    finally:
        probe.puct_search = orig
    # every field misses every step -> shifted by ~step 2; deferred
    # steps return the rules action (WAIT=10), not the puct marker (1)
    assert 10 in actions and actions.index(10) < len(actions) - 1
    assert actions[-1] == 10          # still deferring at the end
    assert calls["puct"] < len(actions)   # deferral skips the search


def test_gate_does_not_defer_in_dist():
    from scripts.defer_shift_probe import puct_defer_cusum
    import scripts.defer_shift_probe as probe

    class MatchT:
        def next_bins(self, obs, a, p):
            return obs[0].numpy() - np.arange(F) * B

    probe_calls = {"n": 0}

    def fake_puct_factory(env):
        probe_calls["n"] += 1
        return 1, [0.1] * 4

    orig = probe.puct_search
    probe.puct_search = lambda model, **kw: fake_puct_factory
    try:
        policy = puct_defer_cusum(
            model=None, transition=MatchT(),
            allowance=np.full(F, 0.05), h=1.5)
        policy.reset()
        env = _fake_env(None)
        actions = [policy(env)[0] for _ in range(6)]
    finally:
        probe.puct_search = orig
    assert actions == [1] * 6 and probe_calls["n"] == 6
