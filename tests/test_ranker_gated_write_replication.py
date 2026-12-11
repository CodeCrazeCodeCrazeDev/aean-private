from scripts.ranker_gated_write_replication import (
    ARMS, BASE_ARM, CHALLENGER, EVAL_SEED, TRAIN_SEEDS)


def test_replication_protocol_is_fresh_and_paired():
    assert BASE_ARM == "gru128_tokens"
    assert CHALLENGER == "gru128_gate01"
    assert ARMS.keys() == {BASE_ARM, CHALLENGER}
    assert TRAIN_SEEDS == [9701, 9802, 9903]
    assert EVAL_SEED == 1130001
    assert len(set(TRAIN_SEEDS) | {EVAL_SEED}) == 4
