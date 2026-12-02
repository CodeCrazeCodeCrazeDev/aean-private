import torch

from probe_arrears_threshold import counts, threshold_for


def test_one_threshold_respects_both_protected_patterns():
    predictions = [torch.tensor([0.9, 0.3]), torch.tensor([0.6, 0.8]),
                   torch.tensor([0.55, 0.9])]
    labels = [torch.tensor([1, 1]), torch.tensor([0, 1]), torch.tensor([0, 1])]
    selected = threshold_for(predictions, labels, {"recovering": 0, "ordinary": 0})
    assert selected == 0.8
    assert counts(predictions[0], labels[0], selected)["caught"] == 1
    for i in (1, 2):
        assert counts(predictions[i], labels[i], selected)["false_alarms"] == 0


def test_alerts_can_be_disabled_when_no_finite_grid_value_is_feasible():
    predictions = [torch.tensor([1.0])] * 3
    labels = [torch.tensor([1]), torch.tensor([0]), torch.tensor([0])]
    assert threshold_for(predictions, labels, {"recovering": 0, "ordinary": 0}) == 1.001
