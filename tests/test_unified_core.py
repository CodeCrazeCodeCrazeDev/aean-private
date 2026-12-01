import torch
from ops.unified_core import UnifiedCognitiveCore, NeuralTransitionModel
from aean.ranker import make_ranker
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from env.economy import EconomyEnv, EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD

torch.set_num_threads(1)


def _core(seed=0):
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(2, seed=seed, horizon=8), epochs=1)
    return UnifiedCognitiveCore(rk)


def test_transition_output_valid_token_ranges():
    tm = NeuralTransitionModel(N_STATE_FIELDS, 11,
                               bins_per_field=BINS_PER_FIELD)
    env = EconomyEnv(EconomyConfig(seed=0))
    env.reset()
    obs = env.obs_tokens()
    nxt = tm.next_tokens(obs, 0, [0.1] * 4)
    assert nxt.shape == obs.shape
    off = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    assert (nxt[0] >= off).all()
    assert (nxt[0] < off + BINS_PER_FIELD).all()


def test_observe_and_consolidate_changes_weights():
    core = _core()
    pairs = collect_pairs(3, seed=1, horizon=8, explore_frac=0.8)
    core.observe_many(pairs)
    assert len(core.buffer) == len(pairs)
    before = {k: v.clone() for k, v in core.transition.state_dict().items()}
    rec = core.consolidate(wm_epochs=5)
    after = core.transition.state_dict()
    assert rec["wm_final_loss"] is not None
    assert any(not torch.equal(before[k], after[k]) for k in before)


def test_rollback_restores_exact_weights():
    core = _core()
    core.observe_many(collect_pairs(3, seed=1, horizon=8, explore_frac=0.8))
    core.consolidate(wm_epochs=3)
    w1 = {k: v.clone() for k, v in core.transition.state_dict().items()}
    core.consolidate(wm_epochs=3)
    core.rollback()
    w2 = core.transition.state_dict()
    assert all(torch.equal(w1[k], w2[k]) for k in w1)


def test_checkpoint_cap_bounded():
    core = _core()
    core.max_checkpoints = 2
    core.observe_many(collect_pairs(3, seed=1, horizon=8, explore_frac=0.8))
    for _ in range(4):
        core.consolidate(wm_epochs=1)
    assert len(core.checkpoints) == 2


def test_decide_returns_valid_proposal():
    core = _core()
    core.observe_many(collect_pairs(2, seed=1, horizon=8, explore_frac=0.8))
    core.consolidate(wm_epochs=3)
    env = EconomyEnv(EconomyConfig(seed=3))
    env.reset()
    a, p = core.decide(env, n_sims=4, depth=2)
    assert isinstance(a, int) and 0 <= a < 11
    assert len(p) == 4 and all(isinstance(x, float) for x in p)


def test_no_regime_input_in_decision_path():
    """structural unification: decide() accepts only the env - there is
    no regime parameter, no routing flag, no memory-override hook"""
    import inspect
    sig = inspect.signature(UnifiedCognitiveCore.decide)
    assert list(sig.parameters) == ["self", "env", "n_sims", "depth"]


def test_k3loop_transition_valid_and_reversible():
    from ops.unified_core import K3LoopTransition
    tm = K3LoopTransition(N_STATE_FIELDS, 11, bins_per_field=BINS_PER_FIELD)
    env = EconomyEnv(EconomyConfig(seed=0))
    env.reset()
    obs = env.obs_tokens()
    nxt = tm.next_tokens(obs, 0, [0.1] * 4)
    off = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    assert (nxt[0] >= off).all() and (nxt[0] < off + BINS_PER_FIELD).all()
    assert len(tm.last_drifts) == tm.loop_passes
    assert all(abs(d) < 1e6 for d in tm.last_drifts)


def test_k3loop_train_and_decide():
    from ops.unified_core import K3LoopTransition
    core = _core()
    core.transition = K3LoopTransition(N_STATE_FIELDS, 11,
                                       bins_per_field=BINS_PER_FIELD)
    core.observe_many(collect_pairs(2, seed=1, horizon=8, explore_frac=0.8))
    rec = core.consolidate(wm_epochs=2)
    assert rec["wm_final_loss"] is not None
    env = EconomyEnv(EconomyConfig(seed=3))
    env.reset()
    a, p = core.decide(env, n_sims=4, depth=2)
    assert isinstance(a, int) and 0 <= a < 11
