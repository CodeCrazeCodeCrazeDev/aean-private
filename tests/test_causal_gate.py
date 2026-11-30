"""Unit tests for belief.causal_gate — the evidence-gated causal claim
levels. The gate's whole contract is asymmetric: observational evidence
can never produce an identified claim, no matter the correlation."""
import pytest

from belief.causal_gate import (classify, gate, permits_effect_claim,
                                validate_claim, LEVELS)


def _claim(**over):
    c = {"claim": "spend increases revenue",
         "subject": "marketing spend", "outcome": "revenue",
         "evidence": [{"kind": "observational_stream",
                       "source_id": "s1", "basis": "observed"}]}
    c.update(over)
    return c


def test_observational_only_never_identified():
    for kind in ("observational_stream", "temporal_precedence",
                 "correlational"):
        c = _claim(evidence=[{"kind": kind, "source_id": "s",
                              "basis": "observed"}],
                   effect_estimate=0.4, uncertainty=0.1,
                   confounders=["regime"])
        assert classify(c) == "observational_association"
        assert not permits_effect_claim(c)


def test_no_amount_of_observational_evidence_promotes():
    c = _claim(evidence=[
        {"kind": "observational_stream", "source_id": f"s{i}",
         "basis": "observed"} for i in range(200)],
        effect_estimate=0.9, uncertainty=0.01,
        confounders=["regime"])
    assert classify(c) != "identified_intervention"


@pytest.mark.parametrize("kind", ["controlled_intervention",
                                  "preregistered_experiment",
                                  "exogenous_variation"])
def test_controlled_evidence_with_complete_record_identifies(kind):
    c = _claim(evidence=[{"kind": kind, "source_id": "s",
                          "basis": "simulated"}],
               effect_estimate=0.3, uncertainty=0.1,
               confounders=["regime", "cash"])
    assert classify(c) == "identified_intervention"
    assert permits_effect_claim(c)


@pytest.mark.parametrize("missing", ["effect_estimate", "uncertainty",
                                     "confounders"])
def test_controlled_evidence_incomplete_record_downgraded(missing):
    c = _claim(evidence=[{"kind": "controlled_intervention",
                          "source_id": "s", "basis": "simulated"}],
               mechanism="randomization removes confounding",
               effect_estimate=0.3, uncertainty=0.1,
               confounders=["regime"])
    del c[missing]
    assert classify(c) != "identified_intervention"
    assert not permits_effect_claim(c)


def test_mechanism_requires_falsifiable_text():
    c = _claim(mechanism="demand responds to price through elasticity")
    assert classify(c) == "mechanistic_hypothesis"
    c2 = _claim(mechanism="")
    assert classify(c2) == "observational_association"


def test_confounders_must_be_explicitly_declared():
    c = _claim(evidence=[{"kind": "controlled_intervention",
                          "source_id": "s", "basis": "simulated"}],
               effect_estimate=0.3, uncertainty=0.1, confounders=[])
    assert classify(c) != "identified_intervention"


def test_unknown_evidence_kind_rejected():
    with pytest.raises(ValueError):
        validate_claim(_claim(evidence=[
            {"kind": "vibes", "source_id": "s", "basis": "observed"}]))


def test_gate_reports_missing_requirements():
    g = gate(_claim())
    assert g["level"] == "observational_association"
    assert "controlled_assignment_evidence" in \
        g["missing_for_identification"]
    assert g["permits_effect_claim"] is False


def test_nonfinite_effect_rejected():
    with pytest.raises(ValueError):
        validate_claim(_claim(effect_estimate=float("nan")))
    with pytest.raises(ValueError):
        validate_claim(_claim(effect_estimate="big"))


def test_negative_uncertainty_rejected():
    with pytest.raises(ValueError):
        validate_claim(_claim(uncertainty=-0.1))


def test_empty_evidence_rejected():
    with pytest.raises(ValueError):
        validate_claim(_claim(evidence=[]))


def test_levels_ordering():
    assert LEVELS == ("unidentified", "observational_association",
                      "mechanistic_hypothesis", "identified_intervention")
