"""econ-wm-baseline-v1: the coverage binding is honest.

The contract says which forecast targets existing machinery covers
with what status; the verifier enforces that covered targets carry a
basis, the required baselines are implemented, no metric is claimed
both measured and not-measured, and nothing is promoted."""
import json
from pathlib import Path

import pytest

from scripts.econ_wm_baseline import validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit" / "econ_wm_baseline_v1.json"


def _data(**over):
    d = json.loads(CONTRACT.read_text(encoding="utf-8"))
    d.update(over)
    return d


def test_contract_valid():
    res = validate_contract(_data())
    assert res["valid"], res["errors"]
    assert res["target_count"] == 8


def test_missing_target_fails():
    data = _data()
    data["forecast_targets"] = data["forecast_targets"][1:]
    res = validate_contract(data)
    assert not res["valid"]
    assert any("missing_targets" in e for e in res["errors"])


def test_covered_target_needs_basis():
    data = _data()
    data["forecast_targets"][0]["measured"] = ""
    res = validate_contract(data)
    assert not res["valid"]
    assert any("covered_without_basis" in e for e in res["errors"])


def test_metric_cannot_be_both():
    data = _data()
    data["evaluation_metrics"]["not_measured"].append(
        "forecast_error")
    res = validate_contract(data)
    assert not res["valid"]
    assert any("metric_in_both" in e for e in res["errors"])


def test_neural_wm_cannot_be_justified():
    data = _data()
    data["verdict"]["neural_wm_justified"] = True
    res = validate_contract(data)
    assert not res["valid"]


def test_authority_flags_false():
    data = _data()
    data["authority"]["simulation_counts_as_real_outcome"] = True
    res = validate_contract(data)
    assert not res["valid"]
