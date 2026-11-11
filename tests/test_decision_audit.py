"""Tests for the decision-audit machinery: continuous-action conditioning,
last-frame dead detection, paired counterfactual determinism, and the
attribution aggregation."""
import copy

import pytest
import torch

from aean.planner import persist_step
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import (EconomyEnv, EconomyConfig, with_action,
                         N_STATE_FIELDS, BINS_PER_FIELD)
from eval.decision_audit import (ObsSeq, audit_episode, aggregate,
                                 paired_branch, perturb_last_frame,
                                 sensitivity_profile, spearman)
from env.generation import sample_axes
import random


def _env(seed=0, **kw):
    return EconomyEnv(EconomyConfig(horizon_months=24, seed=seed, **kw))


def test_with_action_float_path():
    """Continuous obs get the action as normalized scalar + raw params,
    not token ids -- RankerCont consumes floats."""
    env = _env()
    env.reset(axes=sample_axes(random.Random(0)))
    obs = env.obs_features()
    out = with_action(obs, 5, [0.3, 0.2, 0.0, 0.0])
    assert out.dtype == torch.float32
    assert out.shape == (1, N_STATE_FIELDS + 5)
    assert abs(out[0, N_STATE_FIELDS].item() - 0.5) < 1e-6
    assert abs(out[0, N_STATE_FIELDS + 1].item() - 0.3) < 1e-6


def test_persist_step_last_frame_dead():
    """Windowed obs: dead must read the LAST frame's cash, not the
    oldest. Cash bin 0 in an old frame is not a death sentence."""
    rk = make_ranker("gru").eval()
    env = _env()
    env.reset(axes=sample_axes(random.Random(0)))
    cur = env.obs_tokens()[0]
    old = cur.clone()
    old[0] = 0                        # oldest frame: cash bin 0 (dead)
    live_seq = torch.cat([old, cur]).unsqueeze(0)   # last frame alive
    _, _, dead, _ = persist_step(rk, live_seq, 10, [0.0] * 4,
                               transition=PersistTransition())
    assert not dead
    dead_seq = torch.cat([cur, old]).unsqueeze(0)   # last frame dead
    _, _, dead, _ = persist_step(rk, dead_seq, 10, [0.0] * 4,
                               transition=PersistTransition())
    assert dead


def test_paired_branch_determinism_and_restore():
    """Same (rng_key, rep) -> identical branch results (paired noise);
    replays must not corrupt the realized trace beyond the step taken."""
    env = _env()
    env.reset(axes=sample_axes(random.Random(0)))
    snap = env.snapshot()
    a = paired_branch(env, snap, 10, [0.0] * 4, cf_depth=6,
                      rng_key=42, rep=0)
    b = paired_branch(env, snap, 10, [0.0] * 4, cf_depth=6,
                      rng_key=42, rep=0)
    assert a["ret"] == b["ret"] and a["min_cash"] == b["min_cash"]
    # different rep -> shared noise varies (results may differ or not,
    # but the stream must be seeded, i.e. rep is part of the key)
    env.restore(copy.deepcopy(snap))
    assert env.state.cash == snap["state"].cash


def test_perturb_last_frame():
    env = _env()
    env.reset(axes=sample_axes(random.Random(0)))
    tok = env.obs_tokens()
    p = perturb_last_frame(tok, 0)
    assert p[0, 0].item() == min(BINS_PER_FIELD - 1, tok[0, 0] + 1)
    f = env.obs_features()
    pf = perturb_last_frame(f, 0)
    assert abs(pf[0, 0].item() - (f[0, 0] + 1 / BINS_PER_FIELD)) < 1e-6


def test_spearman_known():
    assert abs(spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1.0) < 1e-9
    assert abs(spearman([1, 2, 3, 4], [40, 30, 20, 10]) + 1.0) < 1e-9


def test_audit_episode_records_wellformed():
    """A tiny audit episode produces steps with head internals, realized
    errors, and -- where the ranker diverges from rules -- paired deltas."""
    rk = make_ranker("gru").eval()
    obsseq = ObsSeq(kind="gru", window=1)
    env = _env(seed=710001)
    ep = audit_episode(env, sample_axes(random.Random(710001)), rk,
                       obsseq,
                       step_fn=lambda m, o, a, p: persist_step(
                           m, o, a, p, transition=PersistTransition()),
                       n_sims=4, depth=2, horizon=6, cf_depth=4,
                       reps=1, rng_key_base=1)
    assert 1 <= len(ep["steps"]) <= 6
    for st in ep["steps"]:
        assert st.unc >= 0 and st.abs_r_err is not None
        assert 0 <= st.a_rk <= 10
        if st.diverged:
            assert st.delta is not None
            assert 0.0 <= st.died_rk <= 1.0
        else:
            assert st.delta is None


def test_aggregate_structure():
    rk = make_ranker("gru").eval()
    obsseq = ObsSeq(kind="gru", window=1)
    env = _env(seed=3)
    ep = audit_episode(env, sample_axes(random.Random(3)), rk, obsseq,
                       step_fn=lambda m, o, a, p: persist_step(
                           m, o, a, p, transition=PersistTransition()),
                       n_sims=4, depth=2, horizon=4, cf_depth=3,
                       reps=1, rng_key_base=7)
    agg = aggregate([ep])
    assert agg["n_decisions"] == len(ep["steps"])
    assert 0.0 <= agg["divergence_rate"] <= 1.0
    assert "regret_cells" in agg and "uncertainty" in agg
    assert "coverage" in agg["uncertainty"]


def test_collect_cf_pairs_wellformed():
    """Counterfactual pairs carry both realized arms from one snapshot;
    the cf tuple layout must match pretrain_ranker_pairwise's indexing."""
    from training.wm_pretrain import collect_cf_pairs
    pairs, cf = collect_cf_pairs(n_episodes=2, seed=11, horizon=5,
                               n_alt=2)
    assert len(cf) >= 2 * len(pairs) * 0.5   # some steps end episodes
    for obs, a1, p1, r1, a2, p2, r2, d_ret in cf:
        assert obs.shape == (1, N_STATE_FIELDS)
        assert 0 <= a1 <= 10 and 0 <= a2 <= 10
        assert isinstance(r1, float) and isinstance(r2, float)
        assert not (a1 == a2 and abs(p1[0] - p2[0]) < 0.05)
        # default cf_depth=1: the appended paired-return delta equals
        # the 1-step reward delta pretrain_ranker_pairwise falls back to
        assert d_ret == pytest.approx(r2 - r1)


def test_pretrain_ranker_pairwise_runs():
    from training.wm_pretrain import collect_cf_pairs
    from training.ranker_pretrain import pretrain_ranker_pairwise
    pairs, cf = collect_cf_pairs(n_episodes=2, seed=13, horizon=5,
                               n_alt=1)
    rk = make_ranker("gru")
    hist = pretrain_ranker_pairwise(rk, pairs, cf, epochs=1,
                                    rank_weight=1.0)
    assert "rank_loss_history" in hist
    assert len(hist["rank_loss_history"]) == 1
    assert hist["rank_loss_history"][0] >= 0


def test_sensitivity_profile_shape():
    rk = make_ranker("gru").eval()
    env = _env()
    env.reset(axes=sample_axes(random.Random(0)))
    seq = env.obs_tokens()
    sp = sensitivity_profile(rk, seq, 10, [0.0] * 4)
    assert len(sp["value"]) == N_STATE_FIELDS
    assert len(sp["reward"]) == N_STATE_FIELDS
    assert all(v >= 0 for v in sp["value"])
