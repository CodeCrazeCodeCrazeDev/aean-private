import pytest
import torch

from aean.ranker import VOCAB, make_ranker
from env.economy import with_action
from scripts.ranker_carve_ordering import (
    ARMS, BASE_ARM, CARVE_ARM, CONTROL_ARM, mechanism_summary)


def test_looptf_ranker_arms_share_contract_and_capacity():
    obs = torch.zeros(1, 19, dtype=torch.long)
    inp = with_action(obs, 0, [0.1, 0.2, 0.3, 0.4])
    params = {}
    for arm in (CONTROL_ARM, CARVE_ARM):
        model = make_ranker(ARMS[arm]["kind"], hidden=ARMS[arm]["hidden"])
        out = model(inp)
        assert out["action_logits"].shape == (1, 11)
        assert out["value"].shape == (1,)
        assert out["reward_pred"].shape == (1,)
        assert out["belief_mean"].shape == (1, 16)
        params[arm] = sum(p.numel() for p in model.parameters())
    assert params[CONTROL_ARM] == params[CARVE_ARM]
    assert 100_000 <= params[CARVE_ARM] <= 110_000


def test_looptf_encode_matches_final_norm_before_lm_head():
    torch.manual_seed(0)
    model = make_ranker("looptf", hidden=64).substrate.eval()
    ids = torch.randint(0, VOCAB, (2, 24))
    with torch.no_grad():
        hidden = model.encode(ids)
        logits = model(ids)
    assert hidden.shape == (2, 24, 64)
    assert torch.allclose(
        logits, hidden @ model.embed.weight.transpose(-1, -2))


def test_carve_mechanism_decision_rule():
    records = []
    for seed, control in zip([1, 2, 3], [0.60, 0.62, 0.64]):
        records.append({"seed": seed, "arm": BASE_ARM,
                        "heldout_sign_acc": control,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
        records.append({"seed": seed, "arm": CONTROL_ARM,
                        "heldout_sign_acc": control,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
        records.append({"seed": seed, "arm": CARVE_ARM,
                        "heldout_sign_acc": control + 0.03,
                        "heldout_reward_mse": 1.1,
                        "train_seconds": 10.0})
    out = mechanism_summary(records, [1, 2, 3])
    assert out["mechanism_supported"]
    assert out["mean_sign_acc_gain"] == pytest.approx(0.03)
