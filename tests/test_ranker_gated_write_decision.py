import torch

from aean.ranker import make_ranker
from scripts.ranker_gated_write_decision import (
    ARMS, EVAL_SEEDS, TRAIN_SEEDS, same_init_rankers)


def test_decision_protocol_is_fresh_and_paired():
    assert ARMS == {"gru128_tokens": "gru",
                    "gru128_gate01": "gru_gate01"}
    assert TRAIN_SEEDS == [10401, 10502, 10603]
    assert EVAL_SEEDS == [131001, 132001, 133001]
    assert not set(TRAIN_SEEDS) & set(EVAL_SEEDS)


def test_gated_ranker_starts_from_identical_shared_weights():
    models = same_init_rankers(123)
    base, gate = models["gru"], models["gru_gate01"]
    for name, p in base.named_parameters():
        assert torch.equal(p, dict(gate.named_parameters())[name])
    assert gate.write_gate.item() == torch.tensor(0.1).item()
