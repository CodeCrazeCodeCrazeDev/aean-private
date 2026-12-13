"""Frozen selection/classification checks for awi-dec-v19."""

from scripts.awi_dec_v19_reserve_transform_sweep import (
    CLIP_MODES, CONTROL_KEYS, FRACTIONS, NONCONTROL_KEYS, arm_id,
    classify, select_arm)


def _cells(value=0.0, exact=1.0):
    out = {}
    for key in NONCONTROL_KEYS + CONTROL_KEYS:
        cell_value = value if key in NONCONTROL_KEYS else 0.0
        out[key] = {"delta_per_ep": {"mean": cell_value},
                    "exact_d_hat_rate": exact}
    return out


def _phase(values=None):
    values = values or {}
    arms = {}
    for fraction in FRACTIONS:
        for clip in CLIP_MODES:
            aid = arm_id(fraction, clip)
            val = values.get(aid, 0.0)
            arms[aid] = {"fraction": fraction, "clip_mode": clip,
                         "cells": _cells(val)}
    return {"arms": arms}


def test_reserve_sweep_selection_uses_maximin_and_no_holdout():
    dev = _phase({
        "f0.5_horizon": 0.2,
        "f0.75_none": -0.1,
    })
    # Give f0.75_none one strong cell but keep its bad minimum; maximin must
    # still prefer the uniformly positive horizon arm.
    dev["arms"]["f0.75_none"]["cells"]["d4/warm3"]["delta_per_ep"]["mean"] = 2.0
    selected, stats, _ = select_arm(dev)
    assert selected == "f0.5_horizon"
    assert stats[selected]["min_noncontrol"] == 0.2


def test_reserve_sweep_classification_closed_when_selected_confirms():
    selected = "f0.5_horizon"
    dev = _phase({selected: 0.2})
    holdout = _phase({selected: 0.2})
    verdict, details = classify(dev, holdout, selected)
    assert verdict == "RESERVE_TRANSFORM_CLOSED_HELDOUT"
    assert details["selected_pass_gates"]["noncontrol_ok"] is True


def test_reserve_sweep_classification_detects_development_overfit():
    selected = "f0.5_horizon"
    other = "f0.75_horizon"
    dev = _phase({selected: 0.2, other: 0.1})
    holdout = _phase({selected: -0.1, other: 0.1})
    verdict, details = classify(dev, holdout, selected)
    assert verdict == "DEV_SELECTION_OVERFIT"
    assert other in details["heldout_passing_arms_diagnostic_only"]


def test_reserve_sweep_classification_tradeoff_when_no_arm_confirms():
    selected = "f0.5_horizon"
    dev = _phase({selected: 0.2})
    holdout = _phase({selected: -0.1})
    verdict, _ = classify(dev, holdout, selected)
    assert verdict == "TRADE_OFF_REAL_HELDOUT"


def test_awi_dec_v19_measured_artifact():
    import json
    with open("data/awi_dec_v19_reserve_transform_sweep.json") as fh:
        x = json.load(fh)
    assert x["protocol"]["id"] == "awi-dec-v19-reserve-transform-sweep"
    assert x["verdict"] == "TRADE_OFF_REAL_HELDOUT"
    assert x["development_selection"]["selected_arm"] == "f1_none"
    details = x["classification_details"]
    assert details["detector_invalid"] is False
    assert details["systemic_control_invalid"] is False
    assert details["heldout_passing_arms_diagnostic_only"] == []
    assert all(v == 1 for v in details["detector_exact_rates_reference"].values())
    assert x["holdout_arm_stats"]["f1_none"]["min_noncontrol"] < -1.0
