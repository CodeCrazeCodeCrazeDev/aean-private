"""Tests for training/reward_probe.py — degenerate-reward tripwire."""

import json

from training.reward_probe import (PROBE_ID, probe_episode,
                                   probe_records)


def _ep(steps):
    return {"meta": {"source": "synthetic"}, "steps": steps}


def _step(obs, action=0, reward=0.0):
    return {"obs": obs, "action": action,
            "params": [0.2] * 4, "reward": reward}


def test_clean_episode_passes():
    ep = _ep([_step({"cash": 100}, action=1, reward=0.1),
              _step({"cash": 110}, action=2, reward=0.2),
              _step({"cash": 120}, action=3, reward=-0.1)])
    assert probe_episode(ep) == []


def test_reward_without_effect_flagged():
    ep = _ep([_step({"cash": 100}, reward=0.0),
              _step({"cash": 100}, reward=5.0)])  # obs unchanged
    assert "reward_without_effect" in probe_episode(ep)


def test_same_obs_new_reward_after_change_is_fine():
    ep = _ep([_step({"cash": 100}, reward=0.0),
              _step({"cash": 90}, reward=0.5)])
    assert "reward_without_effect" not in probe_episode(ep)


def test_constant_action_with_varying_reward_flagged():
    ep = _ep([_step({"cash": 100}, action=4, reward=0.0),
              _step({"cash": 90}, action=4, reward=3.0),
              _step({"cash": 80}, action=4, reward=-1.0)])
    assert "constant_action_variance" in probe_episode(ep)


def test_uniform_nonzero_reward_flagged():
    ep = _ep([_step({"cash": 1}, action=0, reward=7.0),
              _step({"cash": 2}, action=1, reward=7.0)])
    assert "uniform_nonzero_reward" in probe_episode(ep)


def test_uniform_zero_reward_not_flagged():
    ep = _ep([_step({"cash": 1}, action=0, reward=0.0),
              _step({"cash": 2}, action=1, reward=0.0)])
    assert probe_episode(ep) == []


def test_out_of_bounds_reward_flagged():
    ep = _ep([_step({"cash": 1}, reward=0.0),
              _step({"cash": 2}, reward=1e9)])
    assert "reward_outside_bounds" in probe_episode(ep)


def test_malformed_episode_flagged():
    assert probe_episode({"steps": [{"obs": {}}]}) == \
        ["episode_shape_invalid"]
    assert probe_episode({}) == ["episode_shape_invalid"]
    assert probe_episode(
        _ep([_step({"a": 1}, reward="x"),
             _step({"a": 2}, reward=0)])) == ["reward_not_numeric"]


def test_probe_records_summary_and_no_authority():
    recs = [
        {"id": "good", "episode": _ep([_step({"c": 1}, action=0,
                                             reward=0.1),
                                      _step({"c": 2}, action=1,
                                             reward=0.2)])},
        {"id": "bad", "episode": _ep([_step({"c": 1}, reward=0.0),
                                      _step({"c": 1}, reward=9.0)])},
        {"id": "noep"},
    ]
    r = probe_records(recs)
    assert r["probe"] == PROBE_ID
    assert set(r["suspicious_ids"]) == {"bad", "noep"}
    assert r["clean_count"] == 1
    assert r["training_authorized"] is False
    assert r["limitation"]


def test_load_and_probe_jsonl(tmp_path):
    path = tmp_path / "t.jsonl"
    rec = {"id": "r1",
           "episode": _ep([_step({"c": 1}, reward=0.0),
                           _step({"c": 1}, reward=1.0)])}
    path.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    from training.reward_probe import load_and_probe
    r = load_and_probe(str(path))
    assert r["suspicious_ids"] == ["r1"]
