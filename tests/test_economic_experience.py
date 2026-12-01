import time
import pytest
from ops.economic_experience import (EconomicExperience,
                                     from_decision_cycle)

BASE = dict(venture_id="v1", env_id="sim-7", env_mode="synthetic",
            evidence_class="simulated", initial_state={"cash": 1.0},
            objective="survive", candidates=[{"a": 0}],
            selected={"a": 10}, predicted={"cash": 0.9},
            source="e2e-test")


def test_synthetic_cycle_validates():
    e = from_decision_cycle(**BASE)
    assert e.outcome_maturity == "pending" and e.digest()


def test_simulated_cannot_be_verified_observed():
    with pytest.raises(ValueError, match="simulated"):
        from_decision_cycle(**{**BASE, "realized": {"cash": 0.8},
                               "verification_status": "verified",
                               "outcome_maturity": "mature"})


def test_real_intervention_needs_authorization():
    with pytest.raises(ValueError, match="authorization"):
        from_decision_cycle(**{**BASE, "env_mode": "authorized_intervention",
                               "evidence_class": "observed"})
    e = from_decision_cycle(**{**BASE, "env_mode": "authorized_intervention",
                               "evidence_class": "observed",
                               "authorization_reference": "op-approval-42"})
    assert e.authorization_reference == "op-approval-42"


def test_future_information_rejected():
    now = time.time()
    with pytest.raises(ValueError, match="future"):
        from_decision_cycle(**{**BASE, "observed_at": now,
                               "known_at": now - 10})


def test_missing_provenance_rejected():
    with pytest.raises(ValueError, match="provenance"):
        e = EconomicExperience(experience_id="x", venture_id="v",
                               environment_id="e", env_mode="synthetic",
                               evidence_class="simulated", observed_at=1,
                               known_at=1, initial_state={}, objective="",
                               candidates=[], selected={}, predicted={},
                               provenance={})
        e.validate()
