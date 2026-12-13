import random

from env.economy import EconomyConfig
from env.generation import SectorAxes
from scripts.defer_spec_jitter import (episode_worlds, jitter_axes,
                                       jitter_config, PROTECTED_CONFIG_FIELDS)


def test_axis_jitter_deterministic_bounded():
    axes = SectorAxes(0.2, 0.4, 0.6, 0.8)
    a = jitter_axes(axes, 0.25, random.Random(7))
    b = jitter_axes(axes, 0.25, random.Random(7))
    assert a == b
    for v in (a.capital_intensity, a.cycle_time, a.regulatory_load,
              a.network_effects):
        assert 0.01 <= v <= 0.99
    assert a != axes


def test_config_jitter_never_touches_protected_fields():
    cfg = EconomyConfig(starting_cash=1.2, salary_per_head=0.02,
                        tom_competitors=2, citizen_population=64,
                        horizon_months=24)
    upd = jitter_config(cfg, 0.25, random.Random(9))
    assert set(upd) == {"starting_cash", "salary_per_head",
                        "_cash_factor", "_salary_factor"}
    assert not (set(k for k in upd if not k.startswith("_")) &
                PROTECTED_CONFIG_FIELDS)


def test_episode_worlds_are_paired_and_seed_deterministic():
    cfg = EconomyConfig(starting_cash=1.0, salary_per_head=0.012)
    axes = [SectorAxes(0.2, 0.3, 0.4, 0.5), SectorAxes(0.6, 0.7, 0.2, 0.1)]
    x = episode_worlds(axes, cfg, 123, "combined", 0.25)
    y = episode_worlds(axes, cfg, 123, "combined", 0.25)
    z = episode_worlds(axes, cfg, 124, "combined", 0.25)
    assert x == y
    assert x != z
    assert len(x) == 2
    assert all(w[2]["starting_cash"] != 1.0 or w[2]["salary_per_head"] != 0.012
               for w in x)
