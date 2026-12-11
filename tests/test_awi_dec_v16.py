"""Tests for awi-dec-v16: the composed mechanism-aware arm —
dispatch precedence, uplift-sized anticipation, and the
runner-up-axis hedge."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from env.funnel import FunnelConfig, FunnelEnv
from scripts.awi_dec_v16 import Arm, CELLS, run_arm


def _cfg(**over):
    return FunnelConfig(weeks=30, **{**{
        "demand_mu": 20.0, "demand_sd": 2.0,
        "pipeline_delay": 2, "lead_cost": 2.0,
        "signup_value": 6.0, "start_cash": 400.0}, **over})


def _drive(arm, cfg, episodes, seed=7):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    arm.ep_log = []
    for _ in range(episodes):
        env.reset()
        arm.new_episode()
        arm.ep_log.append((arm.family, arm.break_det))
        for _ in range(cfg.weeks):
            _, _, done, rec = env.step(arm.order(env))
            arm.observe(rec)
            if done:
                break
    return arm


def test_dispatch_season_outranks_break():
    """A pure sinusoid cell must dispatch season, not the break
    family a half-cycle could mimic."""
    cfg = _cfg(demand_season_amp=0.5, demand_season_period=8.0)
    arm = _drive(Arm("aware", cfg, 1), cfg, episodes=4)
    assert arm.family == "season"
    assert arm.season is not None and arm.season[3] == 8.0


def test_dispatch_adstock_maintenance():
    cfg = _cfg(demand_mu=12.0, exposure_decay=0.9,
               exposure_threshold=200.0, exposure_mu_hi=30.0)
    arm = _drive(Arm("aware", cfg, 1), cfg, episodes=4)
    assert arm.family == "adstock"
    d_hat, K, r_star, sustain = arm.adstock
    assert 0.85 <= d_hat <= 0.95 and sustain is True


def test_uplift_sized_overbook_binds_forecast_not_est():
    """Regression: a 2x-est overbook overshot a 20->30 step to
    -62/ep; the overbook must be sized to the forecast level."""
    cfg = _cfg(demand_step_week=10, demand_step_mu=30.0)
    arm = _drive(Arm("aware", cfg, 1), cfg, episodes=4)
    assert arm.family == "time_step"
    kind, b, b_c, mu_hi_hat = arm.break_det
    assert mu_hi_hat is not None
    # forecast level ~30, not 2x est (~40-88)
    assert 24.0 <= mu_hi_hat <= 36.0


def test_runner_up_customers_hedge_recorded():
    """On a time_step dispatch the customers-axis break is stored
    as a cost-free adoption clock (misattribution hedge)."""
    cfg = _cfg(demand_mu=12.0, demand_threshold=40.0,
               demand_mu_hi=30.0)
    arm = _drive(Arm("aware", cfg, 1), cfg, episodes=6)
    breaks = [det for fam, det in arm.ep_log
              if fam in ("threshold", "time_step")]
    assert breaks, f"never dispatched break family: {arm.ep_log}"
    kinds = {det[0] for det in breaks}
    assert kinds <= {"threshold", "time_step"}
    for det in breaks:
        if det[0] == "time_step":
            assert det[2] is None or det[2] > 0


def test_aware_beats_blind_on_scored_cells():
    """End-to-end: the composed arm earns >0 on every scored
    family cell at smoke scale and never dies more than blind."""
    for lab in ("threshold_k40", "season_p8_a05"):
        cfg = _cfg(**CELLS[lab])
        a_rew, _, a_die = run_arm(cfg, "aware", 9101, 4, 1)
        b_rew, _, b_die = run_arm(cfg, "blind", 9101, 4, 1)
        assert sum(a_rew) - sum(b_rew) > 0
        assert a_die <= b_die
