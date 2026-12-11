import torch

from aean.ranker import make_ranker
from eval.track import DeferGate
from scripts.ranker_gated_write_defer import (
    ARMS, CHECKPOINTS, EVAL_SEEDS, MIN_SURVIVAL_GAIN, PROTOCOL_ID,
    TRAIN_SEEDS, build_defer_policy, cell_summary, defer_healthy,
    delta_stats)


def test_defer_protocol_is_fresh_and_paired():
    assert PROTOCOL_ID == "ranker-gated-write-defer-v1"
    assert ARMS == {"gru128_tokens": "gru",
                    "gru128_gate01": "gru_gate01"}
    assert TRAIN_SEEDS == [10401, 10502, 10603]
    assert EVAL_SEEDS == [141001, 142001, 143001]
    assert not set(TRAIN_SEEDS) & set(EVAL_SEEDS)
    assert set(CHECKPOINTS) == set(TRAIN_SEEDS)
    for seed, pair in CHECKPOINTS.items():
        assert set(pair) == set(ARMS)
        assert f"s{seed}" in pair["gru128_tokens"]
        assert f"s{seed}" in pair["gru128_gate01"]
    assert MIN_SURVIVAL_GAIN == 0.05


def test_build_defer_policy_loads_checkpoint_kind(tmp_path):
    rk = make_ranker("gru_gate01")
    path = tmp_path / "gate.pt"
    torch.save({"kind": "gru_gate01", "ranker_state": rk.state_dict(),
                "train_seed": 10401,
                "protocol": "ranker-gated-write-decision-v1"}, path)
    policy, ck = build_defer_policy(str(path), sims=2, depth=1)
    assert isinstance(policy, DeferGate)
    assert policy.fallback.__name__ == "rules_policy"
    assert ck["kind"] == "gru_gate01"
    assert ck["train_seed"] == 10401


def test_defer_health_requires_armed_early_no_miss_no_false_fire():
    good = {
        "gate_armed": True,
        "defer_lag_median": 0,
        "defer_never_frac": 0,
        "false_fire_per_ep": 0,
        "early_enough": True,
    }
    assert defer_healthy({"a": good, "b": dict(good)})
    for key, value in [("gate_armed", False), ("early_enough", False),
                       ("defer_never_frac", 0.5),
                       ("false_fire_per_ep", 0.1)]:
        bad = dict(good, **{key: value})
        assert not defer_healthy({"a": bad})


def test_delta_stats_and_cell_summary_are_bounded():
    s = delta_stats([0.1, 0.2, 0.3])
    assert s["n"] == 3
    assert abs(s["delta_mean"] - 0.2) < 1e-12
    assert s["per_cell_deltas"] == [0.1, 0.2, 0.3]
    c = cell_summary({"survival": 0.5, "episodes": [{"steps": []}],
                      "defer_lag_median": 0})
    assert "episodes" not in c
    assert c["survival"] == 0.5
    assert c["defer_lag_median"] == 0
