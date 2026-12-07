import pytest
import torch

from aean.ranker import VOCAB, make_ranker
from env.economy import with_action
from scripts.ranker_inkling_ordering import (
    ARMS, BASE_ARM, CONTROL_ARM, EVAL_SEED, PROTOCOL_ID, TRAIN_SEEDS,
    mechanism_rows)


def test_protocol_contract_and_fresh_seed_block():
    assert PROTOCOL_ID == "ranker-inkling-ordering-v1"
    assert TRAIN_SEEDS == [17107, 17208, 17309]
    assert EVAL_SEED == 171001
    assert set(ARMS) == {
        BASE_ARM, CONTROL_ARM,
        "looptf64_embnorm", "looptf64_convs", "looptf64_inkling"}
    assert ARMS[BASE_ARM]["kind"] == "gru"


def test_inkling_ranker_arms_share_contract_and_capacity():
    obs = torch.zeros(1, 19, dtype=torch.long)
    inp = with_action(obs, 0, [0.1, 0.2, 0.3, 0.4])
    params = {}
    flags = {}
    for arm, spec in ARMS.items():
        if spec["kind"] == "gru":
            continue
        model = make_ranker(spec["kind"], hidden=spec["hidden"])
        out = model(inp)
        assert out["action_logits"].shape == (1, 11)
        assert out["value"].shape == (1,)
        assert out["reward_pred"].shape == (1,)
        assert out["belief_mean"].shape == (1, 16)
        params[arm] = sum(p.numel() for p in model.parameters())
        flags[arm] = (model.substrate.cfg.embed_norm,
                      model.substrate.cfg.short_convs)
    assert flags == {
        CONTROL_ARM: (False, False),
        "looptf64_embnorm": (True, False),
        "looptf64_convs": (False, True),
        "looptf64_inkling": (True, True)}
    assert len(set(params.values())) == 1
    assert 100_000 <= params[CONTROL_ARM] <= 110_000


def test_inkling_flags_are_behavioral_under_same_init():
    x = torch.randint(0, VOCAB, (1, 24))
    outputs = {}
    for arm in (CONTROL_ARM, "looptf64_embnorm", "looptf64_convs",
                "looptf64_inkling"):
        torch.manual_seed(11)
        model = make_ranker(ARMS[arm]["kind"], hidden=ARMS[arm]["hidden"]).eval()
        with torch.no_grad():
            outputs[arm] = model(x)["action_logits"]
    for arm in ("looptf64_embnorm", "looptf64_convs", "looptf64_inkling"):
        assert not torch.equal(outputs[CONTROL_ARM], outputs[arm])


def test_inkling_mechanism_decision_rule():
    records = []
    for seed, control in zip([1, 2, 3], [0.60, 0.62, 0.64]):
        records.append({"seed": seed, "arm": CONTROL_ARM,
                        "heldout_sign_acc": control,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
        records.append({"seed": seed, "arm": "looptf64_embnorm",
                        "heldout_sign_acc": control + 0.03,
                        "heldout_reward_mse": 1.1,
                        "train_seconds": 10.0})
    out = mechanism_rows(records, [1, 2, 3], "looptf64_embnorm")
    assert out["mechanism_supported"]
    assert out["mean_sign_acc_gain"] == pytest.approx(0.03)
