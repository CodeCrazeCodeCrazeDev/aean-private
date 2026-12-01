"""Tests for VentureWorkspace.confirm_result — the operator attestation
path that admits an attributed lifecycle outcome into the validated
outcome stream (basis operator_input) without mutating or re-basing the
original result record."""
import json

import pytest

from aean.memory import VentureWorkspace
from belief.summary import metric_stream


def _ws_with_result(tmp_path):
    from datetime import date
    today = date.today().isoformat()
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), "v1",
                          business_type="synthetic")
    ev = ws.add_evidence("premise", "src-1", today, today,
                         "reported_by_source")
    prop = ws.draft_experiment(
        "follow-up helps", "demo", 0.5, 0.2, "stop after one obs",
        ["noise"], [ev["id"]], what_would_change="metric declines",
        failure_modes=["fixture"], permissions_needed=[])
    ws.review_experiment(prop["id"], "operator-test", True, 0.2)
    res = ws.record_result(prop["id"], 0.42, "meas-1", today, today,
                           basis="simulated")
    return ws, prop, res


def test_confirm_appends_operator_input_outcome(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    conf = ws.confirm_result(res["id"], "operator-test")
    assert conf["kind"] == "outcomes"
    assert conf["basis"] == "operator_input"
    assert conf["confirms_result"] == res["id"]
    assert conf["metrics"] == {"demo": 0.42}
    assert conf["proposal_id"] == prop["id"]
    # the original result record is untouched: basis still simulated
    result = next(e for e in ws.events if e["id"] == res["id"])
    assert result["basis"] == "simulated"


def test_confirmed_outcome_enters_validated_stream(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    ws.confirm_result(res["id"], "operator-test")
    obs = metric_stream(ws.events, {"demo"})
    bases = {o.basis for o in obs}
    assert "operator_input" in bases
    confirmed = [o for o in obs if o.basis == "operator_input"]
    assert len(confirmed) == 1 and confirmed[0].value == 0.42
    # the simulated result is in the stream but carries its own basis —
    # the decision channel excludes it; only the confirmation counts
    simulated = [o for o in obs if o.basis == "simulated"]
    assert len(simulated) == 1


def test_confirm_rejects_unknown_result(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    with pytest.raises(ValueError, match="unknown result"):
        ws.confirm_result("deadbeefdeadbeef", "operator-test")


def test_confirm_rejects_duplicate(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    ws.confirm_result(res["id"], "operator-test")
    with pytest.raises(ValueError, match="already confirmed"):
        ws.confirm_result(res["id"], "operator-test")


def test_confirm_requires_operator_identity(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    with pytest.raises(ValueError, match="operator identity"):
        ws.confirm_result(res["id"], "")


def test_confirm_dates_validation(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    with pytest.raises(ValueError):
        ws.confirm_result(res["id"], "operator-test",
                          observed_at="2026-12-05", known_at="2026-12-01")


def _resign(path):
    events = [json.loads(line) for line in open(path, encoding="utf-8")
              if line.strip()]
    previous = None
    for event in events:
        event["previous_hash"] = previous
        payload = {k: v for k, v in event.items()
                   if k not in ("hash", "id")}
        event["id"] = VentureWorkspace._hash(payload)[:16]
        event["hash"] = VentureWorkspace._hash(
            {k: v for k, v in event.items() if k != "hash"})
        previous = event["hash"]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True,
                                    allow_nan=False) + "\n")
    return events


def _mutate_confirmation(ws, res, mutate):
    events = [json.loads(line) for line in open(ws.path, encoding="utf-8")]
    conf = next(e for e in events if e.get("confirms_result") == res["id"])
    mutate(conf)
    with open(ws.path, "w", encoding="utf-8", newline="") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True,
                                    allow_nan=False) + "\n")
    _resign(ws.path)


def test_confirmation_requires_result_link_on_reload(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    ws.confirm_result(res["id"], "operator-test")
    _mutate_confirmation(ws, res, lambda event: event.pop("confirms_result"))
    with pytest.raises(ValueError, match="lacks a confirmed result"):
        VentureWorkspace(ws.path, "v1", business_type="synthetic")


def test_confirmation_must_match_result_metric_value(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    ws.confirm_result(res["id"], "operator-test")
    _mutate_confirmation(ws, res, lambda event: event.update(
        metrics={"demo": 0.99}))
    with pytest.raises(ValueError, match="does not match its result"):
        VentureWorkspace(ws.path, "v1", business_type="synthetic")


def test_reported_outcome_cannot_masquerade_as_confirmation(tmp_path):
    ws, prop, res = _ws_with_result(tmp_path)
    ws.confirm_result(res["id"], "operator-test")
    _mutate_confirmation(ws, res, lambda event: event.update(
        basis="reported_by_source"))
    with pytest.raises(ValueError, match="invalid confirmation basis"):
        VentureWorkspace(ws.path, "v1", business_type="synthetic")
