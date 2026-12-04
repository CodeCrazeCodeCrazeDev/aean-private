"""Adaptation-promotion gate: fail-closed discipline evidence."""
from ops.adaptation_promotion import evaluate_adaptation

PROPOSAL = {"adaptation_id": "recal-001", "mechanism": "recalibrated_forecast",
            "frozen_baseline_id": "ridge-delta-v1"}
GOOD_COMPARISON = {"windows_precommitted": True, "precommitted_windows": ["w1", "w2"],
                   "windows": {"w1": {"baseline": {"metric": 0.4}, "adapted": {"metric": 0.55},
                                      "delta": 0.15, "ci_low": 0.05, "ci_high": 0.25},
                               "w2": {"baseline": {"metric": 0.42}, "adapted": {"metric": 0.5},
                                      "delta": 0.08, "ci_low": 0.01, "ci_high": 0.16}}}
GENUINE = [{"outcome_id": "o1", "basis": "observed", "synthetic": False,
            "source_id": "stripe-recon-1", "consent_ref": "pilot-consent-1",
            "observed_at": "2026-12-01"}]


def test_no_outcomes_is_no_evidence_not_promotion():
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, [])
    assert cert["verdict"] == "no_evidence"
    assert cert["executes_nothing"] is True


def test_synthetic_outcomes_never_eligible():
    fake = [dict(GENUINE[0], synthetic=True)]
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, fake,
                               {"reviewer": "independent", "approved": True})
    assert cert["verdict"] == "reject"
    assert "ineligible" in cert["reasons"][0]


def test_simulated_basis_rejected():
    fake = [dict(GENUINE[0], basis="simulated")]
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, fake)
    assert cert["verdict"] == "reject"


def test_missing_consent_rejected():
    bad = [dict(GENUINE[0], consent_ref=None)]
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, bad)
    assert cert["verdict"] == "reject"


def test_posthoc_windows_rejected():
    bad = dict(GOOD_COMPARISON, windows_precommitted=False)
    cert = evaluate_adaptation(PROPOSAL, bad, GENUINE)
    assert cert["verdict"] == "reject"


def test_harm_window_blocks_even_with_improvement():
    mixed = dict(GOOD_COMPARISON)
    mixed["windows"] = dict(GOOD_COMPARISON["windows"])
    mixed["windows"]["w2"] = {"baseline": {"metric": 0.5}, "adapted": {"metric": 0.3},
                              "delta": -0.2, "ci_low": -0.3, "ci_high": -0.05}
    cert = evaluate_adaptation(PROPOSAL, mixed, GENUINE,
                               {"reviewer": "independent", "approved": True})
    assert cert["verdict"] == "reject"
    assert "harm" in cert["reasons"][0]


def test_no_self_approval_even_when_all_else_perfect():
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, GENUINE, None)
    assert cert["verdict"] == "reject"
    assert "never self-approves" in cert["reasons"][0]


def test_positive_control_complete_evidence_promotes():
    """The gate must be passable in principle — not vacuously impossible —
    when genuine evidence, precommitted improvement, and independent review
    all exist."""
    cert = evaluate_adaptation(PROPOSAL, GOOD_COMPARISON, GENUINE,
                               {"reviewer": "independent-reviewer", "approved": True})
    assert cert["verdict"] == "promote"
    assert cert["modifies_no_mechanism"] is True
