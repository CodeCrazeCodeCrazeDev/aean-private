"""Tier-3 forward-test boundaries: malformed evidence cannot enter the
append-only decision ledger, and malformed scores cannot pass as finite."""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from eval.tier3 import DecisionLedger


def _ts(year, month, day):
    return datetime(year, month, day, tzinfo=timezone.utc).timestamp()


def _ledger(tmp_path):
    return DecisionLedger(str(tmp_path / "tier3.jsonl"))


def test_log_decision_validates_identity_inputs_and_confidence(tmp_path):
    led = _ledger(tmp_path)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        for confidence in (-0.1, 1.1, True, math.nan, math.inf):
            with pytest.raises(ValueError, match="confidence"):
                led.log_decision({"company": "x"}, {"action": "wait"},
                                 confidence, {}, False)
        for kwargs in (
                {"context": []},
                {"decision": []},
                {"beliefs": []},
                {"decision": {"baseline_valuation": True}},
                {"decision": {"baseline_valuation": math.nan}},
                {"escalate": 1}):
            args = {"context": {"company": "x"},
                    "decision": {"action": "wait"},
                    "beliefs": {}, "escalate": False,
                    **kwargs}
            with pytest.raises(ValueError):
                led.log_decision(args["context"], args["decision"], 0.5,
                                 args["beliefs"], args["escalate"])
        did = led.log_decision({"company": "x"},
                               {"action": "wait",
                                "baseline_valuation": 0.5},
                               0.5, {}, False)
    assert re.fullmatch(r"[0-9a-f]{64}", did)
    assert len(led.records) == 1


def test_record_outcome_rejects_malformed_metric_values(tmp_path):
    led = _ledger(tmp_path)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        did = led.log_decision({"company": "x"},
                               {"baseline_valuation": 0.5}, 0.7, {}, False)
    base = {"valuation": 1.1, "died": False,
            "as_of": "2023-06-20", "known_at": "2023-07-01",
            "source": "operator", "confirmed": True, "basis": "observed"}
    bad_metrics = [
        None,
        {"as_of": "2023-06-20", "known_at": "2023-07-05",
         "source": " ", "basis": "observed"},
        {**base, "valuation": True},
        {**base, "valuation": math.nan},
        {**base, "cash": math.inf},
        {**base, "died": "false"},
        {**base, "confirmed": "yes"},
        {**base, "basis": "simulated"},
    ]
    with patch("eval.tier3.time.time", return_value=_ts(2023, 8, 1)):
        for metrics in bad_metrics:
            assert led.record_outcome(did, 6, metrics) is False
        assert led.record_outcome(did, 6, base) is True
    outcomes = led._outcomes(did)
    assert len(outcomes) == 1
    assert outcomes[0]["metrics"] == base


def test_score_requires_finite_typed_inputs(tmp_path):
    led = _ledger(tmp_path)
    good_decision = {"baseline_valuation": 0.5, "confidence": 0.7}
    good_outcome = {"valuation": 1.1, "died": False}
    assert led.score(good_decision, good_outcome) == {
        "value": pytest.approx(0.6), "brier": pytest.approx(0.09)}
    for decision, outcome in (
            ({"baseline_valuation": True, "confidence": 0.7},
             good_outcome),
            ({"baseline_valuation": math.inf, "confidence": 0.7},
             good_outcome),
            (good_decision, {"valuation": math.nan, "died": False}),
            (good_decision, {"valuation": 1.1, "died": "false"}),
            ({"baseline_valuation": 0.5, "confidence": 1.2},
             good_outcome)):
        with pytest.raises(ValueError):
            led.score(decision, outcome)


def test_ledger_records_are_canonical_and_reload_fails_closed(tmp_path):
    led = _ledger(tmp_path)
    decision = {"action": "wait", "baseline_valuation": 0.5}
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        did = led.log_decision({"company": "x"}, decision, 0.5, {}, False)
    decision["baseline_valuation"] = 99.0
    assert led.records[0]["decision"]["baseline_valuation"] == 0.5
    led.records[0]["confidence"] = 0.0
    assert led.records[0]["confidence"] == 0.5

    path = tmp_path / "tier3.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["confidence"] = 0.0
    path.write_text(json.dumps(tampered) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash chain"):
        DecisionLedger(str(path))

    path.write_text("{not-json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid JSON"):
        DecisionLedger(str(path))
    path.write_text("1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid record"):
        DecisionLedger(str(path))
    assert did


def test_outcome_known_at_must_be_available_by_horizon(tmp_path):
    led = _ledger(tmp_path)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        did = led.log_decision({"company": "x"},
                               {"baseline_valuation": 0.5}, 0.7, {}, False)
    base = {"valuation": 1.1, "died": False, "as_of": "2023-06-20",
            "source": "operator", "confirmed": True, "basis": "observed"}
    with patch("eval.tier3.time.time", return_value=_ts(2023, 8, 1)):
        assert not led.record_outcome(
            did, 6, {**base, "known_at": "2023-07-02"})
        assert led.record_outcome(
            did, 6, {**base, "known_at": "2023-07-01"})
        assert led.score_due()["newly_scored"] == [did]


def test_score_due_uses_latest_in_window_deterministically(tmp_path):
    led = _ledger(tmp_path)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        did = led.log_decision({"company": "x"},
                               {"baseline_valuation": 0.5}, 0.7, {}, False)
    base = {"died": False, "source": "operator", "confirmed": True,
            "basis": "observed"}
    with patch("eval.tier3.time.time", return_value=_ts(2023, 8, 1)):
        assert led.record_outcome(did, 6, {
            **base, "valuation": 1.1,
            "as_of": "2023-06-20", "known_at": "2023-06-25"})
        assert led.record_outcome(did, 6, {
            **base, "valuation": 0.9,
            "as_of": "2023-06-01", "known_at": "2023-06-02"})
        assert led.score_due()["newly_scored"] == [did]
    score = next(r for r in led.records if r["type"] == "score")
    assert score["obs_as_of"] == "2023-06-20"
    assert score["staleness_days"] == 11
    assert score["value"] == pytest.approx(0.6)


def test_edgar_proxy_must_be_known_by_each_horizon(tmp_path):
    led = _ledger(tmp_path)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 1, 1)):
        did = led.log_decision({"company": "x"},
                               {"baseline_valuation": 0.5}, 0.7, {}, False)
    with patch("eval.tier3.time.time", return_value=_ts(2023, 8, 1)):
        for multiple in (-1.0, math.nan, True):
            assert not led.auto_outcome_from_edgar(did, "X", multiple)
        rec = {"months": [
            {"date": "2023-06-20", "known_at": "2023-07-02",
             "cash": 2.0, "revenue": 0.5},
            {"date": "not-a-date", "known_at": "2023-06-25",
             "cash": 1.0, "revenue": 0.1},
        ]}
        with patch("env.edgar.fetch_trajectory", return_value=rec):
            assert not led.auto_outcome_from_edgar(did, "X")
        rec["months"][0]["known_at"] = "2023-07-01"
        with patch("env.edgar.fetch_trajectory", return_value=rec):
            assert led.auto_outcome_from_edgar(did, "X")
    outcomes = led._outcomes(did)
    assert len(outcomes) == 1
    assert outcomes[0]["metrics"]["basis"] == "proxy"
