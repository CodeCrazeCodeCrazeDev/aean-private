import pytest
import torch

from aean.ranker import make_ranker
from env.economy import with_action
from scripts.ranker_carve_isolation import (
    ARMS, BASE_ARM, CONTROL_ARM, mechanism_rows)


def test_isolation_arms_share_contract_and_flags():
    obs = torch.zeros(1, 19, dtype=torch.long)
    inp = with_action(obs, 0, [0.1, 0.2, 0.3, 0.4])
    expected = {
        "looptf64_control": (False, False, False),
        "looptf64_gates": (False, True, False),
        "looptf64_connections": (False, False, True),
        "looptf64_both": (True, False, False),
    }
    for arm, flags in expected.items():
        model = make_ranker(ARMS[arm]["kind"], hidden=ARMS[arm]["hidden"])
        cfg = model.substrate.cfg
        assert (cfg.carve, cfg.carve_gates,
                cfg.carve_connections) == flags
        out = model(inp)
        assert out["action_logits"].shape == (1, 11)
        assert torch.isfinite(out["reward_pred"]).all()


def test_component_decision_rule():
    records = []
    for seed in [1, 2, 3]:
        records.append({"seed": seed, "arm": CONTROL_ARM,
                        "heldout_sign_acc": 0.50,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
        records.append({"seed": seed, "arm": "looptf64_gates",
                        "heldout_sign_acc": 0.53,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
        records.append({"seed": seed, "arm": "looptf64_connections",
                        "heldout_sign_acc": 0.51,
                        "heldout_reward_mse": 1.0,
                        "train_seconds": 10.0})
    out = mechanism_rows(records, [1, 2, 3], "looptf64_gates")
    assert out["mechanism_supported"]
    assert out["mean_sign_acc_gain"] == pytest.approx(0.03)
    out = mechanism_rows(records, [1, 2, 3], "looptf64_connections")
    assert not out["mechanism_supported"]
