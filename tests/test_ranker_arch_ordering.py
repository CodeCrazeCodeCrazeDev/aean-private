import torch

from env.economy import EconomyConfig, with_action
from scripts.ranker_arch_ordering import (
    ARMS, BASE_ARM, collect_cf_pairs_dual, make_ranker, reward_mse,
    summarize)


def test_dual_counterfactual_collection_preserves_labels():
    (pairs_tok, cf_tok), (pairs_cont, cf_cont) = collect_cf_pairs_dual(
        n_episodes=1, seed=1234, horizon=3, explore_frac=0.5,
        cfg=EconomyConfig(horizon_months=3), n_alt=1, cf_depth=1)
    assert pairs_tok and len(pairs_tok) == len(pairs_cont)
    assert cf_tok and len(cf_tok) == len(cf_cont)
    for pt, pc in zip(pairs_tok, pairs_cont):
        assert pt[1:5] == pc[1:5]
        assert pt[0].dtype == torch.long
        assert pc[0].dtype == torch.float32
    for ct, cc in zip(cf_tok, cf_cont):
        assert ct[1:] == cc[1:]
        assert ct[0].dtype == torch.long
        assert cc[0].dtype == torch.float32


def test_all_architecture_arms_accept_their_input_contract():
    for name, spec in ARMS.items():
        model = make_ranker(spec["kind"], emb=64, hidden=spec["hidden"])
        if spec["input"] == "token":
            obs = torch.zeros(1, 19, dtype=torch.long)
        else:
            obs = torch.zeros(1, 19, dtype=torch.float32)
        out = model(with_action(obs, 0, [0.1, 0.2, 0.3, 0.4]))
        assert torch.isfinite(out["reward_pred"]).all()
        assert torch.isfinite(out["value"]).all()
        assert out["action_logits"].shape[-1] == 11


def test_architecture_screen_decision_rule():
    protocol = {"id": "unit", "train_seeds": [1, 2, 3]}
    seeds = [1, 2, 3]
    records = []
    for seed, base_acc in zip(seeds, [0.50, 0.52, 0.54]):
        records.append({
            "seed": seed, "arm": BASE_ARM,
            "heldout_sign_acc": base_acc,
            "heldout_reward_mse": 1.0,
            "train_seconds": 10.0,
        })
        records.append({
            "seed": seed, "arm": "mlp704_tokens",
            "heldout_sign_acc": base_acc + 0.06,
            "heldout_reward_mse": 1.1,
            "train_seconds": 8.0,
        })
        records.append({
            "seed": seed, "arm": "cont128_features",
            "heldout_sign_acc": base_acc + 0.01,
            "heldout_reward_mse": 1.0,
            "train_seconds": 11.0,
        })
    out = summarize(records, seeds,
                    [BASE_ARM, "mlp704_tokens", "cont128_features"],
                    protocol)
    assert out["comparisons"]["mlp704_tokens"]["head_level_promising"]
    assert not out["comparisons"]["cont128_features"]["head_level_promising"]
    assert "mlp704_tokens" in out["verdict"]


def test_reward_mse_runs_on_token_pairs():
    (pairs_tok, _), _ = collect_cf_pairs_dual(
        n_episodes=1, seed=4321, horizon=2,
        cfg=EconomyConfig(horizon_months=2), n_alt=1, cf_depth=1)
    model = make_ranker("gru", emb=64, hidden=128)
    value = reward_mse(model, pairs_tok, batch=2)
    assert value >= 0
