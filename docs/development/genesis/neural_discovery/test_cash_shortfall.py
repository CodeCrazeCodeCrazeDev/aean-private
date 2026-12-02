import numpy as np
import torch

from probe_cash_shortfall import HORIZONS, features, fit_tracker, generate


def test_future_payments_and_outcomes_do_not_change_features():
    train = generate(91, 64, 0)
    tracker = fit_tracker(train)
    heldout = generate(93, 16, 2)
    asof = {key: value for key, value in heldout.items() if key not in ("pay", "targets")}
    actual = features(asof, tracker, seed=18)
    future_changed = dict(heldout, pay=heldout["pay"] + 100, targets=~heldout["targets"])
    changed_asof = {key: value for key, value in future_changed.items() if key not in ("pay", "targets")}
    replacement = features(changed_asof, tracker, seed=18)
    for before, after in zip(actual, replacement, strict=True):
        torch.testing.assert_close(before, after, rtol=0, atol=0)
    assert (asof["historic_pay_asof"][asof["observed"]] <= 0).all()


def test_target_checks_each_obligation_date():
    data = generate(95, 128, 3)
    receipts = (data["amount"][..., None] * (data["pay"][..., None] <= HORIZONS)).sum(1)
    manual = (data["cash"][:, None] + receipts < data["obligations"]).any(1)
    np.testing.assert_array_equal(manual, data["targets"])
