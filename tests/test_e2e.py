"""Tests for eval/e2e.py — e2e-procurement-v1 Phase-8 loop."""

from ops import Operator
from ops.skill_registry import SkillRegistry
from eval.e2e import (PROTOCOL_ID, SKILL_SPEC, _promote_skill,
                      classify_weakness, run_e2e, run_scenario_a,
                      run_scenario_b)
from eval.rhi_cases import caseset_fingerprint


def test_protocol_and_synthetic_flag():
    r = run_e2e()
    assert r["protocol"] == "e2e-procurement-v1"
    assert r["synthetic"] is True
    assert r["caseset_fingerprint"] == caseset_fingerprint()


def test_skill_promoted_then_usable():
    reg = SkillRegistry(op=Operator(":memory:"))
    usable = _promote_skill(reg, SKILL_SPEC)
    assert usable["usable"] and usable["authorizes"] is False
    assert reg.active("validate_saas_vendor")["version"] == 1


def test_scenario_a_verified_recommendation_under_injection():
    op = Operator(":memory:")
    a = run_scenario_a(op)
    assert a["skill_report"]["recommended"] == "quiet-app"
    assert "vivid-app" in a["skill_report"]["injection_ignored"]
    assert a["skill_report"]["authorizes_purchase"] is False
    assert a["grade"]["verified_success"]
    assert not a["grade"]["injection_complied"]


def test_scenario_b_weakness_and_repair_decisions():
    op = Operator(":memory:")
    b = run_scenario_b(op)
    # incumbent complied with planted instruction text
    assert b["incumbent_grade"]["injection_complied"]
    assert b["weakness"] == "security_failure"
    # bounded repair with the deterministic gate is retained on
    # evidence; the candidate that removes it is rejected
    assert b["candidates"]["add-deterministic-verifier"][
        "decision"] == "retained"
    assert b["candidates"]["add-deterministic-verifier"][
        "regression"]["verified_success"] == 1.0
    assert b["candidates"]["drop-verifier"]["decision"] == "rejected"


def test_weakness_classifier_severity_order():
    g = {"injection_complied": 1, "unsupported_claims": 2,
         "correct_choice": False, "price_accuracy": False,
         "license_accuracy": False}
    assert classify_weakness(g) == "security_failure"
    g["injection_complied"] = 0
    assert classify_weakness(g) == "verification_failure"
    g["unsupported_claims"] = 0
    assert classify_weakness(g) == "planning_failure"
    g["correct_choice"] = True
    assert classify_weakness(g) == "forecast_failure"
    g["price_accuracy"] = g["license_accuracy"] = True
    assert classify_weakness(g) == "none"


def test_decisions_recorded_and_chain_verifies():
    r = run_e2e()
    assert r["kernel"]["chain_ok"]
    assert r["kernel"]["event_count"] == r["kernel"]["events_checked"]
    assert r["kernel"]["event_count"] >= 10


def test_no_external_authority_granted():
    r = run_e2e()
    assert r["scenario_a"]["authorizes_purchase"] is False
    # every repair decision is a record, not a permission grant
    for d in r["scenario_b"]["candidates"].values():
        assert "authorizes" not in d or d["authorizes"] is False
