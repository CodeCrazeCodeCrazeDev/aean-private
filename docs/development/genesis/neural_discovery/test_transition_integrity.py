"""Run against the pinned Devin checkout with PYTHONPATH=."""

import torch

from env.economy import EconomyConfig, EconomyEnv
from ops.unified_core import K3LoopTransition
from transition_integrity import executed_history, record_step


def test_value_join_creates_false_history_for_an_episode_start():
    model = K3LoopTransition(19, 11, h=16, d=8, hist_k=2)
    observation = torch.zeros(1, 19)
    another = torch.ones(1, 19)
    # Two independent episode starts with equal observed values.
    pairs = [(observation, 10, [0.0] * 4, 0.0, True, another),
             (another, 6, [0.3] * 4, 0.0, True, observation)]
    assert model._reconstruct_histories(pairs)[0].count_nonzero() != 0
    assert executed_history([], 2) == ()


def test_forced_wait_has_distinct_proposal_and_executed_identity():
    env = EconomyEnv(EconomyConfig(seed=71))
    env.reset()
    env.state.cash = 0.01
    record = record_step(env, 1, [1.0, 0, 0, 0], 2)
    assert record.proposed_action == 1
    assert record.executed_action == 10
    assert record.training_pair()[1:3] == (10, [0.0] * 4)
    assert executed_history(env.trace, 2) == ((10, 0.0),)


def test_same_snapshot_choices_are_order_independent():
    env = EconomyEnv(EconomyConfig(seed=71))
    env.reset()
    snapshot = env.snapshot()

    def collect(order):
        outcomes = {}
        for action in order:
            env.restore(snapshot)
            row = record_step(env, action, [0.2, 0, 0, 0], 2)
            outcomes[action] = row.next_observation
        return outcomes

    forward = collect([0, 10])
    reverse = collect([10, 0])
    for action, outcome in forward.items():
        torch.testing.assert_close(outcome, reverse[action], rtol=0, atol=0)


def test_legacy_collector_labels_forced_wait_with_requested_action(monkeypatch):
    from training import wm_pretrain

    class GatedEconomy(EconomyEnv):
        def _gated(self, action, params):
            return action == 1

    monkeypatch.setattr(wm_pretrain, "EconomyEnv", GatedEconomy)
    proposal = lambda env: (1, [1.0, 0, 0, 0])
    pairs = wm_pretrain.collect_pairs(1, horizon=1, explore_frac=0, policy_fn=proposal)
    assert pairs[0][1] == 1  # legacy label
    env = GatedEconomy(EconomyConfig(seed=71))
    env.reset()
    assert record_step(env, *proposal(env), 2).training_pair()[1] == 10


def test_training_features_use_executed_action_and_explicit_history():
    from transition_integrity import training_features

    env = EconomyEnv(EconomyConfig(seed=71))
    env.reset()
    env.state.cash = 0.01
    model = K3LoopTransition(19, 11, h=16, d=8, hist_k=2)
    first = record_step(env, 1, [1.0, 0, 0, 0], 2)
    second = record_step(env, 10, [0.0] * 4, 2)
    features = training_features(model, [second, first])
    assert features[:, 19:30].argmax(1).tolist() == [10, 10]
    assert features[1, -24:].count_nonzero() == 0
    assert features[0, -12:].nonzero().flatten().tolist() == [10]
