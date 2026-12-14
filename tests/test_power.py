"""power-v1 primitives are explicit planning approximations with strict
input validation and no authority to certify adequacy."""
import math

import pytest

from ops.power import design_effect, effective_n, n_for_wilson_width, \
    required_n_one_proportion, required_n_two_proportions, \
    wilson_halfwidth_at_rate, wilson_width_at_rate


def test_wilson_planning_width_shrinks_with_n():
    w10 = wilson_width_at_rate(0.4, 10)
    w40 = wilson_width_at_rate(0.4, 40)
    assert 0 < w40 < w10 < 1
    assert wilson_halfwidth_at_rate(0.4, 10) == pytest.approx(w10 / 2)


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan"), True])
def test_wilson_rejects_invalid_rates(bad):
    with pytest.raises(ValueError):
        wilson_width_at_rate(bad, 10)


@pytest.mark.parametrize("bad", [0, -1, 2.5, True])
def test_wilson_rejects_invalid_n(bad):
    with pytest.raises(ValueError):
        wilson_width_at_rate(0.4, bad)


def test_n_for_wilson_width_is_minimal_and_monotonic():
    n = n_for_wilson_width(0.4, 0.35)
    assert n > 1
    assert wilson_width_at_rate(0.4, n) <= 0.35
    assert wilson_width_at_rate(0.4, n - 1) > 0.35
    assert n_for_wilson_width(0.4, 0.20) > n


def test_n_for_wilson_width_rejects_impossible_or_invalid_target():
    with pytest.raises(ValueError):
        n_for_wilson_width(0.4, 0.0)
    with pytest.raises(ValueError):
        n_for_wilson_width(0.4, 1e-9, max_n=10)


def test_one_proportion_required_n_validation_and_direction():
    greater = required_n_one_proportion(0.20, 0.05, "greater")
    less = required_n_one_proportion(0.05, 0.20, "less")
    assert type(greater) is int and greater > 0
    assert type(less) is int and less > 0
    with pytest.raises(ValueError, match="exceed"):
        required_n_one_proportion(0.04, 0.05, "greater")
    with pytest.raises(ValueError, match="below"):
        required_n_one_proportion(0.25, 0.20, "less")
    with pytest.raises(ValueError):
        required_n_one_proportion(0.20, 0.05, "two-sided")


def test_one_proportion_required_n_increases_for_stricter_power():
    base = required_n_one_proportion(0.20, 0.05, "greater")
    assert required_n_one_proportion(0.20, 0.05, "greater",
                                     power=0.95) > base
    assert required_n_one_proportion(0.20, 0.05, "greater",
                                     alpha=0.01) > base


def test_two_proportion_fixed_reference_values_and_sidedness():
    # Fixed normal-approximation reference values prevent a tautological
    # implementation-to-itself regression test. Two-sided alpha is the
    # conservative default; one-sided alpha is only for a preregistered
    # directional analysis.
    for p0, effect, alpha, power, two_sided, one_sided in (
            (0.2, 0.1, 0.05, 0.8, 294, 231),
            (0.4, 0.15, 0.01, 0.9, 328, 287),
            (0.05, 0.05, 0.05, 0.95, 719, 598)):
        assert required_n_two_proportions(
            p0, effect, alpha=alpha, power=power) == two_sided
        assert required_n_two_proportions(
            p0, effect, alpha=alpha, power=power, sides=1) == one_sided
    with pytest.raises(ValueError, match="sides"):
        required_n_two_proportions(0.2, 0.1, sides=3)


def test_scientific_discovery_delegates_to_declared_one_sided_design():
    from ops.scientific_discovery import _required_n
    assert _required_n(0.2, 0.1, 0.05, 0.8) == \
        required_n_two_proportions(0.2, 0.1, alpha=0.05, power=0.8,
                                   sides=1) == 231


def test_two_proportion_rejects_impossible_effect_and_zero_effect():
    with pytest.raises(ValueError, match="positive"):
        required_n_two_proportions(0.2, 0.0)
    with pytest.raises(ValueError, match="below 1"):
        required_n_two_proportions(0.95, 0.1)
    with pytest.raises(ValueError, match="below 1"):
        required_n_two_proportions(0.9, 0.1)


def test_design_effect_balanced_matches_review_illustration():
    sizes = [25] * 20
    assert design_effect(sizes, 0.2) == pytest.approx(5.8)
    assert effective_n(sizes, 0.2) == pytest.approx(86.20689655)
    assert effective_n(sizes, 0.1) == pytest.approx(147.05882353)
    assert effective_n(sizes, 0.5) == pytest.approx(38.46153846)


def test_effective_n_boundaries_and_unequal_clusters():
    sizes = [1, 2, 7]
    assert effective_n(sizes, 0.0) == pytest.approx(10)
    # Perfectly correlated unequal clusters can be worth fewer than the
    # nominal cluster count for an individual-weighted mean because the
    # large cluster dominates the weights. Balanced singleton clusters do
    # reduce exactly to the cluster count.
    assert effective_n(sizes, 1.0) == pytest.approx(100 / 54)
    assert effective_n([1, 1, 1], 1.0) == pytest.approx(3)
    assert effective_n([1, 1, 1], 0.4) == pytest.approx(3)
    assert design_effect(sizes, 0.2) > 1


@pytest.mark.parametrize("sizes", [[], [0], [1, -2], [1, True], [1, 2.5]])
def test_cluster_size_validation(sizes):
    with pytest.raises(ValueError):
        effective_n(sizes, 0.2)


@pytest.mark.parametrize("rho", [-0.1, 1.1, float("nan"), True])
def test_rho_validation(rho):
    with pytest.raises(ValueError):
        effective_n([2, 2], rho)


def test_self_improve_required_n_honors_alpha_and_power():
    """Regression: the historical signature accepted alpha/power but ignored
    them through hardcoded z-values. It now delegates to power-v1."""
    from ops.self_improve import SelfImproveLoop
    base = SelfImproveLoop.required_n(0.2, 0.1)
    assert base == required_n_two_proportions(0.2, 0.1)
    assert SelfImproveLoop.required_n(0.2, 0.1, alpha=0.01) > base
    assert SelfImproveLoop.required_n(0.2, 0.1, power=0.95) > base
