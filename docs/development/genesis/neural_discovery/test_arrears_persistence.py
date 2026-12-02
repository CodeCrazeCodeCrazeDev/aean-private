import numpy as np

from probe_arrears_persistence import cohort_bin, persistence_signal


def test_prior_arrears_cohort_respects_both_cuts():
    due = np.array([[-9, -10, -12, -5, -12], [-6, -5, -4, -3, -2]])
    paid = np.array([[-7, 0, 3, 9, -8], [3, 3, 3, 3, 3]])
    remain, empty = persistence_signal(due, paid)
    np.testing.assert_array_equal(remain, [0.5, 0.0])
    np.testing.assert_array_equal(empty, [False, True])
    np.testing.assert_array_equal(cohort_bin(remain, empty), [2, 4])


def test_future_payment_dates_are_indistinguishable_at_forecast_time():
    due = np.array([[-12, -12, -10]])
    paid = np.array([[-3, 4, 5]])
    delayed = np.array([[-3, 40, 50]])
    for original, changed in zip(persistence_signal(due, paid),
                                 persistence_signal(due, delayed), strict=True):
        np.testing.assert_array_equal(original, changed)
