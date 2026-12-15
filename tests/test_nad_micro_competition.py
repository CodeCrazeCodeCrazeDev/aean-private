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
