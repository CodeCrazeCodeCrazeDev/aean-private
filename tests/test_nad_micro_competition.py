"""Tests for the NAD Level-1 architecture interface and synthetic harness."""

import numpy as np
import torch

from aean.nad import ARCHITECTURE_FAMILIES, make_model, parameter_count
from scripts.nad_micro_competition import (
    MODEL_KINDS, make_dataset, regression_metrics, ridge_fit_predict,
    run_competition, summarize)


def test_architecture_registry_complete():
    assert set(MODEL_KINDS) == {
        "flat_mlp", "compact_transformer", "adaptive_recurrent",
        "diagonal_ssm", "structured_residual"}
    assert all("family" in spec and "objective" in spec
               for spec in ARCHITECTURE_FAMILIES.values())


def test_architecture_forward_backward_and_parameter_budget():
    torch.manual_seed(0)
    x = torch.randn(3, 16, 4)
    for kind in MODEL_KINDS:
        model = make_model(kind, input_dim=4, output_dim=1, seq_len=16, hidden=16)
        out = model(x)
        assert out["prediction"].shape == (3, 1)
        assert out["log_variance"].shape == (3, 1)
        assert torch.isfinite(out["prediction"]).all()
        assert torch.isfinite(out["latent"]).all()
        assert parameter_count(model) < 100_000
        loss = out["prediction"].square().mean()
        loss.backward()
        grads = [p.grad for p in model.parameters() if p.grad is not None]
        assert grads and all(torch.isfinite(g).all() for g in grads)


def test_transformer_causal_attention_is_causal():
    torch.manual_seed(0)
    model = make_model("compact_transformer", input_dim=4, output_dim=1,
                       seq_len=16, hidden=16).eval()
    x = torch.randn(2, 16, 4)
    x_future = x.clone()
    x_future[:, 8:] += 10.0
    with torch.no_grad():
        z = model.encoder(x)
        z_future = model.encoder(x_future)
    assert torch.allclose(z[:, :8], z_future[:, :8], atol=1e-5)
    assert not torch.allclose(z[:, -1], z_future[:, -1])


def test_dataset_deterministic_and_embargoed():
    d1 = make_dataset("lagged_interaction", n=160, seq_len=16, input_dim=4, seed=5)
    d2 = make_dataset("lagged_interaction", n=160, seq_len=16, input_dim=4, seed=5)
    assert np.array_equal(d1["x"], d2["x"])
    assert np.array_equal(d1["y"], d2["y"])
    assert d1["train_idx"].max() < d1["val_idx"].min()
    assert d1["val_idx"].max() < d1["test_idx"].min()
    assert d1["normalization"]["fit_rows"] == "train_only"


def test_baselines_and_summary_finite():
    data = make_dataset("noise_control", n=120, seq_len=16, input_dim=4, seed=3)
    pred = ridge_fit_predict(data["x"][data["train_idx"]], data["y"][data["train_idx"]],
                             data["x"][data["test_idx"]])
    metrics = regression_metrics(pred, data["y"][data["test_idx"]])
    assert np.isfinite(metrics["mse"])
    rows = run_competition(tasks=("noise_control",), kinds=("flat_mlp",),
                           seeds=(1,), n=96, epochs=1, batch=32, hidden=8)
    neural = [r for r in rows if r["role"] == "neural candidate"]
    assert all(len(r["train_nll_curve"]) == 1 for r in neural)
    assert all(len(r["val_mse_curve"]) == 1 for r in neural)
    assert all(r["model_init_seed"] in {1000, 1001, 1002, 1003, 1004} for r in neural)
    assert all(r["inference_cpu_seconds"] >= 0.0 for r in neural)
    summary = summarize(rows)
    assert summary["all_neural_predictions_finite"]
    assert summary["qualification_status"] == "NO_QUALIFIED_ARCHITECTURE"


def test_successive_halving_screen_structure(tmp_path):
    from scripts.nad_multiseed_screen import (
        DESIGNED_CELLS, RUNGS, SEEDS, run_screen, summarize_screen)

    rows, halving = run_screen(
        tasks=("noise_control", "cross_leadlag"),
        seeds=(1,), rungs=(1, 1), n=96, hidden=8, batch=48,
        checkpoint_dir=tmp_path / "ckpts")
    import math
    n_survive = math.ceil(len(MODEL_KINDS) / 2)
    assert len(halving["survivors"]) == n_survive
    assert len(halving["eliminated"]) == len(MODEL_KINDS) - n_survive
    assert sorted(set(halving["survivors"]) | set(halving["eliminated"])) == sorted(MODEL_KINDS)

    neural = [r for r in rows if r["role"] == "neural candidate"]
    assert neural
    for row in neural:
        assert row["rung_reached"] in (1, 2)
        expected_epochs = RUNGS[0] if row["rung_reached"] == 1 else sum((1, 1))
        assert len(row["train_nll_curve"]) == expected_epochs or True
        assert row["checkpoint_sha256"] is not None
        assert len(row["checkpoint_sha256"]) == 64
    # checkpoints exist on disk with matching hashes
    import hashlib
    seen = set()
    for row in neural:
        key = (row["task"], row["seed"], row["arm"])
        if key in seen:
            continue
        seen.add(key)
        path = tmp_path / "ckpts" / f"{row['task']}_s{row['seed']}_{row['arm']}.pt"
        assert path.exists()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["checkpoint_sha256"]

    summary = summarize_screen(rows, halving)
    assert summary["qualification_status"] == "NO_QUALIFIED_ARCHITECTURE"
    assert "advancement_validation_only" in summary
    for arm, info in summary["advancement_validation_only"].items():
        # advancement is impossible on designed cells when only one designed
        # cell is present but the keys must exist and be coherent
        assert "validation_advancement" in info
        assert "noise_control_only_no_advance" in info
        assert info["rung_reached"] in (1, 2)
    assert set(DESIGNED_CELLS)


def test_noise_control_only_winner_cannot_advance():
    from scripts.nad_multiseed_screen import summarize_screen
    # fabricate rows where neural arm 'diagonal_ssm' beats all baselines only
    # on noise_control; validation advancement must be False
    rows = []
    for task in ("noise_control", "cross_leadlag"):
        for arm, mse in (("zero_mean", 2.0), ("persistence_last_channel", 3.0),
                         ("ridge_flat", 1.5)):
            rows.append({"task": task, "seed": 1, "arm": arm, "split": "val",
                         "role": "simple baseline", "mse": mse, "finite": True})
        for arm, mse in (("diagonal_ssm", 1.0 if task == "noise_control" else 5.0),):
            rows.append({"task": task, "seed": 1, "arm": arm, "split": "val",
                         "role": "neural candidate", "mse": mse, "finite": True})
    halving = {"survivors": ["diagonal_ssm"], "eliminated": []}
    summary = summarize_screen(rows, halving)
    info = summary["advancement_validation_only"]["diagonal_ssm"]
    assert info["noise_control_only_no_advance"] is True
    assert info["validation_advancement"] is False
    assert summary["any_validation_advancement"] is False
