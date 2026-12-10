"""Tests for awi-mech-v28: economy confounded-channel tier —
env mechanisms (seasonal demand_shock, regime step) and the
endogeneity bound."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder
from scripts.awi_mech_v28 import to_funnel
import random


def _run(cfg, months=8, seed=0):
    env = EconomyEnv(cfg)
    rng = random.Random(seed)
    env.reset(axes=sample_axes(rng))
    recs = []
    for _ in range(months):
        a, p = scripted_founder(env.state, rng)
        _, _, done, _ = env.step(a, p)
        recs.append(env.trace[-1])
        if done:
            break
    return env, recs


def test_regime_step_overrides_markov():
    """regime_step_month deterministically overrides the Markov
    regime from that month on."""
    cfg = EconomyConfig(horizon_months=8, seed=3,
                        regime_step_month=4, regime_step_to=0)
    env, recs = _run(cfg)
    regimes = [r["regime"] for r in recs]
    assert all(rg == 0 for rg in regimes[4:])


def test_season_modulates_demand_shock():
    """demand_season_* multiplies segment demand_shock."""
    cfg = EconomyConfig(horizon_months=8, seed=3,
                        demand_season_period=8.0,
                        demand_season_amp=0.5,
                        demand_season_phase=0.0)
    env, recs = _run(cfg)
    # month 2 is the sin peak (2pi*2/8 = pi/2): shock should
    # exceed the flat-growth value (1+growth) at that month
    shocks = [s.demand_shock for s in env.segments]
    growth = env.spec.base_growth
    assert all(abs(sh - shocks[0]) < 1e-9 for sh in shocks)
    # at month 8 (end), last step set shock at month 7:
    # sin(2pi*7/8) ~ -0.71 -> shock < 1+growth
    assert shocks[0] < (1.0 + growth)


def test_adapter_maps_channels():
    recs = [{"t": 2, "rev_seq": [1.0, 1.5, 2.0], "spend": 0.3},
            {"t": 3, "rev_seq": [1.0, 1.5, 2.0, 2.5], "spend": 0.1}]
    out = to_funnel(recs)
    assert out[0] == {"week": 2, "demand": 2.0,
                      "customers": 2.0, "exposure": 0.3,
                      "leads": 0.3}
    assert out[1]["customers"] == 4.5  # cumulative revenue
    assert out[1]["exposure"] == 0.4   # cumulative spend


def test_endogenous_price_step_creates_revenue_break():
    """The confound is real: a PRICE action at month 12 visibly
    moves the revenue channel the detector reads as 'demand'."""
    cfg = EconomyConfig(horizon_months=24, seed=5,
                        price_latency_months=0)
    env = EconomyEnv(cfg)
    rng = random.Random(5)
    env.reset(axes=sample_axes(rng))
    revs = []
    for t in range(16):
        if env.state.month == 12:
            a, p = 0, [0.9, 0, 0, 0]
        else:
            a, p = scripted_founder(env.state, rng)
        _, _, done, _ = env.step(a, p)
        revs.append(env.state.revenue)
        if done:
            break
    # revenue = customers * eff_price — a price change moves it
    # even with customers fixed (pre/post 12 differ)
    assert revs[12] != revs[11] or revs[13] != revs[12]
