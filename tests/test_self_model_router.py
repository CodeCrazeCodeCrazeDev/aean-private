import os, tempfile
import pytest
from ops.kernel import Operator
from ops.self_model import (SELF_VENTURE, build_self_model, materialize,
                            load_latest)
from ops.intelligence_router import route, DEFAULT_REGISTRY


@pytest.fixture
def kernel(tmp_path):
    return Operator(str(tmp_path / "k.db"))


def test_self_model_versioned_and_fail_closed(kernel):
    sm = build_self_model({
        "forecast": {"status": "qualified", "evidence_label": "[MEASURED]",
                     "source": "forecast_baselines.py"},
        "bad_claim": {"status": "qualified", "evidence_label": "bogus"},
    })
    r1 = materialize(kernel, sm)
    r2 = materialize(kernel, sm)
    assert (r1["version"], r2["version"]) == (1, 2)
    got = load_latest(kernel)
    assert got["version"] == 2
    assert got["capabilities"]["bad_claim"]["status"] == "unmeasured"
    assert got["capabilities"]["forecast"]["evidence_label"] == "measured"


def test_router_picks_measured_best():
    v = route("forecast_1step")
    assert v["decision"] == "persistence"   # 0.08 < ridge 0.15 < wm 0.40


def test_router_regime_exclusion():
    v = route("plan_closed_loop", regime="citizen_demand")
    assert v["decision"] == "rules"         # puct excluded in this regime


def test_router_abstains_fail_closed():
    assert route("nonexistent_task")["decision"] == "abstain"
    v = route("forecast_1step", min_score=0.01)
    assert v["decision"] == "abstain"       # nothing beats 0.01 miss


def test_router_neural_providers_suspended_dca01():
    """WS1 / DCA-01 final disposition: neural providers are ineligible in
    the operating configuration regardless of regime — the measured
    history is preserved in the registry as evidence, but suspension
    dominates eligibility. Rules/statistical providers are unaffected."""
    v = route("plan_closed_loop")
    assert v["decision"] == "rules"        # not puct, even in no regime
    v = route("plan_closed_loop", regime="tom_competitors")
    assert v["decision"] == "rules"        # even in puct's best regime
    v = route("forecast_1step")
    assert v["decision"] == "persistence"  # statistical path unaffected
    # suspension evidence is carried in the registry data itself
    puct = DEFAULT_REGISTRY["plan_closed_loop"]["puct"]
    assert puct["suspended"] is True
    assert "DCA-01" in puct["suspension_evidence"]
    assert puct["score"] == 0.75  # historical measurement preserved, not erased
