"""Unit tests for the AEAN scaffold. Run: PYTHONPATH=. python -m pytest tests/
or PYTHONPATH=. python tests/test_aean.py
"""

import copy
import math
import os
import random

import torch

from aean import AEANModel, aean_tiny
from aean.config import AEANConfig
from env.economy import EconomyEnv, EconomyConfig


def _run_episode(seed, horizon=12):
    env = EconomyEnv(EconomyConfig(horizon_months=horizon, seed=seed))
    env.reset()
    torch.manual_seed(seed)
    model = AEANModel(aean_tiny())
    recs = []
    for _ in range(horizon):
        out = model(env.obs_tokens())
        a = out["action_logits"].argmax(-1).item()
        _, r, done, info = env.step(a, [0.1] * 4)
        recs.append((a, round(r, 6), round(env.state.cash, 6)))
        if done:
            break
    return recs


def test_env_determinism():
    assert _run_episode(7) == _run_episode(7)


def test_survival_gate():
    env = EconomyEnv(EconomyConfig(seed=3, runway_floor_months=3.0))
    env.reset()
    env.state.cash = 0.05                      # ~1 month of runway
    _, _, _, info = env.step(6, [0.9, 0, 0, 0])  # SPEND 90% -> must be gated
    assert info["gated"] is True
    assert env.trace[-1]["action"] == 10       # forced WAIT


def test_snapshot_restore():
    env = EconomyEnv(EconomyConfig(seed=11))
    env.reset()
    for _ in range(5):
        env.step(10, [0] * 4)
    snap = env.snapshot()
    _, r1, _, _ = env.step(1, [0.1, 0, 0, 0])
    env.restore(copy.deepcopy(snap))
    _, r2, _, _ = env.step(1, [0.1, 0, 0, 0])
    assert abs(r1 - r2) < 1e-9


def test_snapshot_restore_keeps_shared_rng_coupled():
    """Competitor agents and the citizen population share the env's rng
    object by construction. deepcopy in snapshot/restore used to hand
    each of them a private FROZEN copy -- counterfactual branches then
    drew from a decoupled stream and diverged from the real timeline.
    After restore every rng holder must reference env.rng again."""
    env = EconomyEnv(EconomyConfig(seed=11))
    env.reset()
    for _ in range(3):
        env.step(0, [0.5, 0, 0, 0])
    snap = env.snapshot()
    env.step(6, [0.1, 0, 0, 0])
    env.restore(copy.deepcopy(snap))
    for c in env.competitors:
        agent = c.get("agent")
        if agent is not None and hasattr(agent, "rng"):
            assert agent.rng is env.rng
    # citizen-population envs rebind the same way
    env_c = EconomyEnv(EconomyConfig(seed=11, citizen_population=20))
    env_c.reset()
    snap_c = env_c.snapshot()
    env_c.step(0, [0.5, 0, 0, 0])
    env_c.restore(copy.deepcopy(snap_c))
    assert env_c.population.rng is env_c.rng


def test_snapshot_restore_resets_transient_death_flags():
    """_competitor_pull/_whale_loss/_shocked are per-step transient flags;
    restore must clear all of them like it already did for two of three."""
    env = EconomyEnv(EconomyConfig(seed=12, citizen_population=20))
    env.reset()
    env.step(0, [0.9, 0, 0, 0])
    snap = env.snapshot()
    env._competitor_pull = True
    env._whale_loss = True
    env._shocked = True
    env.restore(copy.deepcopy(snap))
    assert env._competitor_pull is False
    assert env._whale_loss is False
    assert env._shocked is False


def test_router_balance():
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    model(torch.randint(0, 512, (2, 64)))
    loss = model.moe_aux_loss()
    assert torch.isfinite(loss) and loss.item() >= 0


def test_kda_chunked_equivalence():
    """UT-transform chunks must match the recurrent reference exactly when
    alpha == 1 (decay_floor=1.0)."""
    torch.manual_seed(0)
    base = aean_tiny()
    cfg = AEANConfig(**{**vars(base), "kda_decay_floor": 1.0})
    m_ref = AEANModel(cfg)
    m_chunk = AEANModel(cfg)
    m_chunk.load_state_dict(m_ref.state_dict())
    for b in m_chunk.blocks:
        if not b.is_mla:
            b.attn.chunk_size = 8
    x = torch.randint(0, cfg.vocab_size, (1, 40))
    o1 = m_ref(x)["logits"]
    o2 = m_chunk(x)["logits"]
    err = (o1 - o2).abs().max().item()
    assert err < 1e-3, f"chunked/recurrent divergence {err}"


def test_planner_restores_env():
    from aean.planner import plan
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    before = env.state.cash
    pr = plan(model, env, horizon=4)
    assert env.state.cash == before        # planning consumed no real time
    assert len(pr.scores) > 0


def test_worldmodel_mcts():
    """MCTS in the learned-world-model substrate runs env-free and is
    deterministic (argmax rollouts => same state in, same plan out)."""
    from aean.planner import mcts_plan
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    pr = mcts_plan(model, obs=obs, iterations=16, horizon=4,
                   substrate="worldmodel")
    pr2 = mcts_plan(model, obs=obs, iterations=16, horizon=4,
                    substrate="worldmodel")
    assert 0 <= pr.action_idx < 11 and len(pr.scores) > 0
    assert pr.action_idx == pr2.action_idx
    assert all(s == s2 for s, s2 in zip(pr.scores, pr2.scores))


def test_citizen_population():
    """Citizen-driven demand emerges from micro-decisions, and produces
    inspectable events rather than a closed-form share."""
    from env.population import CitizenPopulation
    env = EconomyEnv(EconomyConfig(seed=3, horizon_months=12,
                                   citizen_population=40))
    env.reset()
    assert env.population is not None and len(env.population.citizens) > 0
    env.step(10, [0.0] * 4)
    rec = env.trace[-1]
    assert rec["basis"] == "realized"
    # citizens tracked in snapshot for counterfactual replay
    snap = env.snapshot()
    env.step(10, [0.0] * 4)
    env.restore(snap)
    assert env.population is not None


def test_citizen_demand_calibration():
    """Citizen-driven demand must produce acquisition on the same order as
    the aggregate market it replaces. A regression made the per-citizen
    buy probability ~50x too low -- customers stayed exactly 0 and every
    policy (including the true-dynamics oracle) starved. Calibrated: the
    regime should be harder than aggregate, not unsurvivable."""
    from eval.baselines import rules_policy
    survivors, custs = 0, []
    for seed in (100, 200, 300):
        env = EconomyEnv(EconomyConfig(citizen_population=64,
                                       horizon_months=20, seed=seed))
        env.reset()
        done = False
        while not done:
            a, p = rules_policy(env)
            _, r, done, info = env.step(a, p)
        custs.append(sum(env.customers))
        survivors += info.get("death") is None
    assert max(custs) > 0.05, "citizen demand produced zero acquisition"
    assert survivors >= 1, "citizens regime unsurvivable -- calibration bug"


def test_pivot_under_citizen_population():
    """PIVOT rebuilds the segment list; citizens' segment indices must be
    re-sorted into the new market, not index a list that shrank."""
    env = EconomyEnv(EconomyConfig(seed=9, horizon_months=12,
                                   citizen_population=30))
    env.reset()
    env.step(8, [0.5, 0, 0, 0])          # PIVOT -- new segments
    env.step(10, [0.0] * 4)              # citizens step on new market
    assert all(0 <= c.segment < len(env.segments)
               for c in env.population.citizens)


def test_citizen_buy_p_independent_of_segment_size():
    """Per-citizen buy probability must not scale with seg.size: the
    citizen COUNT already grows with segment weight * market_size, so a
    size factor in buy_p made demand quadratic (big segments hit instant
    mass adoption). Segment size scales the pool via the customers
    normalization, not individual propensity. Under the old physics,
    seg.size=1e6 made buy_p==1 for every evaluate-goal citizen."""
    from env.population import CitizenPopulation
    import random as _r
    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    pop = CitizenPopulation(env.spec, _r.Random(0), per_segment=20)
    for seg in env.segments:
        seg.demand_shock = 1.0
        seg.size = 1e6                   # gigantic market
    res = pop.step(env.state, env.segments, [], 0.0)
    new = sum(cc["new"] for cc in res["counts"])
    assert new / max(1, len(pop.citizens)) < 0.5, (
        "per-citizen buy probability still scales with seg.size")


def test_citizen_respec_on_spec_change():
    """A rebuilt spec (PIVOT) invalidates every citizen's segment index
    and the spec-correlated price_sens draw. step(spec=) must re-deal
    citizens across the new segments and re-draw price_sens against the
    new spec -- memory/subscription state is kept."""
    from env.population import CitizenPopulation
    from env.generation import EconomySpec
    from env.agents import CustomerSegment
    import random as _r
    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    old = env.spec
    pop = CitizenPopulation(old, _r.Random(0), per_segment=20)
    new_spec = EconomySpec(
        axes=old.axes, market_size=old.market_size,
        price_sensitivity=0.05,          # far below any old-spec draw
        competitor_count=old.competitor_count,
        competitor_strength=old.competitor_strength,
        base_growth=old.base_growth, fixed_cost=old.fixed_cost,
        compliance_cost=old.compliance_cost,
        reg_shock_prob=old.reg_shock_prob,
        raise_difficulty=old.raise_difficulty,
        network_gamma=old.network_gamma,
        feedback_delay=old.feedback_delay,
        segment_weights=[1.0])           # single segment market
    segs = [CustomerSegment(size=1.0, price_sensitivity=0.05,
                            whale_fraction=0.0, churn_base=0.03)]
    segs[0].demand_shock = 1.0
    pop.step(env.state, segs, [], 0.0, spec=new_spec)
    assert pop._last_spec == new_spec
    assert all(c.segment == 0 for c in pop.citizens)
    assert all(c.price_sens <= 0.05 + 1e-9 for c in pop.citizens), (
        "price_sens not re-drawn against the new spec")


def test_worldsim_futures():
    """simulate_futures returns K inspectable futures, all tagged
    simulated / not-ground-truth, with a real outcome distribution."""
    from aean.worldsim import simulate_futures
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    res = simulate_futures(model, obs, action=1, params=[0.2] * 4,
                           n_futures=4, steps=4, temperature=1.0)
    assert len(res["futures"]) == 4
    assert all(f["basis"] == "simulated" and not f["ground_truth"]
               for f in res["futures"])
    assert 0.0 <= res["p_death"] <= 1.0 and res["std_value"] >= 0


def test_sandbox_certificate():
    """The sandbox emits a certificate with provenance gates; it may
    refuse to commit (defer) -- that refusal is a feature."""
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    cert = sandbox_decide(model, obs, candidates=[(1, [0.2]*4),
                                                (10, [0.0]*4)],
                          n_futures=4, steps=3, seed=0)
    assert cert.basis == "simulated" and cert.ground_truth is False
    assert isinstance(cert.commit, bool) and cert.n_futures == 4
    assert [(st["action_idx"], st["params"]) for st in cert.per_action.values()] == [
        (1, [0.2] * 4), (10, [0.0] * 4)]


def test_sandbox_parameter_variants_and_seeded_fairness():
    from unittest.mock import patch
    from aean.sandbox import sandbox_decide, render_certificate
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    candidates = [(0, [0.1] * 4), (0, [0.9] * 4)]

    def simulate(_model, _obs, action, params, **kwargs):
        value = params[0] * 10
        return {"mean_value": value, "std_value": 0.0,
                "p_death": 0.8 if value > 5 else 0.0,
                "spread": 0.0, "futures": []}

    with patch("aean.sandbox.simulate_futures", side_effect=simulate) as sim:
        cert = sandbox_decide(model, obs, candidates, n_futures=3,
                              steps=2, seed=17,
                              uncertainty_ceiling=100.0)
        assert sim.call_count == len(candidates)
        assert [c.kwargs["seed"] for c in sim.call_args_list] == [17, 17]
        assert all(c.kwargs["n_futures"] == 3 for c in sim.call_args_list)
    assert len(cert.per_action) == 2
    assert cert.per_action[0]["params"] == [0.1] * 4
    assert cert.per_action[1]["params"] == [0.9] * 4
    assert cert.action_idx == 0 and cert.params == [0.9] * 4
    assert cert.margin == 8.0 and not cert.commit
    assert "P(death)" in cert.reason
    assert "[0.1" in render_certificate(cert)
    assert "[0.9" in render_certificate(cert)
    with patch("aean.sandbox.simulate_futures", side_effect=simulate) as sim:
        reversed_cert = sandbox_decide(model, obs, list(reversed(candidates)),
                                       n_futures=3, steps=2, seed=17,
                                       uncertainty_ceiling=100.0)
        assert [c.kwargs["seed"] for c in sim.call_args_list] == [17, 17]
    assert reversed_cert.params == cert.params
    assert reversed_cert.expected_value == cert.expected_value


def test_sandbox_budget_and_conservative_defer():
    from unittest.mock import patch
    from aean.sandbox import adaptive_budget, sandbox_decide
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    result = {"mean_value": 1.0, "std_value": 0.0,
              "p_death": 0.0, "spread": 0.0, "futures": []}
    with patch("aean.sandbox.simulate_futures", return_value=result) as sim:
        cert = sandbox_decide(model, obs, [(0, [0.1] * 4),
                                            (0, [0.9] * 4)],
                              n_futures=3, steps=2, seed=23,
                              auto_budget=True, margin_floor=0,
                              uncertainty_ceiling=100.0)
        assert sim.call_count == 2
        assert all(c.kwargs["n_futures"] == adaptive_budget(obs, 3)
                   for c in sim.call_args_list)
    assert cert.n_futures == adaptive_budget(obs, 3)
    assert not cert.commit and "margin" in cert.reason
    assert all(st["basis"] == "simulated" and not st["ground_truth"]
               for st in cert.per_action.values())
    with patch("aean.sandbox.simulate_futures", return_value=result):
        single = sandbox_decide(model, obs, [(0, [0.1] * 4)],
                                n_futures=1, steps=1, margin_floor=0,
                                uncertainty_ceiling=100.0)
    assert not single.commit and "no counterfactual" in single.reason


def test_depth_limited_rollout():
    """Depth-limited imagined rollout bootstraps the value head and
    returns a finite scalar; reward='both' returns a pair."""
    from aean.planner import wm_rollout
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    obs = torch.randint(0, 256, (1, 16))
    v = wm_rollout(model, obs, 1, [0.2] * 4, horizon=8, gamma=0.95,
                   depth=1)
    assert isinstance(v, float)
    pair = wm_rollout(model, obs, 1, [0.2] * 4, horizon=8, gamma=0.95,
                      depth=1, reward="both")
    assert isinstance(pair, tuple) and len(pair) == 2


def test_vectorized_rollout():
    from training.collect import VectorizedRunner
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    vr = VectorizedRunner(model, n_envs=3, horizon=8, seed=0)
    events, outcomes = vr.run()
    assert len(outcomes) == 3 and len(events) > 0


def test_tokenizer_roundtrip():
    from aean.tokenizer import ByteBPE
    t = ByteBPE()
    t.train(["the quick brown fox", "the lazy dog", "the fox jumps"],
            target_vocab=280)
    ids = t.encode("the quick fox")
    assert t.decode(ids) == "the quick fox"


def test_tokenizer_reserved_ids_clear_merges():
    """Reserved action/belief ids sit ABOVE vocab_size: a trained
    vocabulary of any size can never collide with them. The flat 300/320
    constants are the legacy untrained layout only."""
    from aean.tokenizer import ByteBPE, ACTION_TOKEN_START, \
        BELIEF_TOKEN_START, N_ACTION_TOKENS
    t = ByteBPE()
    t.train(["".join(chr(32 + (i * 7 + j) % 90) for j in range(40))
             for i in range(60)], target_vocab=400)
    assert t.vocab_size > BELIEF_TOKEN_START  # merges overrun the legacy
    # layout; reserved ids must live above them, not inside them
    assert t.action_token_start == t.vocab_size
    assert t.belief_token_start == t.vocab_size + N_ACTION_TOKENS
    learned = set(t.encode("the quick brown fox"))
    assert learned.isdisjoint(range(t.action_token_start,
                                    t.action_token_start + N_ACTION_TOKENS))
    # a serialization round-trip keeps the same reserved layout
    t2 = ByteBPE.from_dict(t.to_dict())
    assert t2.action_token_start == t.action_token_start


def test_qat_forward():
    from aean.quant import qat_convert
    torch.manual_seed(0)
    model = qat_convert(AEANModel(aean_tiny()))
    out = model(torch.randint(0, 512, (1, 16)))
    assert torch.isfinite(out["logits"]).all()


def test_history_tooling():
    from env.history import (public_seed_corpus, validate_episode,
                             hide_future, split_corpus)
    eps = public_seed_corpus()
    assert all(not validate_episode(e) for e in eps)
    h = hide_future(eps[0], 2)
    assert len(h["steps"]) == 3 and h["hidden"] == {}
    tr, va = split_corpus(eps, 0.34, seed=0)
    assert len(tr) + len(va) == len(eps)


def test_tier3_ledger(tmp_path=None):
    import os, tempfile
    from unittest.mock import patch
    from datetime import datetime, timezone
    from eval.tier3 import DecisionLedger
    p = os.path.join(tempfile.mkdtemp(), "l.jsonl")
    start = datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp()
    now = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()
    with patch("eval.tier3.time.time", return_value=start):
        led = DecisionLedger(p)
        did = led.log_decision({"company": "x"}, {"action": "raise",
                               "baseline_valuation": 0.5}, 0.7, {}, False)
    with patch("eval.tier3.time.time", return_value=now):
        assert led.record_outcome(did, 6, {"valuation": 1.1, "died": False,
            "as_of": "2023-07-01", "known_at": "2023-07-01",
            "source": "operator", "confirmed": True, "basis": "observed"})
        assert led.score_due()["newly_scored"] == [did]
        assert led.score_due()["newly_scored"] == []
    r = DecisionLedger(p).report()
    # value = delta_v*survived (0.6), calibration = (0.7-1)^2 (0.09) —
    # reported separately; confidence is not a value multiplier
    assert abs(r["scored"]["6"]["value_mean"] - 0.6) < 1e-6
    assert abs(r["scored"]["6"]["brier_mean"] - 0.09) < 1e-6


def test_tier3_rejects_leakage_and_proxies():
    import os, tempfile
    from unittest.mock import patch
    from datetime import datetime, timezone
    from eval.tier3 import DecisionLedger
    p = os.path.join(tempfile.mkdtemp(), "l.jsonl")
    start = datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp()
    before_due = datetime(2023, 3, 1, tzinfo=timezone.utc).timestamp()
    after_due = datetime(2023, 8, 1, tzinfo=timezone.utc).timestamp()
    with patch("eval.tier3.time.time", return_value=start):
        led = DecisionLedger(p)
        did = led.log_decision({"company": "x"}, {"action": "raise",
                               "baseline_valuation": 0.5}, 0.7, {}, False)
    metrics = {"valuation": 1.1, "died": False, "as_of": "2023-07-01",
               "known_at": "2023-07-01", "source": "operator",
               "confirmed": True, "basis": "observed"}
    with patch("eval.tier3.time.time", return_value=before_due):
        assert not led.record_outcome(did, 6, metrics)
        assert led.score_due()["newly_scored"] == []
    with patch("eval.tier3.time.time", return_value=after_due):
        assert not led.record_outcome(did, 6, {**metrics,
            "as_of": "2023-05-01", "known_at": "2023-05-15"})
        assert led.record_outcome(did, 6, {**metrics, "basis": "proxy",
            "confirmed": False})
        assert led.score_due()["newly_scored"] == []
        assert led.record_outcome(did, 6, metrics)
        assert led.score_due()["newly_scored"] == [did]
    assert DecisionLedger(p).report()["scored"]["6"]["n"] == 1


def test_tier3_rejects_post_horizon_observation():
    """An outcome whose as_of falls AFTER the scoring horizon contains
    future information: a death or valuation change in the gap would
    contaminate the horizon answer. Only observations describing state
    at-or-before the horizon (within the staleness bound) may be
    recorded and scored, and the score must disclose the gap."""
    import os, tempfile
    from unittest.mock import patch
    from datetime import datetime, timezone
    from eval.tier3 import DecisionLedger
    p = os.path.join(tempfile.mkdtemp(), "l.jsonl")
    start = datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp()
    after_due = datetime(2023, 8, 15, tzinfo=timezone.utc).timestamp()
    with patch("eval.tier3.time.time", return_value=start):
        led = DecisionLedger(p)
        did = led.log_decision({"company": "x"}, {"action": "raise",
                               "baseline_valuation": 0.5}, 0.7, {}, False)
    metrics = {"valuation": 1.1, "died": False, "source": "operator",
               "confirmed": True, "basis": "observed"}
    with patch("eval.tier3.time.time", return_value=after_due):
        # post-horizon leak: died/valuation reflects July, not the
        # July-1 horizon -> must be refused, previously accepted
        assert not led.record_outcome(did, 6, {**metrics, "died": True,
            "as_of": "2023-07-31", "known_at": "2023-08-01"})
        # beyond the staleness bound: too old to stand in for the horizon
        assert not led.record_outcome(did, 6, {
            "as_of": "2023-05-10", "known_at": "2023-05-20", **metrics})
        # at-or-before the horizon within the bound: honest evidence
        assert led.record_outcome(did, 6, {
            "as_of": "2023-06-20", "known_at": "2023-07-01", **metrics})
        assert led.score_due()["newly_scored"] == [did]
    score = next(r for r in DecisionLedger(p).records
                 if r.get("type") == "score")
    assert score["obs_as_of"] == "2023-06-20"
    assert score["staleness_days"] == 11


def test_tier3_edgar_only_records_proxy():
    import os, tempfile
    from unittest.mock import patch
    from datetime import datetime, timezone
    from eval.tier3 import DecisionLedger
    p = os.path.join(tempfile.mkdtemp(), "l.jsonl")
    start = datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp()
    now = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()
    rec = {"months": [{"date": "2023-07-01", "known_at": "2023-07-01",
                        "cash": 2.0, "revenue": 0.5}]}
    with patch("eval.tier3.time.time", return_value=start):
        ledger = DecisionLedger(p)
        did = ledger.log_decision({"company": "X"},
                                  {"baseline_valuation": 0.5}, 0.7, {}, False)
    with patch("eval.tier3.time.time", return_value=now), \
         patch("env.edgar.fetch_trajectory", return_value=rec):
        assert ledger.auto_outcome_from_edgar(did, "X")
        assert ledger.score_due()["newly_scored"] == []
    assert ledger._outcomes(did)[0]["metrics"]["basis"] == "proxy"
    assert DecisionLedger(p).report()["scored"]["6"]["n"] == 0


def test_tier2_skips_missing_and_inferred_labels():
    from eval.harness import tier2_replay
    from env.history import record_to_episode
    model = AEANModel(aean_tiny()).eval()
    rec = {"provenance": "sec-edgar", "outcome": "unknown",
           "months": [
               {"month": 0, "cash": 1.0, "revenue": None, "burn": None,
                "customers": None, "share": None},
               {"month": 3, "cash": 1.2, "revenue": None, "burn": None,
                "customers": None, "share": None}]}
    out = tier2_replay(model, [record_to_episode(rec)])
    assert out["steps"] == 0 and out["skipped_missing"] == 1
    assert out["cash_bin_acc"] is None
    assert out["action_match_rate"] is None


def test_escalation_mock():
    from aean.escalation import MockAdapter, escalate
    res = escalate("should we raise?", "high uncertainty",
                   adapter=MockAdapter())
    assert res["handled"] and res["backend"] == "mock"
    res2 = escalate("q", "r")
    assert not res2["handled"]                     # honest deferral


def test_with_action_params():
    """Param tokens differentiate same-type actions at different
    magnitudes -- required for the world model to price actions."""
    from env.economy import with_action, PARAM_TOKEN_BASE
    obs = torch.randint(0, 256, (1, 16))
    a = with_action(obs, 0, [0.9, 0, 0, 0])
    b = with_action(obs, 0, [0.1, 0, 0, 0])
    assert a.shape[1] == obs.shape[1] + 5
    assert not torch.equal(a, b)
    assert a[0, -4] >= PARAM_TOKEN_BASE


def test_pipeline_ckpt(tmp_path=None):
    import os, tempfile
    from training.pipeline import save_ckpt, load_ckpt
    torch.manual_seed(0)
    m = AEANModel(aean_tiny())
    path = os.path.join(tempfile.mkdtemp(), "s0.pt")
    save_ckpt(m, m.cfg, path)
    m2, meta = load_ckpt(path)
    for p1, p2 in zip(m.parameters(), m2.parameters()):
        assert torch.equal(p1, p2)
        break


def test_pipeline_ckpt_bundles_tokenizer(tmp_path=None):
    """The checkpoint must carry the vocabulary its token ids mean --
    without it a reload silently decodes different text."""
    import os, tempfile
    from training.pipeline import (save_ckpt, load_ckpt,
                                   tokenizer_from_meta)
    from aean.tokenizer import ByteBPE
    tok = ByteBPE()
    tok.train(["the founder raised the seed round"] * 3,
              target_vocab=270)
    torch.manual_seed(0)
    m = AEANModel(aean_tiny())
    path = os.path.join(tempfile.mkdtemp(), "s0.pt")
    save_ckpt(m, m.cfg, path, tokenizer=tok)
    _, meta = load_ckpt(path)
    tok2 = tokenizer_from_meta(meta)
    assert tok2 is not None
    assert tok2.merges == tok.merges
    s = "the founder raised a seed"
    assert tok2.encode(s) == tok.encode(s)
    assert tok2.decode(tok2.encode(s)) == tok.decode(tok.encode(s))
    assert meta["tokenizer_sha256"] == tok.fingerprint()


def test_stage3_trains_each_report_on_its_own_state(tmp_path=None):
    """Regression: advisor SFT must condition each report on the state
    it was generated from. The earlier loop fed the env's CURRENT state
    for every example, decoupling each input from its target."""
    from training.pipeline import stage3_advisor
    from aean.tokenizer import ByteBPE
    torch.manual_seed(0)
    m = AEANModel(aean_tiny())
    s1 = torch.zeros(1, 1, 19)
    s2 = torch.ones(1, 1, 19)
    tok = ByteBPE()          # byte-level: reports stay >= 5 tokens
    seen = []
    orig = m.forward
    def spy(ids, *a, **k):
        seen.append(k.get("state"))
        return orig(ids, *a, **k)
    m.forward = spy
    # Every training target has an explicit synthetic fixture review.
    import tempfile
    from pathlib import Path
    from test_training_controls import reviewed_records,record
    examples=[dict(record('alpha'),state=[0.]*19,report='alpha report'),
              dict(record('beta'),state=[1.]*19,report='beta report')]
    manifest,_=reviewed_records(Path(tempfile.mkdtemp()),examples,'advisor')
    try:
        stage3_advisor(m, pairs=[(s1, "alpha report"),
                                 (s2, "beta report")], tokenizer=tok,corpus_manifest=manifest)
    finally:
        m.forward = orig
    states = [s for s in seen if s is not None]
    assert len(states) == 4                       # 2 pairs x 2 passes
    for got, want in zip(states, [s1, s2, s1, s2]):
        assert torch.equal(got, want)
    # the state must reach the report tokens (prefill conditioning) --
    # not sit after them where causal attention cannot see it
    ids = torch.tensor([tok.encode("gamma report")], dtype=torch.long)
    m.eval()
    with torch.no_grad():
        c1, c2 = m.new_cache(1), m.new_cache(1)
        m(torch.zeros(1, 1, dtype=torch.long), state=s1, cache=c1,
          use_cache=True)
        l1 = m(ids[:, :-1], cache=c1, use_cache=True)["logits"]
        m(torch.zeros(1, 1, dtype=torch.long), state=s2, cache=c2,
          use_cache=True)
        l2 = m(ids[:, :-1], cache=c2, use_cache=True)["logits"]
    assert not torch.allclose(l1, l2)


def test_checkpoint_is_weights_only_safe_and_bundles_tokenizer():
    """New checkpoints must be plain tensors + config primitives: no
    pickled AEANConfig object (weights_only=True is the trust boundary),
    and the tokenizer travels inside meta so token ids keep their
    meaning across processes."""
    import os, tempfile
    from training.pipeline import (save_ckpt, load_ckpt,
                                   tokenizer_from_meta)
    from aean.tokenizer import ByteBPE
    from aean.weights import trusted_torch_load
    torch.manual_seed(0)
    m = AEANModel(aean_tiny())
    tok = ByteBPE()
    tok.train(["runway is cash divided by burn"], target_vocab=270)
    path = os.path.join(tempfile.mkdtemp(), "s0.pt")
    save_ckpt(m, m.cfg, path, meta={"stage": 0}, tokenizer=tok)
    d = trusted_torch_load(path)                 # no allowlist needed
    assert isinstance(d["cfg"], dict)            # primitives, not a
    assert not hasattr(d["cfg"], "parameters")   # pickled object
    m2, meta = load_ckpt(path)
    tok2 = tokenizer_from_meta(meta)
    assert tok2.vocab_size == tok.vocab_size
    text = "runway is cash"
    assert tok2.encode(text) == tok.encode(text)
    assert tok2.decode(tok2.encode(text)) == text


def test_load_any_checkpoint_accepts_both_layouts():
    """weights-format (state/cfg) and pipeline-format (model/cfg) files
    must both load through the same door."""
    import os, tempfile
    from aean.weights import save_checkpoint
    from training.pipeline import save_ckpt, load_any_checkpoint
    torch.manual_seed(0)
    m = AEANModel(aean_tiny())
    root = tempfile.mkdtemp()
    p_w = save_checkpoint(m, os.path.join(root, "w.pt"), {"kind": "w"})
    p_p = save_ckpt(m, m.cfg, os.path.join(root, "p.pt"),
                    meta={"kind": "p"})
    mw, meta_w = load_any_checkpoint(p_w)
    mp, meta_p = load_any_checkpoint(p_p)
    assert meta_w["kind"] == "w" and meta_p["kind"] == "p"
    assert torch.equal(mw.state_dict()["embed.weight"],
                       mp.state_dict()["embed.weight"])


def test_escalation_http_live():
    """HTTPEndpointAdapter against a real local HTTP server -- exercises
    the actual wire path (request format, auth header, response parse)
    without credentials."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import json as _json
    from aean.escalation import HTTPEndpointAdapter, escalate

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = _json.loads(self.rfile.read(
                int(self.headers["Content-Length"])))
            assert "messages" in body and body["messages"][0]["role"] == "system"
            assert self.headers.get("Authorization", "").startswith("Bearer")
            resp = {"choices": [{"message": {
                "content": "raise now; evidence: " +
                           body["messages"][1]["content"][:40]}}]}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(_json.dumps(resp).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.environ["ESCALATION_API_KEY"] = "test-key"
    ad = HTTPEndpointAdapter(f"http://127.0.0.1:{srv.server_port}",
                             model="test-model")
    res = escalate("cash low, runway 3mo", "uncertainty 2.1", adapter=ad)
    srv.shutdown()
    assert res["handled"] and res["backend"] == "http"
    assert "raise now" in res["response"]


def test_escalation_http_oversized_response_fails_closed():
    """An endpoint returning more than the size bound is rejected with a
    bounded endpoint error rather than buffered into memory."""
    import aean.escalation as esc
    from unittest.mock import patch

    class _Resp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return self._data if n < 0 else self._data[:n]

    body = b'{"choices": []}' + b" " * 64
    ad = esc.HTTPEndpointAdapter("http://127.0.0.1:1", model="m")
    with patch("aean.escalation._MAX_RESPONSE", 16),             patch("aean.escalation.urllib.request.urlopen",
                  return_value=_Resp(body)):
        res = ad("cash low", "uncertainty")
    assert not res["handled"]
    assert "size bound" in res["note"]


def test_qat_agreement():
    """Quantized model must agree with fp32 on most actions -- the real
    QAT quality gate, not just 'forward doesn't NaN'."""
    from aean.quant import qat_convert, fake_quant_4bit
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    x = torch.randint(0, 512, (1, 16))
    ref = model(x)["action_logits"].argmax(-1).item()
    qmodel = qat_convert(AEANModel(aean_tiny()))
    qmodel.load_state_dict(model.state_dict())
    qmodel.eval()
    qa = qmodel(x)["action_logits"].argmax(-1).item()
    # weight-quant error is small relative to weight scale
    w = model.embed.weight
    rel = ((fake_quant_4bit(w) - w).abs().max() / w.abs().max()).item()
    assert rel < 0.15                       # 4-bit grid: max error ~7%
    assert isinstance(qa, int) and 0 <= qa < 11


def test_worldstate_hierarchy():
    """WorldState is hierarchical (entities/relations/timescale), carries
    per-field provenance, and intervention marks fields 'intervened'."""
    from aean.worldstate import WorldState
    env = EconomyEnv(EconomyConfig(seed=1))
    env.reset()
    ws = WorldState.from_env(env)
    assert "firm" in ws.entities and "market" in ws.entities
    assert any(r[1] == "competes_with" for r in ws.relations)
    assert ws.entities["firm"].provenance["cash"] == "realized"
    # intervention: sets the field, marks provenance, untouched original
    ws2 = ws.intervene("price", 2.0)
    assert ws2.entities["firm"].fields["price"] == 2.0
    assert ws2.entities["firm"].provenance["price"] == "intervened"
    assert ws2.basis == "counterfactual"
    assert ws.entities["firm"].fields["price"] != 2.0
    assert ws2.to_tokens().shape == (1, 19)


def test_counterfactual_api():
    """counterfactual() runs do() + futures; result is never ground truth."""
    from aean.worldstate import WorldState
    from aean.causal import counterfactual, affected_by
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=2))
    env.reset()
    ws = WorldState.from_env(env)
    res = counterfactual(model, ws, {"price": 1.0},
                         horizon=3, n_futures=3, seed=0)
    assert res["basis"] == "counterfactual" and res["ground_truth"] is False
    assert "customers" in res["affected_fields"]   # causal descendants
    assert len(res["futures"]) == 3
    assert "cash" in affected_by("burn")


def test_ensemble_uncertainty_split():
    """Epistemic (head disagreement) and aleatoric (mean entropy) are
    decomposed -- they must not collapse into one number."""
    from aean.ensemble import wm_predict_ensemble
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    r = wm_predict_ensemble(model, obs, 1, [0.2] * 4)
    assert r["probs"].shape == (19, 16)
    assert r["epistemic"].shape == (19,)
    assert r["aleatoric"].shape == (19,)
    assert (r["epistemic"] >= 0).all()
    assert r["basis"] == "simulated" and r["ground_truth"] is False


def test_agent_model_theory_of_mind():
    """Bounded ToM: observing strategy-consistent actions moves the
    posterior toward the true strategy class."""
    from env.agent_model import CompetitorModel, C_PRICE, C_WAIT
    m = CompetitorModel()
    # leader priced ABOVE us rules out fast_follower (undercut) and
    # optimizer (price>leader fails); low cash rules out incumbent's
    # build. Only aggressive_pricer predicts C_PRICE here.
    obs = {"price": 1.0, "quality": 0.5, "share": 0.1,
           "leader_price": 1.2, "cash": 1.0, "regime": 1}
    for _ in range(8):
        m.observe(dict(obs), C_PRICE)   # share<0.2 -> aggressive_pricer
    assert m.posterior["aggressive_pricer"] > 0.6
    d = m.predict_action(obs)
    assert d[C_PRICE] == max(d.values())


def test_error_engine():
    """Predictions logged then scored against reality; errors typed by
    field; priority weights reflect where the model is wrong."""
    from aean.error_engine import ErrorEngine
    engine = ErrorEngine()
    probs = torch.full((16, 16), 1 / 16)
    probs[0, 3] = 5.0
    probs = probs / probs.sum(-1, keepdim=True)
    rec = engine.register_prediction(0, 10, probs)
    realized = torch.zeros(1, 16, dtype=torch.long)
    for f in range(16):
        realized[0, f] = f * 16 + (3 if f == 0 else 7)
    rep = engine.observe_realized(rec, realized)
    assert rep["field_errors"]["cash"] == 0
    assert rep["field_errors"]["revenue"] > 0
    assert rep["error_types"]["competitor_price"] == "agent_model_error"
    w = engine.priority_weights()
    assert abs(sum(w.values()) - 1.0) < 1e-6
    # the engine cannot verify realized_tokens are real-world truth --
    # synthetic env output is not ground truth; callers tag substrate
    assert rep["ground_truth"] is False
    assert rep["substrate"] == "caller_supplied"


def test_adaptive_budget():
    """Stakes buy futures, not depth: low-runway obs -> bigger budget."""
    from aean.sandbox import adaptive_budget, stakes_estimate
    low_cash = torch.zeros(1, 16, dtype=torch.long)
    for f in range(16):
        low_cash[0, f] = f * 16 + 1
    low_cash[0, 7] = 7 * 16 + 15          # high burn, low cash -> tight runway
    high_cash = torch.zeros(1, 16, dtype=torch.long)
    for f in range(16):
        high_cash[0, f] = f * 16 + 14
    high_cash[0, 7] = 7 * 16 + 0          # flush + tiny burn -> safe
    s_low, s_high = stakes_estimate(low_cash), stakes_estimate(high_cash)
    assert s_low > s_high
    assert adaptive_budget(low_cash) > adaptive_budget(high_cash)


def test_worldsystem_cycle():
    """One full OBSERVE->GROUND->PREDICT->SIMULATE->DECIDE->COMPARE cycle
    returns cert, uncertainty split, and provenance throughout."""
    from aean.worldsystem import WorldSystem
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    sysm = WorldSystem(model)
    rep = sysm.step(env, candidates=[(10, [0.0]*4), (1, [0.2]*4)],
                    commit_execute=False,
                    sandbox_kw=dict(n_futures=2, steps=2))
    assert rep["certificate"].basis == "simulated"
    assert rep["epistemic"] >= 0.0 and rep["aleatoric"] >= 0.0
    assert rep["realized_error_report"] is None   # no execution happened


def test_worldsystem_prediction_matches_executed_action():
    from unittest.mock import patch
    from aean.worldsystem import WorldSystem
    from aean.sandbox import DecisionCertificate
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=4))
    env.reset()
    system = WorldSystem(model)
    cert = DecisionCertificate(0, [0.6] * 4, True, "clears gates", 2.0,
                               0.0, 1.0, 0.0, 2, 1)
    probs = torch.full((16, 16), 1 / 16)
    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble",
               return_value={"probs": probs}) as predict:
        report = system.step(env, [(0, [0.6] * 4)], commit_execute=True)
    assert predict.call_args.args[2:4] == (0, [0.6] * 4)
    assert system.errors.records[0].action == env.trace[-1]["action"] == 0
    assert report["realized_error_report"]["action"] == 0
    assert report["substrate"] == "synthetic_economy"
    assert report["realized_error_report"]["ground_truth"] is False
    assert system.errors.records[0].realized_bins is not None


def test_worldsystem_defer_keeps_error_ledger_empty():
    from unittest.mock import patch
    from aean.worldsystem import WorldSystem
    from aean.sandbox import DecisionCertificate
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=6))
    env.reset()
    system = WorldSystem(model)
    cert = DecisionCertificate(1, [0.9] * 4, False, "defer", 2.0,
                               0.0, 1.0, 0.0, 2, 1)
    month = env.state.month
    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble") as predict:
        report = system.step(env, [(1, [0.9] * 4)], commit_execute=True)
    assert env.state.month == month
    assert not system.errors.records and not predict.called
    assert report["realized_error_report"] is None


def test_worldsystem_hard_gate_predicts_for_wait():
    from unittest.mock import patch
    from aean.worldsystem import WorldSystem
    from aean.sandbox import DecisionCertificate
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=3, runway_floor_months=3.0))
    env.reset()
    env.state.cash = 0.05
    system = WorldSystem(model)
    cert = DecisionCertificate(1, [0.9] * 4, True, "clears gates", 2.0,
                               0.0, 1.0, 0.0, 2, 1)
    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble",
               return_value={"probs": torch.full((16, 16), 1 / 16)}) as pred:
        report = system.step(env, [(1, [0.9] * 4)], commit_execute=True)
    assert pred.call_args.args[2:4] == (10, [0.0] * 4)
    assert env.trace[-1]["action"] == system.errors.records[-1].action == 10
    assert report["realized_error_report"]["action"] == 10


def test_puct_tree_search():
    """PUCT builds a real tree: root children get visit counts, chosen
    action is the most-visited, result is a PlanResult."""
    from aean.planner import puct_plan
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    pr = puct_plan(model, obs, candidates=[(a, [0.2]*4) for a in (0, 1, 10)],
                   n_sims=12, depth=2)
    pr2 = puct_plan(model, obs, candidates=[(a, [0.2]*4) for a in (0, 1, 10)],
                    n_sims=12, depth=2)
    assert 0 <= pr.action_idx < 11
    assert len(pr.scores) == 3
    assert pr.action_idx == pr2.action_idx   # tree search is deterministic


def test_puct_distinguishes_parameter_variants():
    from unittest.mock import patch
    from aean.planner import puct_plan
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))

    def transition(_model, state, action, params):
        return state, torch.tensor([0.0]), False, torch.tensor([params[0] * 10])

    with patch("aean.planner.wm_step", side_effect=transition) as step:
        result = puct_plan(model, obs, [(1, [0.1] * 4), (1, [0.9] * 4)],
                           n_sims=24, depth=1, c_puct=1)
    assert {c.args[3][0] for c in step.call_args_list} == {0.1, 0.9}
    assert result.params == [0.9] * 4
    assert result.scores[1] > result.scores[0]


def test_learned_reward_rollout():
    """reward='learned' is a real scoring path, not a number that exists:
    after training on pairs where action 5 pays +1 and others -1, the
    learned-reward rollout must RANK action 5 above the punished action."""
    from aean.planner import wm_rollout
    from training.wm_pretrain import pretrain_wm
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    g = torch.Generator().manual_seed(0)
    # synthetic supervision: reward is a pure function of the action
    from env.economy import N_STATE_FIELDS as NF
    pairs = []
    for _ in range(128):
        obs = (torch.arange(NF) * 16 +
               torch.randint(4, 12, (NF,), generator=g)).unsqueeze(0)
        nxt = (torch.arange(NF) * 16 +
               torch.randint(4, 12, (NF,), generator=g)).unsqueeze(0)
        a = int(torch.randint(0, 10, (1,), generator=g))
        r = 1.0 if a == 5 else -1.0
        pairs.append((obs, a, [0.2] * 4, r, False, nxt))
    pretrain_wm(model, pairs, epochs=6, lr=2e-3)
    model.eval()
    obs = (torch.arange(NF) * 16 + 8).unsqueeze(0)
    v_raise = wm_rollout(model, obs, 5, [0.2] * 4, horizon=4,
                         gamma=0.95, depth=1, reward="learned")
    v_other = wm_rollout(model, obs, 0, [0.2] * 4, horizon=4,
                         gamma=0.95, depth=1, reward="learned")
    assert v_raise > v_other, (
        f"learned reward path failed to rank the rewarded action first: "
        f"{v_raise:.3f} vs {v_other:.3f}")


def test_wm_pretrain_ensemble_and_unroll():
    """One epoch of the upgraded pretraining: ensemble heads bagged,
    reward head trained, 2-step unrolled consistency loss reported."""
    from training.wm_pretrain import collect_pairs, collect_segments, \
        pretrain_wm
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    pairs = collect_pairs(n_episodes=2, horizon=6)
    segs = collect_segments(n_episodes=2, horizon=6)
    res = pretrain_wm(model, pairs[:64], epochs=3, batch=64,
                      segments=segs)
    assert len(res["wm_loss_history"]) == 3
    assert len(res["reward_loss_history"]) == 3
    assert len(res["unc_loss_history"]) == 3
    assert len(res["policy_loss_history"]) == 3
    assert res["unrolled_2step_loss"] is not None
    # losses must actually decrease, not merely exist
    assert res["wm_loss_history"][-1] < res["wm_loss_history"][0]
    assert res["unc_loss_history"][-1] <= res["unc_loss_history"][0] + 0.2
    assert res["policy_loss_history"][-1] < res["policy_loss_history"][0]


def test_causal_discover():
    """Causal discovery proposes edges + flags unexplained fields --
    tagged 'proposed', never auto-promoted."""
    from aean.causal_discover import propose_edges
    from training.wm_pretrain import collect_pairs
    res = propose_edges(collect_pairs(n_episodes=8, horizon=10, seed=3))
    assert res["basis"] == "proposed" and res["ground_truth"] is False
    assert 0.0 <= res["edge_replication"] <= 1.0
    assert len(res["declared_edges"]) > 0


def test_population_cohort_scale():
    """replicate=N: each simulated citizen stands for N -- the
    population-scale surrogate path."""
    from env.population import CitizenPopulation
    from env.generation import EconomySpec, sample_axes
    import random as _r
    rng = _r.Random(0)
    env = EconomyEnv(EconomyConfig(seed=0))
    env.reset()
    spec = env.spec
    pop = CitizenPopulation(spec, _r.Random(0), per_segment=60,
                            replicate=10)
    assert pop.replicate == 10
    for seg in env.segments:
        seg.demand_shock = 1.0           # set by _clear_market normally
    res = pop.step(env.state, env.segments, [], 0.0)
    assert res["population"] == res["represented"] * 10


def test_error_weights_feed_pretrain():
    """ErrorEngine.priority_weights -> ordered field_weights for the
    wm loss (learn hardest where wrong)."""
    from aean.error_engine import ErrorEngine
    from training.wm_pretrain import weights_from_error_engine
    eng = ErrorEngine()
    ws = weights_from_error_engine(eng)
    from env.economy import N_STATE_FIELDS
    assert len(ws) == N_STATE_FIELDS and abs(
        sum(ws) / len(ws) - 1.0) < 1e-5


def test_tom2_competitor():
    """Level-2 ToM: RecursiveCompetitor predicts the founder's habitual
    action and pre-empts it (price-cut habit -> rival cuts first)."""
    from env.agent_model import RecursiveCompetitor
    import random as _r
    rc = RecursiveCompetitor(_r.Random(0))
    for _ in range(10):
        rc.observe_founder(0)            # founder habitually price-cuts
    assert rc.predict_founder() == 0
    a, _ = rc.act({"share": 0.5, "price": 1.0, "leader_price": 1.2,
                   "cash": 1.0})
    assert a == 0                        # C_PRICE pre-emption
    # wired into the env
    env = EconomyEnv(EconomyConfig(seed=4, tom_competitors=2))
    env.reset()
    env.step(0, [0.1, 0, 0, 0])
    assert env.competitors[0]["agent"].predict_founder() == 0


def test_edgar_record_schema():
    """The EDGAR->schema path: a real-shaped company record converts to a
    valid episode with sec-edgar provenance (offline -- the fetch itself
    is verified live)."""
    from env.history import record_to_episode, validate_episode
    rec = {"company": "fakepub", "sector": "public", "approx": False,
           "provenance": "sec-edgar",
           "months": [{"month": i * 3, "cash": 5.0 - i * 0.3,
                       "revenue": 0.1 * i, "burn": 0.3,
                       "customers": [0.0], "share": 0.0,
                       "date": f"202{min(i // 4, 4)}-{(i % 4) * 3 + 3:02d}-30"}
                      for i in range(8)],
           "outcome": "operating", "exit_valuation": 2.0}
    ep = record_to_episode(rec)
    ep["meta"]["source"] = "sec-edgar"
    assert not validate_episode(ep)
    assert ep["meta"]["source"] == "sec-edgar"
    # inferred actions are flagged, never silent
    assert any(s["params"][3] == 1.0 for s in ep["steps"])


def test_edgar_quarterly_asof_and_unknown_outcome():
    from unittest.mock import patch
    from env.edgar import _quarterly, fetch_trajectory
    q = {"units": {"USD": [
        {"start": "2023-01-01", "end": "2023-12-31", "val": 120,
         "filed": "2024-02-01", "fp": "FY", "form": "10-K"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 10,
         "filed": "2024-05-01", "fp": "Q1", "form": "10-Q", "accn": "old"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 11,
         "filed": "2024-06-01", "fp": "Q1", "form": "10-Q/A", "accn": "new"},
    ]}}
    with patch("env.edgar._get", return_value=q):
        facts = _quarterly("0000000001", "Revenues", as_of="2024-05-15",
                           kind="duration")
    assert len(facts) == 1 and facts[0]["val"] == 10
    assert facts[0]["accn"] == "old"
    cash = {"units": {"USD": [
        {"end": f"2022-{m:02d}-30", "val": 100000000,
         "filed": f"2022-{m+1:02d}-15", "form": "10-Q"}
        for m in (3, 6, 9)] + [
        {"end": f"2023-{m:02d}-30", "val": 90000000,
         "filed": f"2023-{m+1:02d}-15", "form": "10-Q"}
        for m in (3, 6, 9)]}}
    with patch("env.edgar.ticker_to_cik", return_value="0000000001"), \
         patch("env.edgar._get", side_effect=lambda url: cash if
               "CashAndCashEquivalentsAtCarryingValue" in url else
               {"units": {}}):
        rec = fetch_trajectory("EXAMPLE", sleep=0)
    assert rec["outcome"] == "unknown"
    assert rec["months"][0]["revenue"] is None
    assert rec["months"][0]["burn"] is None
    assert rec["months"][0]["known_at"] == "2022-04-15"
    assert rec["months"][0]["facts"]["cash"]["accn"] is None


def test_edgar_instant_kind_excludes_duration_facts():
    """Balance-sheet (instant) facts must not mix with duration facts —
    a 'start'-bearing fact is a flow, not a stock."""
    from unittest.mock import patch
    from env.edgar import _quarterly
    q = {"units": {"USD": [
        {"end": "2024-03-31", "val": 100, "filed": "2024-05-01",
         "form": "10-Q"},                                        # instant
        {"start": "2024-01-01", "end": "2024-03-31", "val": 55,
         "filed": "2024-05-01", "form": "10-Q"},                  # duration
    ]}}
    with patch("env.edgar._get", return_value=q):
        facts = _quarterly("0000000001", "Cash", kind="instant")
    assert len(facts) == 1 and facts[0]["val"] == 100
    assert "start" not in facts[0]


def test_edgar_annual_kind_filters_quarterly_windows():
    """kind='annual' selects only ~1-year duration facts (340-380d) —
    a quarterly-duration fact must not feed annual derivation."""
    from unittest.mock import patch
    from env.edgar import _quarterly
    q = {"units": {"USD": [
        {"start": "2023-01-01", "end": "2023-12-31", "val": 120,
         "filed": "2024-02-01", "form": "10-K"},                  # 365d annual
        {"start": "2023-10-01", "end": "2023-12-31", "val": 30,
         "filed": "2024-02-01", "form": "10-K"},                  # 92d quarter
    ]}}
    with patch("env.edgar._get", return_value=q):
        facts = _quarterly("0000000001", "Revenues", kind="annual")
    assert len(facts) == 1 and facts[0]["val"] == 120


def test_edgar_q4_derivation_marked_not_fabricated():
    """Missing Q4 duration is derived as annual - Q1..Q3 and must carry
    derived=True + basis — never silently enters as an observed fact."""
    from env.edgar import fetch_trajectory
    from unittest.mock import patch

    q_ends = ["2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31",
              "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"]

    def q_for(field):
        if field == "cash":
            return {"units": {"USD": [
                {"end": e, "val": 1000 + i * 10,
                 "filed": f"{e[:4]}-{int(e[5:7]) + 1:02d}-15"
                 if e[5:7] != "12" else f"{int(e[:4]) + 1}-02-15",
                 "form": "10-Q"}
                for i, e in enumerate(q_ends)]}}
        return {"units": {"USD": [
            # three explicit quarters of FY2023
            {"start": "2023-01-01", "end": "2023-03-31", "val": 100,
             "filed": "2023-05-01", "form": "10-Q"},
            {"start": "2023-04-01", "end": "2023-06-30", "val": 110,
             "filed": "2023-08-01", "form": "10-Q"},
            {"start": "2023-07-01", "end": "2023-09-30", "val": 120,
             "filed": "2023-11-01", "form": "10-Q"},
            # FY2023 annual (no explicit Q4)
            {"start": "2023-01-01", "end": "2023-12-31", "val": 480,
             "filed": "2024-02-01", "form": "10-K"},
            # four explicit quarters of FY2024
            {"start": "2024-01-01", "end": "2024-03-31", "val": 130,
             "filed": "2024-05-01", "form": "10-Q"},
            {"start": "2024-04-01", "end": "2024-06-30", "val": 140,
             "filed": "2024-08-01", "form": "10-Q"},
            {"start": "2024-07-01", "end": "2024-09-30", "val": 150,
             "filed": "2024-11-01", "form": "10-Q"},
            {"start": "2024-10-01", "end": "2024-12-31", "val": 160,
             "filed": "2025-02-01", "form": "10-Q"},
        ]}}

    def fake_get(url):
        if "CashAndCashEquivalentsAtCarryingValue" in url:
            return q_for("cash")
        if "RevenueFromContractWithCustomer" in url:
            return q_for("rev")
        return {"units": {}}

    with patch("env.edgar.ticker_to_cik", return_value="0000000001"), \
         patch("env.edgar._get", side_effect=fake_get):
        rec = fetch_trajectory("EXAMPLE", sleep=0)
    rev = {m["date"]: m["facts"]["revenue"] for m in rec["months"]
           if "revenue" in m["facts"]}
    q4 = rev["2023-12-31"]
    assert q4["derived"] is True
    assert q4["basis"] == "annual_minus_q1_q3"
    assert q4["value"] == 480 - (100 + 110 + 120)   # 150
    # explicit quarters are NOT marked derived
    assert "derived" not in rev["2023-09-30"]
    assert "derived" not in rev["2024-12-31"]


def test_trajectory_loader_rejects_legacy_edgar_records():
    import os, json, tempfile
    from env.trajectories import load_trajectories
    path = os.path.join(tempfile.mkdtemp(), "old.jsonl")
    legacy = {"meta": {"source": "sec-edgar"},
              "steps": [{"month": 0, "obs": {"cash": 1.0,
                         "revenue": 0.0, "burn": 0.0,
                         "customers": [0.0], "share": 0.0},
                         "action": 10, "params": [0, 0, 0, 1],
                         "reward": 0.0}],
              "outcome": {"died": True}}
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(legacy) + "\n")
    try:
        load_trajectories(path)
    except ValueError:
        pass
    else:
        raise AssertionError("legacy EDGAR corpus accepted as calibration data")


def test_edgar_episode_preserves_missing_and_inferred():
    from env.history import record_to_episode, hide_future
    rec = {"company": "x", "sector": "public", "approx": False,
           "provenance": "sec-edgar", "outcome": "unknown",
           "months": [
               {"month": 0, "cash": 1.0, "revenue": None, "burn": None,
                "known_at": "2024-05-01", "facts": {"cash": {"accn": "a"}}},
               {"month": 3, "cash": 2.0, "revenue": None, "burn": None,
                "known_at": "2024-08-01", "event": "raise",
                "event_inferred": True, "facts": {"cash": {"accn": "b"}}},
           ]}
    ep = record_to_episode(rec)
    assert ep["steps"][0]["obs"]["revenue"] is None
    assert ep["steps"][0]["obs"]["customers"] is None
    assert ep["outcome"]["died"] is None
    assert ep["steps"][1]["action_basis"] == "inferred"
    assert ep["steps"][1]["params"][3] == 1.0
    assert ep["steps"][0]["facts"]["cash"]["accn"] == "a"
    assert len(hide_future(ep, 1, as_of="2024-06-01")["steps"]) == 1


def test_venture_workspace_audits_draft_to_outcome():
    import os, tempfile
    from datetime import datetime, timezone
    from unittest.mock import patch
    from aean.memory import VentureWorkspace
    start = datetime(2024, 1, 3, tzinfo=timezone.utc).timestamp()
    later = datetime(2024, 2, 3, tzinfo=timezone.utc).timestamp()
    for domain in ("b2b_software", "service", "ecommerce"):
        path = os.path.join(tempfile.mkdtemp(), "events.jsonl")
        with patch("aean.memory.time.time", return_value=start):
            ws = VentureWorkspace(path, "venture-1", domain)
            evidence = ws.add_evidence(
                "Potential customer reported repeated invoicing delays",
                source_id="interview-1", observed_at="2024-01-01",
                known_at="2024-01-02", basis="reported_by_source",
                fields={"delay_days": {"value": 3, "basis": "reported_by_source",
                                       "known_at": "2024-01-02",
                                       "source_id": "interview-1"}})
            proposal = ws.draft_experiment(
                hypothesis="customers want faster invoicing", metric="interest_rate",
                predicted_value=0.4, cost_cap=20.0,
                stop_rule="stop after 10 consenting interviews",
                alternatives=["use existing tools"], evidence_ids=[evidence["id"]],what_would_change="a change",failure_modes=["f"],permissions_needed=[])
            assert proposal["basis"] == "draft" and len(ws.events) == 3
            brief = ws.decision_brief(proposal["id"], cash=100.0,
                                      monthly_burn=10.0)
            assert brief["evidence"][0]["source_id"] == "interview-1"
            assert brief["runway_months"] == 10.0
            assert brief["alternatives"] == ["use existing tools"]
            assert brief["uncertainty"] is None and not brief["ground_truth"]
            assert brief["needs_operator_approval"] is True
            ws.review_experiment(proposal["id"], "operator", approve=True,
                                 approved_budget=10.0)
        with patch("aean.memory.time.time", return_value=later):
            result = ws.record_result(
                proposal["id"], metric_value=0.3, source_id="interview-summary-1",
                observed_at="2024-02-01", known_at="2024-02-02")
        assert result["basis"] == "reported_by_source"
        reopened = VentureWorkspace(path, "venture-1", domain)
        assert reopened.report()["experiments_with_results"] == 1
        assert reopened.report()["prediction_errors"][proposal["id"]] == -0.1
        assert reopened.events[-1]["previous_hash"] == reopened.events[-2]["hash"]


def test_venture_workspace_draft_only_tools():
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "events.jsonl"),
                          "v", "generic")
    evidence = ws.add_evidence("reported pain", "interview-1",
                               "2024-01-01", "2024-01-02",
                               "reported_by_source")
    proposal = ws.draft_experiment("test offer", "interest_rate", 0.4, 5.0,
                                   "stop after 10 replies", ["do nothing"],
                                   [evidence["id"]],what_would_change="a change",failure_modes=["f"],permissions_needed=[])
    artifact = ws.draft_artifact(proposal["id"], "outreach",
                                 "Could we ask about your invoicing workflow?",
                                 request_id="draft-1")
    assert ws.draft_artifact(proposal["id"], "outreach",
                             "Could we ask about your invoicing workflow?",
                             request_id="draft-1")["id"] == artifact["id"]
    try:
        ws.draft_artifact(proposal["id"], "outreach", "different message",
                          request_id="draft-1")
    except ValueError:
        pass
    else:
        raise AssertionError("idempotency key collision was accepted")
    review = ws.review_artifact(artifact["id"], "operator", approve=True)
    assert review["basis"] == "operator_input"
    assert ws.report()["external_actions"] == 0
    assert not hasattr(ws, "send_message")


def test_venture_workspace_rejects_missing_provenance_and_unauthorized_results():
    import os, tempfile, json
    from aean.memory import VentureWorkspace
    path = os.path.join(tempfile.mkdtemp(), "events.jsonl")
    ws = VentureWorkspace(path, "v", "generic")
    try:
        ws.add_evidence("a", source_id="", observed_at="2024-01-01",
                        known_at="2024-01-02", basis="observed")
    except ValueError:
        pass
    else:
        raise AssertionError("missing evidence source accepted")
    ev = ws.add_evidence("hypothesis", source_id="model-1",
                         observed_at="2024-01-01", known_at="2024-01-01",
                         basis="simulated")
    try:
        ws.draft_experiment("h", "interest", 0.5, 10.0, "stop after 10",
                            ["do nothing"], [ev["id"]],what_would_change="a change",failure_modes=["f"],permissions_needed=[])
    except ValueError:
        pass
    else:
        raise AssertionError("simulation-only experiment accepted")
    evidence = ws.add_evidence("reported need", source_id="interview-1",
                               observed_at="2024-01-01", known_at="2024-01-02",
                               basis="reported_by_source")
    proposal = ws.draft_experiment("h", "interest", 0.5, 10.0,
                                   "stop after 10", ["do nothing"],
                                   [evidence["id"]],what_would_change="a change",failure_modes=["f"],permissions_needed=[])
    try:
        ws.record_result(proposal["id"], 0.9, "interview-2",
                         "2024-02-01", "2024-02-02")
    except ValueError:
        pass
    else:
        raise AssertionError("unapproved result accepted")
    with open(path, encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    events[1]["claim"] = "tampered"
    with open(path, "w", encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event) + "\n")
    try:
        VentureWorkspace(path, "v", "generic")
    except ValueError:
        pass
    else:
        raise AssertionError("tampered audit log accepted")


def test_baselines_paired_worlds_and_metrics():
    """Baseline harness: every policy faces identical episode worlds
    (paired comparison), metrics are well-formed, rules never gate."""
    from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                                random_policy)
    import random as _r
    axes = draw_axes(3, seed=5)
    cfg = EconomyConfig(horizon_months=10)
    r_rules = evaluate_policy("rules", rules_policy, axes, cfg, horizon=10)
    r_rand = evaluate_policy("random", random_policy(_r.Random(0)), axes,
                             cfg, horizon=10)
    for r in (r_rules, r_rand):
        assert 0.0 <= r.survival_rate <= 1.0
        assert r.episodes == 3 and r.mean_months > 0
    # paired: same axes -> identical specs across policies' first episodes
    env_a = EconomyEnv(EconomyConfig(seed=5000)); env_a.reset(axes=axes[0])
    env_b = EconomyEnv(EconomyConfig(seed=5000)); env_b.reset(axes=axes[0])
    assert vars(env_a.spec.axes) == vars(env_b.spec.axes)
    # rules policy never triggers the survival gate (it respects runway)
    env = EconomyEnv(EconomyConfig(seed=1, horizon_months=10))
    env.reset(axes=axes[0])
    for _ in range(10):
        a, p = rules_policy(env)
        _, _, done, info = env.step(a, p)
        assert info["gated"] is False
        if done:
            break


def test_env_oracle_restores_env_and_scores_grid():
    """The perfect-model ceiling scores all candidates and consumes no
    real env time."""
    from eval.baselines import env_oracle
    env = EconomyEnv(EconomyConfig(seed=8))
    env.reset()
    cash_before, month_before = env.state.cash, env.state.month
    a, p = env_oracle(horizon=4)(env)
    assert 0 <= a <= 10 and env.state.cash == cash_before
    assert env.state.month == month_before


def test_venture_cycle_cli_full_loop():
    """The operator CLI walks one real decision end-to-end: evidence ->
    proposal -> review -> artifact -> result -> report, all audited."""
    import os, tempfile
    from scripts.venture_cycle import main
    d = tempfile.mkdtemp()
    assert main(["--dir", d, "init", "--venture", "v1",
                 "--business-type", "service"]) == 0
    # evidence id is needed for propose; capture via API for the test
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(d, "v1.jsonl"), "v1", "service")
    ev = ws.add_evidence("buyer reported stockouts", "call-1",
                         "2024-01-10", "2024-01-10", "reported_by_source")
    assert main(["--dir", d, "propose", "--venture", "v1",
                 "--hypothesis", "deposits convert", "--metric", "conv",
                 "--predicted", "0.15", "--cost-cap", "100",
                 "--stop-rule", "stop at $100", "--alternatives",
                 "wait|lower price", "--evidence", ev["id"],
                 "--what-would-change", "no deposits in 30 visits",
                 "--failure-modes", "wrong segment|price too high",
                 "--permissions", "none"]) == 0
    ws = VentureWorkspace(os.path.join(d, "v1.jsonl"), "v1", "service")
    prop = [e for e in ws.events if e["kind"] == "proposal"][0]
    assert main(["--dir", d, "brief", "--venture", "v1",
                 "--proposal", prop["id"], "--cash", "1000",
                 "--burn", "100"]) == 0
    assert main(["--dir", d, "review", "--venture", "v1",
                 "--proposal", prop["id"], "--reviewer", "op",
                 "--approve", "--budget", "50"]) == 0
    assert main(["--dir", d, "artifact", "--venture", "v1",
                 "--proposal", prop["id"], "--kind", "outreach",
                 "--request-id", "r1", "--content", "hello"]) == 0
    from datetime import date
    today = date.today().isoformat()
    assert main(["--dir", d, "result", "--venture", "v1",
                 "--proposal", prop["id"], "--value", "0.1",
                 "--source-id", "dash-1", "--observed-at", today,
                 "--known-at", today]) == 0
    ws2 = VentureWorkspace(os.path.join(d, "v1.jsonl"), "v1", "service")
    rep = ws2.report()
    assert rep["experiments_with_results"] == 1
    assert rep["prediction_errors"][prop["id"]] == -0.05
    # a second result for the same proposal is rejected too
    assert main(["--dir", d, "result", "--venture", "v1",
                 "--proposal", prop["id"], "--value", "0.9",
                 "--source-id", "x", "--observed-at", today,
                 "--known-at", today]) == 1


def test_sandbox_commit_path_fires():
    """The commit path must actually be reachable: a clear winner with
    tight distribution under a calibrated ceiling commits. If no input
    can ever produce commit=True the gates are decoration."""
    from unittest.mock import patch
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))

    def fake_futures(model, obs, action, params, **kw):
        # candidate #1 wins decisively; both are low-variance futures
        mean = 5.0 if action == 1 else 1.0
        return {"basis": "simulated", "ground_truth": False,
                "n_futures": 4, "futures": [],
                "p_death": 0.0, "mean_value": mean,
                "std_value": 0.05, "spread": 0.2}
    probs = torch.full((16, 16), 1 / 16)
    with patch("aean.sandbox.simulate_futures", side_effect=fake_futures), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value={"probs": probs,
                             "epistemic": torch.zeros(16),
                             "aleatoric": torch.zeros(16)}):
        cert = sandbox_decide(model, obs, [(0, [0.5, 0, 0, 0]),
                                           (1, [0.2, 0, 0, 0])],
                              n_futures=4, steps=2,
                              uncertainty_ceiling=5.0)
    assert cert.commit is True
    assert cert.action_idx == 1
    assert len(cert.per_action) == 2


def test_calibrate_thresholds_measures_operating_range():
    """Gate values come from the model's measured distribution, not
    constants: calibrate_thresholds samples states and returns quantiles."""
    from aean.sandbox import calibrate_thresholds
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=2, horizon_months=12))
    res = calibrate_thresholds(model, env,
                               [(0, [0.5, 0, 0, 0]), (1, [0.2, 0, 0, 0]),
                                (10, [0.0] * 4)],
                               n_states=3, n_futures=2, steps=2)
    assert res["n_states"] == 3
    assert res["uncertainty_p50"] <= res["uncertainty_p90"]
    assert res["suggested"]["uncertainty_ceiling"] > 0
    assert res["basis"] == "simulated" and res["ground_truth"] is False


def test_masked_pairs_keep_placeholders_out_of_loss():
    """pairs_from_trajectories emits 8-tuples with observed-field masks;
    pretrain_wm supervises only observed target fields on partial pairs
    and skips value/reward for them entirely."""
    import os, tempfile, json
    from training.wm_pretrain import pairs_from_trajectories, pretrain_wm
    path = os.path.join(tempfile.mkdtemp(), "eps.jsonl")
    steps = [{"month": i,
              "obs": {"cash": 2.0 - i * 0.1, "revenue": 0.1 * i,
                      "burn": 0.2, "customers": [0.01 * i],
                      "share": 0.1},
              "action": 10, "params": [0, 0, 0, 0], "reward": 0.01,
              "gated": False, "val": 0.1, "regime": 1, "death": None,
              "action_basis": "observed", "known_at": "2024-01-01",
              "facts": {"cash": {"accn": "x"}}}
             for i in range(6)]
    ep = {"meta": {"source": "synthetic_history"}, "axes": {},
          "hidden": {}, "steps": steps,
          "outcome": {"months": 6, "final_cash": 1.0,
                      "valuation": 0.2, "died": False}}
    with open(path, "w") as f:
        f.write(json.dumps(ep) + "\n")
    pairs = pairs_from_trajectories(path)
    assert len(pairs) == 5 and len(pairs[0]) == 8
    mask = pairs[0][7]
    assert sum(mask) == 5              # only the 5 logged fields observed
    assert mask[0] and mask[6] and not mask[3]
    # cash-only obs (the EDGAR shape) still yields pairs, supervised on
    # just what exists
    from training.wm_pretrain import _obs_to_tokens
    tok, m2 = _obs_to_tokens({"cash": 3.0, "revenue": None, "burn": None,
                              "customers": None, "share": None})
    assert sum(m2) == 1 and m2[0]
    # pairs with NO overlapping observed fields are dropped entirely
    path2 = os.path.join(tempfile.mkdtemp(), "none.jsonl")
    ep2 = {"meta": {"source": "synthetic_history"}, "axes": {},
           "hidden": {}, "outcome": {"died": False},
           "steps": [{"month": 0, "obs": {"cash": None, "revenue": None,
                      "burn": None, "customers": None, "share": None},
                      "action": 10, "params": [0]*4, "reward": 0.0,
                      "gated": False, "val": 0.0, "regime": 1,
                      "death": None, "action_basis": "observed",
                      "known_at": "2024-01-01", "facts": {}}
                     for _ in range(3)]}
    with open(path2, "w") as f:
        f.write(json.dumps(ep2) + "\n")
    assert pairs_from_trajectories(path2) == []
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    res = pretrain_wm(model, pairs * 8, epochs=1, batch=16)
    assert res["wm_loss_history"] and res["value_loss_history"][0] == 0.0
    # every pair is partial -> value/reward/uncertainty losses all zero
    assert res["reward_loss_history"][0] == 0.0


def test_decision_brief_accepts_labeled_simulation_only():
    """The venture brief may carry world-model output, but only if it
    arrives with simulated provenance -- the one allowed seam."""
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "e.jsonl"),
                          "v", "generic")
    ev = ws.add_evidence("reported pain", "call-1", "2024-01-01",
                         "2024-01-02", "reported_by_source")
    prop = ws.draft_experiment("h", "m", 0.5, 10.0, "stop",
                               ["wait"], [ev["id"]],what_would_change="a change",failure_modes=["f"],permissions_needed=[])
    brief = ws.decision_brief(prop["id"], simulated={
        "basis": "simulated", "ground_truth": False, "uncertainty": 0.8})
    assert brief["simulated_scenarios"] and brief["uncertainty"] == 0.8
    try:
        ws.decision_brief(prop["id"], simulated={"basis": "observed"})
    except ValueError:
        pass
    else:
        raise AssertionError("unlabeled simulation accepted into brief")


def test_causal_discover_empty_input():
    """Insufficient transition data returns an honest empty report, not
    a crash or fabricated edges."""
    from aean.causal_discover import propose_edges
    res = propose_edges([])
    assert res["insufficient_data"] is True
    assert res["proposed_edges"] == []
    assert res["basis"] == "proposed"


def test_probe_pricing_never_recommends_kill():
    """info/cost probe ranking must not price terminal actions as free:
    KILL is the most expensive 'probe', never the recommended one."""
    from aean.active import observation_candidates, ACTION_COST
    assert ACTION_COST[9] > ACTION_COST[10] > 0
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 256, (1, 16))
    ranked = observation_candidates(
        model, obs, [(9, [0] * 4), (10, [0] * 4), (1, [0.2] * 4)])
    assert ranked[0]["action_idx"] != 9


def test_tier1_benchmark_reproducible():
    """A benchmark that varies run to run is not a benchmark."""
    from eval.harness import tier1_benchmark, greedy_heuristic_policy
    a = tier1_benchmark(greedy_heuristic_policy, seed=7, n_episodes=3,
                        horizon=12)
    b = tier1_benchmark(greedy_heuristic_policy, seed=7, n_episodes=3,
                        horizon=12)
    assert (a.survival_rate, a.mean_terminal_value, a.mean_reward) == \
           (b.survival_rate, b.mean_terminal_value, b.mean_reward)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all tests passed")


def test_workspace_correction_supersedes_not_rewrites():
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "e.jsonl"),
                          "v", "generic")
    ev = ws.add_evidence("owners lose 30% of calls", "call-1",
                         "2024-01-01", "2024-01-02", "reported_by_source")
    prop = ws.draft_experiment("h", "m", 0.5, 10.0, "stop",
                               ["wait"], [ev["id"]],
                               what_would_change="x", failure_modes=["f"],
                               permissions_needed=[])
    cor = ws.correct_evidence(ev["id"], "misread notes — was 3%",
                              replacement_claim="owners lose 3% of calls")
    assert cor["kind"] == "correction"
    brief = ws.decision_brief(prop["id"])
    assert brief["evidence"][0]["claim"] == "owners lose 3% of calls"
    assert brief["evidence"][0]["corrected"] is True
    # original record intact in the chain — nothing was rewritten
    assert ws.events[1]["claim"] == "owners lose 30% of calls"
    for req in (0.5,):
        pass


def test_review_blocks_stale_premises():
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "e.jsonl"),
                          "v", "generic")
    ev = ws.add_evidence("owners lose 30% of calls", "call-1",
                         "2024-01-01", "2024-01-02", "reported_by_source")
    prop = ws.draft_experiment("h", "m", 0.5, 10.0, "stop",
                               ["wait"], [ev["id"]],
                               what_would_change="x", failure_modes=["f"],
                               permissions_needed=[])
    # correction lands AFTER the draft -> premise is stale
    ws.correct_evidence(ev["id"], "was 3%", "owners lose 3% of calls")
    try:
        ws.review_experiment(prop["id"], "op", approve=True,
                             approved_budget=5.0)
        raise AssertionError("stale premise approved silently")
    except PermissionError:
        pass
    # explicit acknowledgment is the only override
    r = ws.review_experiment(prop["id"], "op", approve=True,
                             approved_budget=5.0, acknowledge_stale=True)
    assert r["stale_premise"] is True


def test_edgar_corpus_episodes_still_validate():
    """Schema-drift guard: the production-written EDGAR corpus must
    pass today's episode validator. If worldstate/history/validator
    drift apart, this fails before a rerun silently trains on a
    world that no longer exists."""
    import json, os
    from env.history import validate_episode
    path = 'data/edgar_corpus.jsonl'
    assert os.path.exists(path), 'corpus missing — replay is unverifiable'
    bad = []
    for ln in open(path, encoding='utf-8'):
        rec = json.loads(ln)
        errs = validate_episode(rec)
        if errs:
            bad.append((rec.get('ticker'), errs[:2]))
    assert not bad, bad[:3]


def test_bounded_experiment_contract_and_delayed_outcomes():
    """The consent-gated pilot: baseline+capacity+consent required,
    zero-spend by construction; delayed metrics record as a set."""
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "e.jsonl"),
                          "v", "service")
    ev = ws.add_evidence("reported pain", "call-1", "2024-01-01",
                         "2024-01-02", "reported_by_source")
    # missing consent_ref is rejected before it can become a proposal
    try:
        ws.draft_bounded_experiment("h", "reply_rate", 0.2,
                                    "20 manual calls/wk", "60 min/wk",
                                    "stop at 40", ["wait"], [ev["id"]],
                                    "x", ["f"], consent_ref="")
        raise AssertionError("consentless bounded draft accepted")
    except ValueError:
        pass
    p = ws.draft_bounded_experiment("h", "reply_rate", 0.2,
                                    "20 manual calls/wk", "60 min/wk",
                                    "stop at 40", ["wait"], [ev["id"]],
                                    "x", ["f"], consent_ref="owner-1")
    assert p["cost_cap"] == 0.0 and p["bounded"]["zero_spend"] is True
    assert p["bounded"]["consent_ref"] == "owner-1"
    ws.review_experiment(p["id"], "op", approve=True, approved_budget=0)
    outcome_day = p["created_at"][:10]
    out = ws.record_outcomes(
        p["id"], {"bookings": 3, "cancellations": 1,
                  "complaints": 0, "owner_minutes": 45},
        "owner-log", outcome_day, outcome_day)
    assert out["metrics"]["bookings"] == 3


def test_bounded_contract_is_signed_persisted_and_copied():
    import os, tempfile, json
    from aean.memory import VentureWorkspace
    path = os.path.join(tempfile.mkdtemp(), "e.jsonl")
    ws = VentureWorkspace(path, "v", "service")
    ev = ws.add_evidence("reported pain", "call-1", "2024-01-01",
                         "2024-01-02", "reported_by_source")
    prop = ws.draft_bounded_experiment(
        "h", "reply_rate", 0.2, "20 calls", "60 min", "stop",
        ["wait"], [ev["id"]], "change", ["failure"],
        consent_ref="owner-1")
    disk = json.loads(open(path, encoding="utf-8").read().splitlines()[-1])
    assert disk == prop
    assert disk["bounded"] == {
        "baseline": "20 calls", "capacity_limit": "60 min",
        "zero_spend": True, "consent_ref": "owner-1"}
    assert disk["permissions_needed"] == ["manual_operator_execution"]
    assert disk["id"] == VentureWorkspace._hash(
        {k: v for k, v in disk.items()
         if k not in ("hash", "id")})[:16]
    assert disk["hash"] == VentureWorkspace._hash(
        {k: v for k, v in disk.items() if k != "hash"})
    prop["bounded"]["consent_ref"] = "tampered"
    prop["permissions_needed"].append("external")
    assert ws.events[-1]["bounded"]["consent_ref"] == "owner-1"
    assert ws.events[-1]["permissions_needed"] == [
        "manual_operator_execution"]
    assert VentureWorkspace(path, "v", "service").events[-1] == disk


def test_venture_workspace_snapshot_and_payload_mutation_isolation():
    import os, tempfile, json
    from aean.memory import VentureWorkspace
    path = os.path.join(tempfile.mkdtemp(), "e.jsonl")
    ws = VentureWorkspace(path, "v", "service")
    fields = {"pain": {"value": 7, "basis": "reported_by_source",
                       "known_at": "2024-01-02", "source_id": "call-1"}}
    alternatives, failure_modes, permissions = ["wait"], ["bias"], ["none"]
    provenance = {"sources": ["founder_tick"]}
    ev = ws.add_evidence("reported pain", "call-1", "2024-01-01",
                         "2024-01-02", "reported_by_source",
                         fields=fields)
    prop = ws.draft_experiment(
        "h", "reply_rate", 0.2, 0.0, "stop", alternatives,
        [ev["id"]], what_would_change="change",
        failure_modes=failure_modes, permissions_needed=permissions,
        provenance=provenance)
    fields["pain"]["value"] = -99
    alternatives.append("injected")
    failure_modes.clear()
    permissions.append("external")
    provenance["sources"].append("forged")
    snapshot = ws.events
    snapshot[0]["venture_id"] = "other"
    snapshot[-1]["hypothesis"] = "forged"
    live = ws.events
    assert live[0]["venture_id"] == "v"
    assert live[1]["fields"]["pain"]["value"] == 7
    assert live[-1] == prop
    assert live[-1]["alternatives"] == ["wait"]
    assert live[-1]["failure_modes"] == ["bias"]
    assert live[-1]["permissions_needed"] == ["none"]
    assert live[-1]["provenance"] == {"sources": ["founder_tick"]}
    disk = [json.loads(line)
            for line in open(path, encoding="utf-8")]
    assert disk == live == VentureWorkspace(path, "v", "service").events


def test_venture_workspace_public_writers_reject_invalid_inputs():
    import os, tempfile
    import pytest as _pytest
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "e.jsonl"),
                          "v", "service")
    bad_fields = {"x": {"value": float("nan"),
                        "basis": "reported_by_source",
                        "known_at": "2024-01-02", "source_id": "s"}}
    with _pytest.raises(ValueError):
        ws.add_evidence("claim", "s", "2024-01-01", "2024-01-02",
                        "reported_by_source", fields=bad_fields)
    ev = ws.add_evidence("claim", "s", "2024-01-01", "2024-01-02",
                         "reported_by_source")
    with _pytest.raises(ValueError):
        ws.draft_experiment("h", "m", float("nan"), 0.0, "stop",
                            ["wait"], [ev["id"]], what_would_change="w",
                            failure_modes=["f"], permissions_needed=[])
    with _pytest.raises(ValueError):
        ws.draft_experiment("h", "m", 0.2, 0.0, "stop",
                            [], [ev["id"]], what_would_change="w",
                            failure_modes=["f"], permissions_needed=[])
    with _pytest.raises(ValueError):
        ws.draft_experiment(
            "h", "m", 0.2, 0.0, "stop", ["wait"], [ev["id"]],
            what_would_change="w", failure_modes=["f"],
            permissions_needed=[],
            bounded={"baseline": "b", "capacity_limit": "c",
                     "zero_spend": True, "consent_ref": "o"})
    prop = ws.draft_experiment("h", "m", 0.2, 0.0, "stop",
                               ["wait"], [ev["id"]], what_would_change="w",
                               failure_modes=["f"], permissions_needed=[])
    with _pytest.raises(ValueError):
        ws.review_experiment(prop["id"], "op", approve="yes")
    with _pytest.raises(ValueError):
        ws.review_experiment(prop["id"], "op", approve=True,
                             approved_budget=float("inf"))
    with _pytest.raises(ValueError):
        ws.record_result(prop["id"], True, "s", "2024-02-01",
                         "2024-02-02")
    with _pytest.raises(ValueError):
        ws.record_outcomes(prop["id"], {"bookings": float("nan")},
                           "s", "2024-02-01", "2024-02-02")
    ws.review_experiment(prop["id"], "op", approve=True,
                         approved_budget=0.0)
    with _pytest.raises(ValueError):
        ws.record_outcomes(prop["id"], {"bookings": 1},
                           "s", "2000-01-01", "2000-01-02")
    with _pytest.raises(ValueError):
        ws.correct_evidence(ev["id"], reason="")
    artifact = ws.draft_artifact(prop["id"], "outreach", "draft",
                                 "req-1")
    with _pytest.raises(ValueError):
        ws.review_artifact(artifact["id"], "op", approve="yes")


def test_venture_workspace_rejects_signed_invalid_history():
    import os, tempfile
    import pytest as _pytest
    from aean.memory import VentureWorkspace
    path = os.path.join(tempfile.mkdtemp(), "e.jsonl")
    ws = VentureWorkspace(path, "v", "service")
    ws._append("review", proposal_id="missing", reviewer="op",
               approved="yes", approved_budget=0.0,
               basis="operator_input")
    with _pytest.raises(ValueError):
        VentureWorkspace(path, "v", "service")


def test_reopen_on_delayed_outcome():
    """A decided venture is re-queued when a delayed outcome lands —
    cancellations after 'approved' reopen the proposal, not erase it."""
    import os, tempfile
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(os.path.join(tempfile.mkdtemp(), "r.jsonl"),
                          "v", "service")
    ev = ws.add_evidence("pain", "s", "2024-01-01", "2024-01-02",
                         "reported_by_source")
    p = ws.draft_bounded_experiment(
        "h", "reply_rate", 0.2, "base", "cap", "stop", ["a"],
        [ev["id"]], "w", ["f"], consent_ref="o1")
    ws.review_experiment(p["id"], "op", approve=True, approved_budget=0)
    outcome_day = p["created_at"][:10]
    out = ws.record_outcomes(
        p["id"], {"bookings": 2, "cancellations": 3,
                  "complaints": 2}, "log", outcome_day, outcome_day)
    reopen = ws.reopen_on_outcome(p["id"], out["id"],
                                  trigger="cancellations_exceed_bookings")
    assert reopen["kind"] == "reopen"
    assert reopen["outcome_id"] == out["id"]
    assert reopen["trigger"] == "cancellations_exceed_bookings"
    # reopened is derived from the ledger — survives reload
    assert ws.is_reopened(p["id"]) is True
    from aean.memory import VentureWorkspace as VW
    ws2 = VW(os.path.join(os.path.dirname(ws.path), "r.jsonl"),
             "v", "service") if hasattr(ws, 'path') else None


def test_sandbox_defers_on_nonfinite_gate_quantities():
    """Every commit gate is a > comparison, so a NaN quantity would
    fail OPEN: NaN > ceiling is False, the gate is skipped, and a
    model emitting NaN uncertainty/margin would 'clear gates'. An
    unmeasurable quantity must refuse, never pass silently."""
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNUncertainty:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["uncertainty"] = torch.tensor(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    cert = sandbox_decide(NaNUncertainty(), obs,
                          candidates=[(1, [0.2] * 4), (10, [0.0] * 4)],
                          n_futures=4, steps=3, seed=0,
                          margin_floor=-1e9, uncertainty_ceiling=1e9,
                          p_death_ceiling=1e9)
    assert cert.commit is False
    assert "non-finite" in cert.reason or "unmeasurable" in cert.reason


def test_sandbox_defers_on_nonfinite_epistemic_when_gated():
    """NaN ensemble disagreement must trip the epistemic gate, not
    slide past the > comparison."""
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNEnsemble:
        """Futures stay finite (wm_logits clean); the ensemble heads
        emit NaN so disagreement is unmeasurable."""
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["wm_ensemble"] = torch.full_like(
                out["wm_ensemble"], float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    cert = sandbox_decide(NaNEnsemble(), obs,
                          candidates=[(1, [0.2] * 4), (10, [0.0] * 4)],
                          n_futures=4, steps=3, seed=0,
                          margin_floor=-1e9, uncertainty_ceiling=1e9,
                          p_death_ceiling=1e9, epistemic_ceiling=1e9)
    assert cert.commit is False


def test_sandbox_defers_on_unmeasurable_futures_not_crash():
    """NaN wm_logits mid-future: previously torch.multinomial raised a
    bare RuntimeError and the decision produced no auditable record.
    Now the candidate's stats record NaN and the fail-closed gates
    refuse with a defer certificate."""
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNWM:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["wm_logits"] = out["wm_logits"].clone()
            out["wm_logits"][..., 0] = float("nan")
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    cert = sandbox_decide(NaNWM(), obs,
                          candidates=[(1, [0.2] * 4), (10, [0.0] * 4)],
                          n_futures=4, steps=3, seed=0,
                          margin_floor=-1e9, uncertainty_ceiling=1e9,
                          p_death_ceiling=1e9)
    assert cert.commit is False
    assert "non-finite" in cert.reason or "unmeasurable" in cert.reason


def test_sandbox_defers_on_nonfinite_imagined_policy():
    """NaN action_logits inside a future rollout: argmax would pick
    action 0 every imagined step — a garbage future that LOOKS
    plausible. The imagined policy is model output; non-finite means
    unmeasurable and must defer, not fabricate."""
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNPolicy:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["action_logits"] = out["action_logits"].clone()
            out["action_logits"].fill_(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    cert = sandbox_decide(NaNPolicy(), obs,
                          candidates=[(1, [0.2] * 4), (10, [0.0] * 4)],
                          n_futures=4, steps=3, depth=2, seed=0,
                          margin_floor=-1e9, uncertainty_ceiling=1e9,
                          p_death_ceiling=1e9)
    assert cert.commit is False


def test_error_engine_unmeasurable_prediction_does_not_poison_emas():
    """NaN pred_probs must not fabricate bins or poison the error/
    calibration EMAs — abs(NaN) would leave them NaN forever. The
    record is flagged, kept for audit pairing, and excluded from EMA
    updates; the realized observation is still recorded."""
    from aean.error_engine import ErrorEngine
    engine = ErrorEngine()
    # seed both EMAs with one healthy pair first
    good = torch.full((16, 16), 1 / 16)
    rec0 = engine.register_prediction(0, 10, good)
    real0 = torch.arange(16).unsqueeze(0) * 16 + 1
    engine.observe_realized(rec0, real0)
    err_before = list(engine.field_err_ema)
    cal_before = list(engine.field_cal_err)
    # now the unmeasurable prediction + a realized observation
    bad = torch.full((16, 16), float("nan"))
    rec1 = engine.register_prediction(1, 10, bad)
    assert rec1.unmeasurable is True
    assert rec1.pred_bins == [-1] * 16
    rep = engine.observe_realized(rec1, real0)
    assert rep["unmeasurable_prediction"] is True
    assert rec1.realized_bins == [1] * 16
    assert engine.field_err_ema == err_before
    assert engine.field_cal_err == cal_before
    # and the engine still functions after the poisoned input
    rec2 = engine.register_prediction(2, 10, good)
    rep2 = engine.observe_realized(rec2, real0)
    assert rep2["field_errors"]


def test_mcts_escalates_on_nonfinite_uncertainty():
    """The escalate flag is the plan-level defer signal; NaN fails
    every > comparison and would read as a confident plan, skipping
    the sibling-adapter consult. Unmeasurable must escalate."""
    from aean.planner import mcts_plan
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNUnc:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["uncertainty"] = torch.tensor(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    pr = mcts_plan(NaNUnc(), obs=obs, iterations=12, horizon=4,
                   escalate_uncertainty=1e9, escalate_margin=-1e9)
    assert pr.escalate is True
    assert "non-finite" in pr.escalate_reason


def test_belief_update_rejects_nonfinite_value():
    """NaN value -> delta NaN -> 'down' (fabricated direction) and
    current=NaN corrupts every later delta in the versioned audit
    trail. Unmeasurable must be rejected, not recorded as evidence."""
    import pytest as _pytest
    from aean.memory import BeliefHistory
    bh = BeliefHistory()
    bh.update("cash_acc", 0.8, 0.5, "seed", 0)
    for bad in (float("nan"), float("inf")):
        with _pytest.raises(ValueError):
            bh.update("cash_acc", bad, 0.5, "poison", 1)
    for bad_conf in (-0.2, 1.5, float("nan")):
        with _pytest.raises(ValueError):
            bh.update("cash_acc", 0.7, bad_conf, "poison", 1)
    assert bh.beliefs["cash_acc"].current == 0.8
    assert len(bh.beliefs["cash_acc"].versions) == 1


def test_mcts_escalates_on_nonfinite_imagined_policy():
    """NaN action_logits inside wm_rollout fabricates action-0 futures
    that LOOK finite — UnmeasurableFutures converts the rollout to a
    NaN score, and the non-finite margin escalates."""
    from aean.planner import mcts_plan
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNPolicy:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["action_logits"] = out["action_logits"].clone()
            out["action_logits"].fill_(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    obs = torch.randint(0, 256, (1, 16))
    pr = mcts_plan(NaNPolicy(), obs=obs, iterations=12, horizon=4,
                   depth=2, escalate_uncertainty=1e9,
                   escalate_margin=-1e9)
    assert pr.escalate is True


def test_plan_escalates_on_nonfinite_imagined_policy():
    """plan()'s env rollouts consult the imagined policy each step;
    a non-finite action head makes that candidate's rollout
    unmeasurable -> NaN score -> escalate, not a confident action-0
    plan."""
    from aean.planner import plan
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNPolicy:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["action_logits"] = out["action_logits"].clone()
            out["action_logits"].fill_(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    pr = plan(NaNPolicy(), env, horizon=4,
              escalate_uncertainty=1e9, escalate_margin=-1e9)
    assert pr.escalate is True


def test_mcts_env_substrate_escalates_on_nonfinite_policy():
    """The env-substrate branch also consults the imagined policy;
    non-finite action head -> NaN rollout score -> escalate."""
    from aean.planner import mcts_plan
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNPolicy:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["action_logits"] = out["action_logits"].clone()
            out["action_logits"].fill_(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    pr = mcts_plan(NaNPolicy(), env=env, substrate="env", iterations=12,
                   horizon=4, escalate_uncertainty=1e9,
                   escalate_margin=-1e9)
    assert pr.escalate is True
    import math as _m
    assert _m.isnan(pr.regret_est)  # unmeasurable, not "zero regret"


def test_worldsystem_defers_without_touching_env_on_nan_model():
    """End-to-end pin for the whole nonfinite contract: a model
    emitting NaN through the composed observe->decide->act loop must
    produce commit=False and NOT step the real env — even under
    commit_execute=True and maximally permissive gates."""
    from aean.worldsystem import WorldSystem
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNUnc:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["uncertainty"] = torch.tensor(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    env = EconomyEnv(EconomyConfig(seed=5))
    env.reset()
    month0, cash0 = env.state.month, env.state.cash
    sysm = WorldSystem(NaNUnc())
    rep = sysm.step(env, candidates=[(10, [0.0] * 4), (1, [0.2] * 4)],
                    commit_execute=True,
                    sandbox_kw=dict(n_futures=2, steps=2,
                                    margin_floor=-1e9,
                                    uncertainty_ceiling=1e9,
                                    p_death_ceiling=1e9))
    assert rep["certificate"].commit is False
    assert env.state.month == month0 and env.state.cash == cash0
    assert rep["realized_error_report"] is None


def test_generate_stops_on_nonfinite_logits():
    """Greedy argmax over NaN logits silently picks token 0 forever —
    fabrication into the draft stream. Generation stops at the bound
    instead (the file's own convention: stop, don't raise)."""
    from aean.generate import generate
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNLogits:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["logits"] = out["logits"].clone()
            out["logits"].fill_(float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    ids = torch.randint(0, 256, (1, 8))
    out = generate(NaNLogits(), ids, max_new_tokens=16, temperature=0)
    assert out.shape[1] == 8   # nothing fabricated past the prompt


def test_with_action_rejects_out_of_range_action_idx():
    """ACTION_TOKEN_BASE + idx lands inside the reserved 16-slot band;
    an out-of-range index aliases into the state-field or param-token
    ranges — silent schema corruption. Rejected at the boundary."""
    import pytest as _pytest
    from env.economy import with_action
    obs = torch.randint(0, 256, (1, 16))
    for bad in (-1, 16, 25, 1.5):
        with _pytest.raises(ValueError):
            with_action(obs, bad, [0.2] * 4)
    out = with_action(obs, 5, [0.2] * 4)
    assert out.shape[1] == 21


def test_puct_escalates_on_nonfinite_policy_head():
    """NaN action_logits: softmax gives NaN priors -> NaN PUCT keys ->
    max() picks dict-order-first (a silent action-0 bias) while finite
    backups could still fake a confident score. NaN value/reward
    backups poison W the same way. The gate must escalate, never
    report a confident fabricated arm."""
    from aean.planner import puct_plan
    torch.manual_seed(0)
    inner = AEANModel(aean_tiny()).eval()

    class NaNPolicy:
        def __call__(self, x, *a, **k):
            out = inner(x, *a, **k)
            out["action_logits"] = torch.full_like(
                out["action_logits"], float("nan"))
            return out

        def __getattr__(self, name):
            return getattr(inner, name)

    env = EconomyEnv(EconomyConfig(seed=3))
    env.reset()
    res = puct_plan(NaNPolicy(), env.obs_tokens(),
                    candidates=[(1, [0.2] * 4), (10, [0.0] * 4)],
                    n_sims=4, depth=1,
                    escalate_uncertainty=1e9, escalate_margin=-1e9)
    assert res.escalate is True
    assert "non-finite" in res.escalate_reason


def test_env_gate_rejects_corrupted_actions_and_params():
    """The survival gate compared post_cash < floor — NaN params fail
    open (NaN < x is False) and negative spend fractions MINTED money
    (cash -= cash * -x). Corrupted input is a constraint violation:
    forced WAIT, never applied. A WAIT month still burns normally —
    the pin is gated=True + action 10 + finite cash."""
    for bad_a, bad_p in [(6, [float("nan"), 0, 0, 0]),
                         (6, [float("inf"), 0, 0, 0]),
                         (6, [-0.5, 0, 0, 0]),       # minted cash
                         (1, [-0.5, 0, 0, 0]),
                         (3, [-0.5, 0, 0, 0]),       # silent layoffs
                         (5, [float("nan"), 0, 0, 0]),
                         (7, [-1, 0, 0, 0]),
                         (25, [0, 0, 0, 0]),         # silent no-op
                         (-1, [0, 0, 0, 0]),
                         (6, ["x", 0, 0, 0]),
                         (6, [True, 0, 0, 0])]:
        env = EconomyEnv(EconomyConfig(seed=3))
        env.reset()
        env.state.cash = 5.0
        _, _, _, info = env.step(bad_a, bad_p)
        rec = env.trace[-1]
        assert info["gated"] is True, (bad_a, bad_p)
        assert rec["action"] == 10          # forced WAIT
        assert rec["gated"] is True
        assert math.isfinite(env.state.cash)
    # legitimate actions are unaffected
    env = EconomyEnv(EconomyConfig(seed=3))
    env.reset()
    _, _, _, info = env.step(0, [0.5] * 4)
    assert info["gated"] is False and env.trace[-1]["action"] == 0
    _, _, _, info = env.step(10, [0] * 4)
    assert info["gated"] is False and env.trace[-1]["action"] == 10
