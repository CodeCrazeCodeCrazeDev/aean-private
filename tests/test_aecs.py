"""AECS decision core + service-business env + A/B/C bench tests."""

import math
import random

import pytest

from aean.aecs import ActionCandidate, choose, cvar
from env.service_business import (ServiceConfig, ServiceEnv, ServiceWorld,
                                  sample_world, WAIT, INVESTIGATE, ACQUIRE,
                                  RETAIN, SHUTDOWN)
from eval import aecs_bench


def test_cvar_tail_mean():
    # worst 5% of 20 samples = worst 1 -> CVaR95 = max
    losses = [float(i) for i in range(20)]
    assert cvar(losses) == 19.0
    # n=100 -> worst 5 averaged
    losses = [float(i) for i in range(100)]
    assert cvar(losses) == sum(range(95, 100)) / 5
    assert cvar([]) == 0.0


def test_choose_argmax_with_risk_and_voi():
    safe_high = ActionCandidate("safe_high", expected_value=100.0)
    risky = ActionCandidate("risky", expected_value=150.0,
                            losses=[0.0] * 19 + [500.0])
    info = ActionCandidate("info", expected_value=50.0, voi=80.0)
    rec = choose([safe_high, risky, info], lam=1.0, beta=1.0)
    # risky: 150 - cvar(500)= -350 ; info: 50 + 80 = 130 ; safe: 100
    assert rec["action"] == "info"
    assert rec["ranking"][0]["action"] == "info"


def test_choose_excludes_unsafe_and_is_deterministic():
    bad = ActionCandidate("bad", expected_value=1e9, authorized=False)
    poor = ActionCandidate("poor", expected_value=-5.0, feasible=False)
    ok = ActionCandidate("ok", expected_value=1.0)
    rec = choose([bad, poor, ok])
    assert rec["action"] == "ok"
    assert choose([ok, bad, poor])["action"] == "ok"  # tie-break stable
    none = choose([bad, poor])
    assert none["action"] is None and none["reason"] == "no_safe_action"


def test_irreversible_penalty_and_lam_beta():
    irr = ActionCandidate("irr", expected_value=10.0, reversible=False,
                          irreversible_penalty=8.0)
    rev = ActionCandidate("rev", expected_value=9.0)
    assert choose([irr, rev], lam=0.0, beta=0.0)["action"] == "rev"
    # with enough VoI the irreversible action can still win if safe
    irr.voi = 20.0
    assert choose([irr, rev], lam=0.0, beta=1.0)["action"] == "irr"


def test_env_accounting_no_negative_cash_and_delay():
    cfg = ServiceConfig(months=6, start_cash=500.0, fixed_cost=400.0,
                        payment_delay=2)
    world = ServiceWorld(demand_rate=10.0, conv=0.2, cac_eff=0.01,
                         churn=0.05)
    env = ServiceEnv(world, cfg, random.Random(1))
    env.step(ACQUIRE, 0.5)
    env.step(WAIT)
    env.step(WAIT)
    s = env.state
    assert s.cash >= 0.0
    # receipts for month-1 revenue must not have landed before t=3
    assert all(land > 1 for land, _ in s.pending_receipts) or \
        not s.pending_receipts


def test_env_shutdown_terminal_and_insolvency_counted():
    cfg = ServiceConfig(months=12, start_cash=100.0, fixed_cost=900.0)
    world = sample_world(random.Random(3))
    env = ServiceEnv(world, cfg, random.Random(3))
    env.step(WAIT)  # fixed_cost 900 > cash 100 -> insolvency
    assert env.state.insolvency_events >= 1
    assert env.state.cash >= 0.0


def test_bench_smoke_runs_all_arms_paired():
    res = aecs_bench.run(n_worlds=2, months=6, seed=11, smoke=True)
    assert res["simulated"] is True
    assert set(res["arms"]) == {"A_rules", "B_mpc", "C_aecs"}
    for arm, m in res["arms"].items():
        assert len(m["terminals"]) == 2
        assert m["mean_terminal"] == pytest.approx(
            sum(m["terminals"]) / 2)
        assert "mean_regret_vs_oracle" in m
    assert "oracle_mean_terminal" in res


def test_bench_deterministic_same_seed():
    r1 = aecs_bench.run(n_worlds=1, months=4, seed=5, smoke=True)
    r2 = aecs_bench.run(n_worlds=1, months=4, seed=5, smoke=True)
    assert r1["arms"]["C_aecs"]["terminals"] == \
        r2["arms"]["C_aecs"]["terminals"]


def test_advisory_is_l1_draft_only_no_authority():
    from aean.aecs import advisory
    rec = choose([ActionCandidate("wait", expected_value=10.0),
                  ActionCandidate("launch", expected_value=50.0,
                                  losses=[0.0] * 19 + [200.0])],
                 lam=1.0, beta=1.0)
    adv = advisory(rec, evidence_refs=["ev-1"], context={"venture": "v1"})
    assert adv["contract"] == "aecs-advisory-v1"
    assert adv["autonomy_level"] == "L1_draft_only"
    assert adv["disposition"] == "review"
    assert adv["recommended_action"] == rec["action"]
    assert len(adv["ranking"]) == 2
    for field in ("authority_granted", "action_authorized",
                  "external_actions_authorized", "new_spending_authorized",
                  "payment_authorized"):
        assert adv[field] is False
    assert adv["choose_receipt_sha256"]
    assert adv["evidence_refs"] == ["ev-1"]


def test_advisory_abstains_when_no_safe_action():
    from aean.aecs import advisory
    rec = choose([ActionCandidate("x", authorized=False)])
    adv = advisory(rec)
    assert adv["disposition"] == "abstain"
    assert adv["recommended_action"] is None
    assert adv["reason"] == "no_safe_action"


def test_advisory_rejects_non_dict_and_is_deterministic():
    from aean.aecs import advisory
    with pytest.raises(TypeError):
        advisory(["not", "a", "dict"])
    rec = choose([ActionCandidate("a", expected_value=1.0)])
    assert advisory(rec)["choose_receipt_sha256"] == \
        advisory(rec)["choose_receipt_sha256"]


def test_choose_treats_nonfinite_score_as_unsafe():
    """NaN score sorts arbitrarily and could otherwise WIN argmax; an
    unmeasurable score is unsafe — ranks below finite candidates and
    yields no_safe_action when nothing measurable remains."""
    import math
    safe = ActionCandidate("safe", expected_value=100.0)
    broken = ActionCandidate("broken",
                             expected_value=float("nan"))
    rec = choose([safe, broken], lam=1.0, beta=1.0)
    assert rec["action"] == "safe"
    rec2 = choose([broken], lam=1.0, beta=1.0)
    assert rec2["action"] is None and rec2["reason"] == "no_safe_action"
    # and the raw score never reaches the receipt as a confident number
    assert not math.isfinite(rec2["ranking"][0]["score"])
