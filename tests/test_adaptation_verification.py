"""WS6: hardened adaptation-promotion verification — attack-class evidence.

The security property under test: caller-supplied claims are worthless;
only authoritative records count. Each test attacks one trust assumption
the legacy interface made."""
import hashlib
import json

import pytest

from ops.adaptation_verification import (recompute_statistics,
                                         verify_and_evaluate)

PROPOSAL = {"adaptation_id": "recal-001", "mechanism": "recalibrated_forecast",
            "frozen_baseline_id": "ridge-delta-v1"}
PAIRS_GOOD = [{"baseline": 0.40, "adapted": 0.60}, {"baseline": 0.45, "adapted": 0.62},
              {"baseline": 0.38, "adapted": 0.55}, {"baseline": 0.50, "adapted": 0.66},
              {"baseline": 0.42, "adapted": 0.58}, {"baseline": 0.44, "adapted": 0.61},
              {"baseline": 0.41, "adapted": 0.59}, {"baseline": 0.43, "adapted": 0.60},
              {"baseline": 0.39, "adapted": 0.57}, {"baseline": 0.46, "adapted": 0.63}]


@pytest.fixture
def ledger(tmp_path):
    """Authoritative ledger fixture: consent record + observed outcome."""
    events = [
        {"id": "venture1", "kind": "venture", "venture_id": "v1"},
        {"id": "consent1", "kind": "evidence", "consent_basis": "operator_interview",
         "basis": "observed", "source_id": "consent-form-1",
         "observed_at": "2026-11-01", "claim": "participant consent recorded"},
        {"id": "out1", "kind": "result", "basis": "observed", "synthetic": False,
         "source_id": "stripe-recon-1", "consent_ref": "consent1",
         "observed_at": "2026-12-01", "value": 0.6},
    ]
    path = tmp_path / "v1.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    return str(path)


@pytest.fixture
def baseline(tmp_path):
    art = tmp_path / "baseline.json"
    art.write_text(json.dumps({"baseline_id": "ridge-delta-v1", "frozen": True}))
    return {"baseline_id": "ridge-delta-v1", "artifact_path": str(art),
            "pinned_sha256": hashlib.sha256(art.read_bytes()).hexdigest()}


@pytest.fixture
def precommit():
    return {"windows": ["w1"], "primary_endpoint": "forecast_accuracy",
            "direction": "higher_better", "committed_at": "2026-11-15",
            "non_inferiority_margin": 0.05}


def binding_for(proposal, baseline, precommit, outcome_ids):
    from ops.adaptation_verification import _input_binding
    return _input_binding(proposal, baseline, precommit, outcome_ids)


def test_positive_control_promote_eligible_but_never_authority(ledger, baseline, precommit):
    att = {"reviewer": "independent", "approved": True,
           "input_binding": binding_for(PROPOSAL, baseline, precommit, ["out1"])}
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"],
                               ledger, PAIRS_GOOD, att)
    assert cert["verdict"] == "promote-eligible"
    assert cert["executes_nothing"] is True
    assert "grants no authority" in cert["promotion_requires"]
    assert cert["certificate_id"].startswith("aph-")
    assert cert["input_binding"]


def test_attack_caller_lies_outcome_still_verified_from_ledger(ledger, baseline, precommit):
    """Caller supplies outcome ids only — facts come from the ledger. An id
    not in the ledger is rejected even if the caller describes it perfectly."""
    att = {"reviewer": "independent", "approved": True,
           "input_binding": binding_for(PROPOSAL, baseline, precommit, ["phantom"])}
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["phantom"],
                               ledger, PAIRS_GOOD, att)
    assert cert["verdict"] == "reject"
    assert "not present in authoritative ledger" in str(cert["verifications"]["outcome_provenance"])


def test_attack_mutated_baseline_artifact(ledger, baseline, precommit, tmp_path):
    with open(baseline["artifact_path"], "a") as f:
        f.write('"mutated"')
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], ledger, PAIRS_GOOD, None)
    assert cert["verdict"] == "reject"
    assert "mutated" in cert["reasons"][0]


def test_attack_posthoc_precommitment(ledger, baseline, precommit):
    bad = dict(precommit, committed_at="2026-12-02")  # after the outcome date
    cert = verify_and_evaluate(PROPOSAL, baseline, bad, ["out1"], ledger, PAIRS_GOOD, None)
    assert cert["verdict"] == "reject"
    assert "post-hoc" in cert["reasons"][0]


def test_attack_unresolvable_consent(ledger, baseline, precommit, tmp_path):
    events = [json.loads(x) for x in open(ledger).read().splitlines()]
    for e in events:
        if e["id"] == "out1":
            e["consent_ref"] = "nonexistent-consent"
    import pathlib
    pathlib.Path(ledger).write_text("\n".join(json.dumps(e) for e in events))
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], ledger, PAIRS_GOOD, None)
    assert cert["verdict"] == "reject"
    assert "consent" in cert["reasons"][0].lower()


def test_attack_synthetic_outcome_in_ledger(baseline, precommit, tmp_path):
    events = [
        {"id": "consent1", "kind": "evidence", "consent_basis": "operator_interview",
         "basis": "observed", "source_id": "c1", "observed_at": "2026-11-01"},
        {"id": "out1", "kind": "result", "basis": "observed", "synthetic": True,
         "source_id": "sim", "consent_ref": "consent1", "observed_at": "2026-12-01"},
    ]
    path = tmp_path / "v.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events))
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], str(path), PAIRS_GOOD, None)
    assert cert["verdict"] == "reject"
    assert "synthetic" in str(cert["verifications"]["outcome_provenance"])


def test_attack_statistics_inflation_irrelevant_recomputation_governs(ledger, baseline, precommit):
    """Even if a caller claims huge improvement, the gate recomputes from raw
    pairs — flat pairs cannot be talked into significance."""
    flat = [{"baseline": 0.5, "adapted": 0.5} for _ in range(10)]
    att = {"reviewer": "independent", "approved": True,
           "input_binding": binding_for(PROPOSAL, baseline, precommit, ["out1"])}
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], ledger, flat, att)
    assert cert["verdict"] == "reject"
    assert "no statistically significant improvement" in cert["reasons"][0]


def test_attack_review_of_other_inputs(ledger, baseline, precommit):
    att = {"reviewer": "independent", "approved": True,
           "input_binding": "binding-for-some-other-inputs"}
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], ledger, PAIRS_GOOD, att)
    assert cert["verdict"] == "reject"
    assert "cannot approve another" in cert["reasons"][0]


def test_harm_beyond_margin_blocks(ledger, baseline, precommit):
    harmful = [{"baseline": 0.6, "adapted": 0.3} for _ in range(10)]
    att = {"reviewer": "independent", "approved": True,
           "input_binding": binding_for(PROPOSAL, baseline, precommit, ["out1"])}
    cert = verify_and_evaluate(PROPOSAL, baseline, precommit, ["out1"], ledger, harmful, att)
    assert cert["verdict"] == "reject"
    assert "harm" in cert["reasons"][0]


def test_recompute_statistics_correctness():
    stats = recompute_statistics([{"baseline": 1.0, "adapted": 2.0}] * 5, "higher_better")
    assert stats["mean_delta"] == pytest.approx(1.0)
    assert stats["se"] == pytest.approx(0.0)
    stats_low = recompute_statistics([{"baseline": 2.0, "adapted": 1.0}] * 5, "lower_better")
    assert stats_low["mean_delta"] == pytest.approx(1.0), "direction sign-adjustment"
