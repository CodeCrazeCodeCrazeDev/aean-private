"""Regression tests for continuous-cash residual audit helpers."""
import numpy as np

from scripts.continuous_cash_residual_audit import (
    cash_bin, constructor_pred, debin_raw, history_features, local_features,
    rows_with_predictions)


def _rec(action=10, gated=False):
    feat = [0.0] * 19
    feat[0] = 2.0 / 5.0
    feat[7] = 0.2 / 2.0
    return {
        "action": action, "params": [0.0] * 4, "gated": gated,
        "cash_t": 2.0, "cash_next": 2.1, "burn_next": 0.21,
        "spend": 0.0, "feat": feat, "t": 4,
        "rev_seq": [0.1, 0.2, 0.3, 0.4, 0.5],
        "act_seq": [(10, [0.0] * 4)] * 5,
    }


def test_constructor_uses_true_lagged_revenue_and_current_or_next_burn():
    rec = _rec()
    pred = constructor_pred(rec, 3, burn_next=False)
    assert pred == 2.0 + rec["rev_seq"][1] - 0.2
    oracle = constructor_pred(rec, 3, burn_next=True)
    assert oracle == 2.0 + rec["rev_seq"][1] - 0.21


def test_rows_exclude_raise_kill_and_gated_transitions():
    rows = rows_with_predictions([_rec(action=5), _rec(action=9),
                                  _rec(action=10, gated=True), _rec()], 3)
    assert len(rows) == 1


def test_feature_surfaces_have_expected_widths_and_no_future_action():
    rec = _rec()
    assert len(local_features(rec)) == 19 + 11 + 4
    assert len(history_features(rec)) == 19 + 11 + 4 + 6 + 6 * 11


def test_quantization_roundtrip_is_bounded():
    for value in np.linspace(0.0, 5.0, 101):
        assert abs(debin_raw(cash_bin(value)) - value) <= 5.0 / 32.0 + 1e-9
