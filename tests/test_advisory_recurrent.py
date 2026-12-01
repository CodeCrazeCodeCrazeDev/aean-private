import pytest, torch
from ops.advisory_interface import Advisory, from_ranker_scores
from aean.recurrent_backbone import SharedRecurrentCore, halting_check


def test_advisory_validation():
    with pytest.raises(ValueError):
        Advisory(provider="p", task_class="t",
                 scores={"authorize_x": 1.0}, uncertainty=0.5,
                 abstain=False, evidence_label="[MEASURED]").validate()
    with pytest.raises(ValueError):
        Advisory(provider="p", task_class="t", scores={"a": float("nan")},
                 uncertainty=0.5, abstain=False,
                 evidence_label="[MEASURED]").validate()


def test_advisory_abstain_path():
    a = from_ranker_scores("rk", "plan", ["x", "y"], [0.1, 0.9], 0.99,
                           "[MEASURED]")
    assert a.abstain and a.best() is None
    b = from_ranker_scores("rk", "plan", ["x", "y"], [0.1, 0.9], 0.2,
                           "[MEASURED]")
    assert b.best() == "y"


def test_recurrent_core_shapes_and_stability():
    torch.manual_seed(0)
    core = SharedRecurrentCore(d=32, max_passes=4)
    ctx = torch.randn(3, 32)
    out = core(ctx, passes=4)
    assert out["final"].shape == (3, 32)
    assert len(out["pass_states"]) == 5  # z0 + 4 passes
    assert all(torch.isfinite(s).all() for s in out["pass_states"])
    assert len(out["drifts"]) == 4
    h = halting_check(out["drifts"])
    assert "converged" in h


def test_passes_are_bounded():
    core = SharedRecurrentCore(d=16, max_passes=4)
    with pytest.raises(ValueError):
        core(torch.randn(1, 16), passes=9)
