import numpy as np

from probe_arrears_persistence import simulate
from probe_cleared_overdue_value import cleared_value


def test_value_weighting_and_asof_cuts():
    due = np.array([[-10, -9, -8, -2], [-2, -1, -1, -1]])
    paid = np.array([[-3, 0, np.nan, -1], [0, 0, 0, 0]])
    amount = np.array([[100, 30, 70, 100], [1, 2, 3, 4]])
    share, empty = cleared_value(due, paid, amount)
    np.testing.assert_allclose(share, [0.3, 0])
    np.testing.assert_array_equal(empty, [False, True])


def test_monitoring_export_is_asof_and_preserves_simulator_outcomes():
    standard = simulate(71, 16, "recovering")
    extended, (_, paid_asof, _) = simulate(71, 16, "recovering", include_monitoring=True)
    assert np.all(paid_asof[np.isfinite(paid_asof)] <= 0)
    for key in standard[0]:
        np.testing.assert_array_equal(standard[0][key], extended[0][key])
    for old, new in zip(standard[1:], extended[1:], strict=True):
        np.testing.assert_array_equal(old, new)
