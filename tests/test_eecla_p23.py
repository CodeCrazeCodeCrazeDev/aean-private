import time
import pytest
from ops.economic_experience import from_decision_cycle
from ops.outcome_attribution import verify_outcome, attribute
from ops.experience_dataset import build_dataset, verify_isolation

NOW = time.time()

def mkexp(vid="v1", ec="simulated", mode="synthetic", kat=None, **kw):
    return from_decision_cycle(venture_id=vid, env_id="e1", env_mode=mode,
        evidence_class=ec, initial_state={"cash": 1}, objective="o",
        candidates=[], selected={"a": 1}, predicted={"cash": 0.9},
        source="t", observed_at=NOW-20, known_at=kat or NOW-10,
        attribution_uncertainty=0.4, **kw)


def test_verification_classes():
    sim = mkexp()
    assert verify_outcome(sim, {"cash": .8})["verification"] == "pending"
    obs = mkexp(ec="observed", mode="live_observational",
                authorization_reference="r1")
    v = verify_outcome(obs, {"cash": .8})
    assert v["verification"] == "verified"
    assert verify_outcome(obs, {"cash": .8},
                          prior_digests={v["digest"]})["verification"] == "duplicate"


def test_attribution_never_overclaims():
    obs = mkexp(ec="observed", mode="authorized_intervention",
                authorization_reference="r1")
    a = attribute(obs, {"cash": .8})
    assert a["attribution_class"] == "unverified_hypothesis"  # no counterfactual
    a2 = attribute(obs, {"cash": .8}, counterfactual={"cash": .7})
    assert a2["attribution_class"] == "estimated_contribution"
    sim = mkexp()
    assert attribute(sim, {"cash": .8},
                     counterfactual={"cash": .7})["attribution_class"] \
        == "simulated_counterfactual"


def test_dataset_timesafe_holdout_isolation():
    exps = [mkexp(vid=f"v{i}") for i in range(8)]
    future = mkexp(vid="vf", kat=NOW + 1000)
    rest = mkexp(vid="vr", data_use_restrictions=["confidential"])
