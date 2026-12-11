"""Historical-corpus boundaries: malformed external records cannot enter
trajectories, and malformed provenance cannot masquerade as observed action
or as-of evidence."""
from __future__ import annotations

import copy
import json
import math

import pytest

from env.history import (hide_future, record_to_episode, validate_corpus,
                         validate_episode)
from env.trajectories import load_trajectories


def _record():
    return {
        "company": "ExampleCo",
        "sector": "software",
        "provenance": "operator_seed",
        "outcome": "operating",
        "months": [
            {"month": 0, "cash": 100.0, "revenue": 1.0, "burn": 10.0,
             "customers": [10.0], "share": 0.01,
             "known_at": "2020-01-31"},
            {"month": 1, "cash": 110.0, "revenue": 2.0, "burn": 10.0,
             "customers": [12.0], "share": 0.01,
             "event": "marketing_push", "event_inferred": False,
             "amount": 0.4, "known_at": "2020-02-29"},
        ],
    }


def test_record_to_episode_rejects_malformed_external_values():
    mutations = [
        lambda r: r.update({"months": []}),
        lambda r: r["months"][0].update({"month": True}),
        lambda r: r["months"][0].update({"month": -1}),
        lambda r: r["months"][1].update({"month": 0}),
        lambda r: r["months"][0].update({"cash": math.nan}),
        lambda r: r["months"][0].update({"cash": True}),
        lambda r: r["months"][0].update({"revenue": None}),
        lambda r: r["months"][0].update({"customers": "many"}),
        lambda r: r["months"][0].update({"known_at": "not-a-date"}),
        lambda r: r["months"][0].update({"facts": []}),
        lambda r: r["months"][0].update({"facts": {"cash": {
            "value": math.nan, "filed_at": "2020-01-31"}}}),
        lambda r: r["months"][0].update({"facts": {"cash": {
            "value": 1.0, "filed_at": "bad-date"}}}),
        lambda r: r["months"][0].update({"missing": "cash"}),
        lambda r: r["months"][0].update({"event_inferred": "yes"}),
        lambda r: r["months"][0].update({"amount": math.nan}),
        lambda r: r["months"][1].update({"event": "unknown_event"}),
        lambda r: r["months"][1].update({"event_inferred": "yes"}),
        lambda r: r["months"][1].update({"amount": -0.1}),
        lambda r: r.update({"provenance": 7}),
        lambda r: r.update({"outcome": "bankrupt"}),
        lambda r: r.update({"exit_valuation": math.inf}),
        lambda r: r.update({"approx": "yes"}),
        lambda r: r.update({"axes": {"x": math.nan}}),
        lambda r: r.update({"hidden": []}),
    ]
    for mutate in mutations:
        rec = _record()
        mutate(rec)
        with pytest.raises(ValueError):
            record_to_episode(rec)


def test_record_to_episode_preserves_reported_and_inferred_labels():
    rec = _record()
    ep = record_to_episode(rec)
    assert not validate_episode(ep)
    assert ep["steps"][0]["action_basis"] == "inferred"
    assert ep["steps"][0]["params"][3] == 1.0
    assert ep["steps"][1]["action_basis"] == "reported_by_source"
    assert ep["steps"][1]["params"][3] == 0.0

    rec["months"][1]["event_inferred"] = True
    ep = record_to_episode(rec)
    assert ep["steps"][1]["action_basis"] == "inferred"
    assert ep["steps"][1]["params"][3] == 1.0


def test_validate_episode_rejects_nonfinite_and_identity_fields():
    ep = record_to_episode(_record())
    mutations = [
        lambda e: e.update({"steps": {}}),
        lambda e: e["steps"].__setitem__(0, []),
        lambda e: e["steps"][0].update({"action": True}),
        lambda e: e["steps"][0].update({"action": 1.5}),
        lambda e: e["steps"][0].update({"action": 11}),
        lambda e: e["steps"][0].update({"params": [0.1, 0, 0]}),
        lambda e: e["steps"][0]["params"].__setitem__(0, math.nan),
        lambda e: e["steps"][0].update({"reward": math.inf}),
        lambda e: e["steps"][0]["obs"].update({"cash": math.nan}),
        lambda e: e["steps"][0]["obs"].update({"customers": "many"}),
        lambda e: e["steps"][0].update({"known_at": "tomorrow"}),
        lambda e: e["steps"][0].update({"facts": {"cash": {
            "value": math.nan}}}),
        lambda e: e["steps"][1].update({"action_basis": "inferred"}),
        lambda e: e["steps"][0].update({"params": [0.1, 0, 0, 0.0]}),
        lambda e: e["outcome"].update({"months": True}),
        lambda e: e["outcome"].update({"valuation": math.nan}),
        lambda e: e["outcome"].update({"died": "false"}),
    ]
    for mutate in mutations:
        bad = copy.deepcopy(ep)
        mutate(bad)
        assert validate_episode(bad)
    assert validate_episode([]) == ["episode must be a dict"]


def test_hide_future_validates_inputs_and_counts_malformed_provenance():
    ep = record_to_episode(_record())
    ep["steps"][1]["known_at"] = "not-a-date"
    hidden = hide_future(ep, 1, as_of="2020-12-31")
    assert len(hidden["steps"]) == 1
    assert hidden["outcome"]["dropped_no_provenance"] == 1
    assert hidden["outcome"]["malformed_known_at"] == 1

    with pytest.raises(ValueError, match="t"):
        hide_future(ep, -1)
    with pytest.raises(ValueError, match="as_of"):
        hide_future(ep, 0, as_of="later")
    with pytest.raises(ValueError, match="steps"):
        hide_future({}, 0)


def test_validate_corpus_reports_corrupt_json_and_schema_lines(tmp_path):
    ep = record_to_episode(_record())
    path = tmp_path / "corpus.jsonl"
    path.write_text("\n".join([
        json.dumps(ep),
        "{not-json",
        "1",
    ]), encoding="utf-8")
    report = validate_corpus(str(path))
    assert report["episodes"] == 3
    assert report["invalid"] == 2
    assert report["errors"][0]["errors"] == ["invalid JSON"]
    assert report["errors"][1]["errors"] == ["episode must be a dict"]


def test_load_trajectories_applies_schema_to_all_sources(tmp_path):
    ep = record_to_episode(_record())
    path = tmp_path / "trajectories.jsonl"
    path.write_text(json.dumps(ep) + "\n", encoding="utf-8")
    assert load_trajectories(str(path)) == [ep]

    bad = copy.deepcopy(ep)
    bad["steps"][0]["obs"]["cash"] = math.inf
    path.write_text(json.dumps(bad) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 0: invalid episode"):
        load_trajectories(str(path))

    path.write_text("{not-json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 0: invalid JSON"):
        load_trajectories(str(path))
