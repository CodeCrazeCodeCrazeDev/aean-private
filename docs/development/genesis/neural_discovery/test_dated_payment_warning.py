import numpy as np
import torch

from probe_dated_payment_warning import create, fit_components, fit_tracker, prepare


def test_future_outcomes_are_excluded_from_both_feature_tables():
    train, warning = create(94, 64, "correlated")
    tracker = fit_tracker(train)
    components, mixture = fit_components(train, warning)
    test, signal = create(95, 16, "partial")
    alternate = dict(test, pay=test["pay"] + 120, targets=~test["targets"])
    for a, b in zip(prepare(test, signal, tracker, components, mixture, 71),
                    prepare(alternate, signal, tracker, components, mixture, 71), strict=True):
        torch.testing.assert_close(a, b, atol=0, rtol=0)


def test_warning_is_an_invoice_fraction():
    _, signal = create(96, 64, "ordinary")
    assert np.all((signal >= 0) & (signal <= 1))
    np.testing.assert_allclose(signal * 12, np.round(signal * 12))
