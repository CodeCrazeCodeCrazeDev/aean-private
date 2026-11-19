"""Tests for the learn-readiness-v1 contract + live gate probes."""

import json
from pathlib import Path

import pytest

from scripts.learn_readiness import (PROTOCOL, REQUIRED_PREREQS,
                                     STATUS_VOCAB,
                                     VERDICT_FALSE_FLAGS,
                                     validate_contract)
from training.data_hygiene import preflight, training_manifest
from training.structured_gate import load_reviewed_records

from test_corpus_gate import fixture, write_review

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit" / "learn_readiness_v1.json"


def _contract():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_contract_validates():
    r = validate_contract(_contract())
    assert r["valid"], r["errors"]
    assert r["prerequisites_declared"] == len(REQUIRED_PREREQS)


def test_all_goal_prerequisites_present():
    names = {p["prerequisite"] for p in _contract()["prerequisites"]}
    assert REQUIRED_PREREQS <= names


def test_status_vocabulary_and_partial_gaps():
    for p in _contract()["prerequisites"]:
        assert p["status"] in STATUS_VOCAB
        if p["status"] == "partial":
            assert p["gap"], f"{p['prerequisite']} partial without gap"
    # reward hacking is covered by the probe — but only as a declared
    # heuristic; the limitation must stay on the record
    rh = next(p for p in _contract()["prerequisites"]
              if p["prerequisite"] == "reward_hacking_tests")
    assert rh["status"] == "covered"
    assert "training/reward_probe.py" in rh["machinery"]
    assert rh.get("limitation")


def test_verdict_grants_no_authority():
    v = _contract()["verdict"]
    for flag in VERDICT_FALSE_FLAGS:
        assert v[flag] is False, flag


def test_ladder_is_ordered_and_gated():
    ladder = _contract()["comparison_arms"]["ladder"]
    assert [r["rung"] for r in ladder] == list(range(len(ladder)))
    assert ladder[-1]["arm"] == "future_rl_candidate"
    assert all(r["gate"] for r in ladder)


# ---------------- live probes against the real gates --------------

def test_preflight_rejects_eval_overlap_and_missing_provenance():
    eval_texts = ["the quarterly revenue forecast shows steady growth"]
    records = [
        {"id": "leak", "text": "the quarterly revenue forecast shows "
                               "steady growth",
         "source": "x", "license": "y", "retrieved_at": "2026-01-01",
         "transformations": [], "venture_id": "v1",
         "training_use_allowed": True,
         "consent_status": "public_licensed", "status": "active"},
        {"id": "noprov", "text": "clean text with no provenance"},
    ]
    r = preflight(records, eval_texts, venture_id="v1")
    by_id = {row["id"]: row for row in r["records"]}
    assert "evaluation_overlap" in by_id["leak"]["reasons"]
    assert "missing_provenance" in by_id["noprov"]["reasons"]
    assert r["training_authorized"] is False and r["new_spending"] == 0


def test_manifest_is_proposal_not_run():
    m = training_manifest(seed=7, config={"k": 1},
                          dataset_report={"records": []})
    assert m["schema"] == "aean-training-proposal-v1"
    assert m["status"] == "not_run" and m["training_steps"] == 0
    assert m["new_spending"] == 0


def _traj_record(ident="t1"):
    return dict(id=ident, venture_id="fixture", status="active",
                training_use_allowed=True,
                consent_status="public_licensed",
                observed_at="2026-01-01T00:00:00+00:00",
                valid_until="2099-01-01T00:00:00+00:00",
                basis="simulated", source="SYNTHETIC TEST ONLY",
                episode={"meta": {"source": "synthetic"},
                         "steps": [
                             dict(obs={"cash": 100}, action=0,
                                  params=[.2] * 4, reward=0),
                             dict(obs={"cash": 90}, action=1,
                                  params=[.2] * 4, reward=.5)]})


def test_structured_gate_accepts_well_formed_trajectory(tmp_path):
    path, data = fixture(tmp_path)
    src = tmp_path / "train.txt"
    src.write_text(json.dumps(_traj_record()), encoding="utf-8")
    data["purposes"] = ["trajectory"]
    data["files"][0]["sha256"] = __import__("hashlib").sha256(
        src.read_bytes()).hexdigest()
    write_review(path, data)
    rows, receipt = load_reviewed_records(path, purpose="trajectory")
    assert len(rows) == 1


@pytest.mark.parametrize("badstep", [
    dict(obs={"cash": 100}, action=0, params=[.2] * 4),  # no reward
    dict(obs={"cash": 100}, action=99, params=[.2] * 4,
         reward=0),                                    # bad action
    dict(obs={"cash": float("nan")}, action=0,
         params=[.2] * 4, reward=0),                   # nonfinite obs
])
def test_gate_rejects_malformed_trajectory_steps(tmp_path, badstep):
    rec = _traj_record()
    rec["episode"]["steps"][0] = badstep
    path, data = fixture(tmp_path)
    src = tmp_path / "train.txt"
    src.write_text(json.dumps(rec), encoding="utf-8")
    data["purposes"] = ["trajectory"]
    data["files"][0]["sha256"] = __import__("hashlib").sha256(
        src.read_bytes()).hexdigest()
    write_review(path, data)
    with pytest.raises(ValueError):
        load_reviewed_records(path, purpose="trajectory")
