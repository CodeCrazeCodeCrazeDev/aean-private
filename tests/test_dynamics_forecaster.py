"""Tests for small continuous sequence dynamics forecasters."""
import torch

from aean.dynamics import INPUT_DIM, make_dynamics_forecaster
from env.economy import BINS_PER_FIELD, N_STATE_FIELDS


def test_sequence_forecaster_shapes_and_finite_outputs():
    torch.manual_seed(0)
    for kind, hidden in [("mlp", 32), ("gru", 32), ("ssm", 48)]:
        model = make_dynamics_forecaster(kind, hidden)
        out = model(torch.randn(3, 8, INPUT_DIM))
        assert out.shape == (3, N_STATE_FIELDS, BINS_PER_FIELD)
        assert torch.isfinite(out).all()


def test_sequence_forecaster_backward_finite_gradients():
    torch.manual_seed(0)
    model = make_dynamics_forecaster("ssm", 48)
    x = torch.randn(2, 8, INPUT_DIM)
    loss = model(x).square().mean()
    loss.backward()
    grads = [p.grad for p in model.parameters() if p.grad is not None]
    assert grads
    assert all(torch.isfinite(g).all() for g in grads)


def test_ssm160_is_parameter_lighter_than_gru96():
    ssm = make_dynamics_forecaster("ssm", 160)
    gru = make_dynamics_forecaster("gru", 96)
    ssm_params = sum(p.numel() for p in ssm.parameters())
    gru_params = sum(p.numel() for p in gru.parameters())
    assert ssm_params / gru_params < 0.9
