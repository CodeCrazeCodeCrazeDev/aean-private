"""Executable checks for decision-intelligence-v1 (upgrade 02)."""
import pytest

from ops.decision_envelope import AUTHORITY_FIELDS
from ops.decision_intelligence import decide, evpi, evsi


def spec(**kw):
    base = {
        "scenarios": {"demand_high": 0.5, "demand_low": 0.5},
        "alternatives": [
            {"id": "build_integration", "cost": 10,
             "resources": {"eng_days": 5},
             "utility": {"demand_high": 100, "demand_low": 0}},
            {"id": "manual_service", "cost": 5,
             "resources": {"eng_days": 1},
             "utility": {"demand_high": 40, "demand_low": 30}},
            {"id": "big_bet", "cost": 500,
             "resources": {"eng_days": 40},
             "utility": {"demand_high": 2000, "demand_low": -100}}],
        "budget": 100, "resource_limits": {"eng_days": 10},
        "calibrated": True}
    base.update(kw)
    return base


def test_selects_feasible_max_eu_and_never_grants_authority():
    r = decide(spec())
    assert r["disposition"] == "review" and r["selected"] == "build_integration"
    big = next(x for x in r["ranking"] if x["id"] == "big_bet")
    assert not big["feasible"] and "over_budget" in big["excluded_because"]
    assert all(r[f] is False for f in AUTHORITY_FIELDS)


def test_uncalibrated_defers_and_infeasible_abstains_and_floor_excludes():
    assert decide(spec(calibrated=False))["disposition"] == "defer"
    assert decide(spec(calibrated=False))["selected"] is None
    r = decide(spec(budget=1))
    assert r["disposition"] == "abstain" and r["selected"] is None
    r = decide(spec(downside_floor=0))
    assert r["selected"] == "manual_service"
    r = decide(spec(resource_limits={}))
    assert r["disposition"] == "abstain"


def test_value_of_information_triggers_investigation():
    s = spec(information_probes=[
        {"id": "pilot_survey", "cost": 2,
         "reveals": [["demand_high"], ["demand_low"]]}])
    r = decide(s)
    assert r["disposition"] == "investigate"
    assert r["recommended_probe"] == "pilot_survey"
    assert r["information_probes"][0]["evsi"] == pytest.approx(17.5)
    assert r["evpi"] == pytest.approx(17.5)
    s["information_probes"][0]["cost"] = 50
    assert decide(s)["disposition"] == "review"
    uninformative = spec(information_probes=[
        {"id": "noise", "cost": 0,
         "reveals": [["demand_high", "demand_low"]]}])
    assert decide(uninformative)["information_probes"][0]["evsi"] == 0


@pytest.mark.parametrize("mut", [
    {"scenarios": {"a": 0.7, "b": 0.7}},
    {"scenarios": {"demand_high": -0.5, "demand_low": 1.5}},
    {"scenarios": {"demand_high": float("nan"), "demand_low": 0.5}},
])
def test_invalid_probabilities_fail_closed(mut):
    with pytest.raises(ValueError):
        decide(spec(**mut))


def test_tie_abstains_and_partial_probe_partition_rejected():
    s = spec(alternatives=[
        {"id": "a", "utility": {"demand_high": 1, "demand_low": 1}},
        {"id": "b", "utility": {"demand_high": 1, "demand_low": 1}}])
    assert decide(s)["disposition"] == "abstain"
    with pytest.raises(ValueError):
        decide(spec(information_probes=[
            {"id": "p", "cost": 0, "reveals": [["demand_high"]]}]))


def test_probe_must_leave_budget_for_the_actions_it_informs():
    s = spec(budget=12, information_probes=[
        {"id": "pilot_survey", "cost": 3,
         "reveals": [["demand_high"], ["demand_low"]]}])
    r = decide(s)
    assert r["disposition"] == "review"
    assert r["information_probes"][0]["evsi"] == 0
