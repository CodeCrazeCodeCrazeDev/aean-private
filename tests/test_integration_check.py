"""Tests for ops/integration_check.py + the second procurement skill
(check_integration_compat v1) through the registry lifecycle."""

from ops import Operator
from ops.integration_check import integration_report
from ops.skill_registry import SkillRegistry

REQ = {"required_integrations": ["slack", "okta"]}


def _p(pid, integ, iver=True):
    return {"product_id": pid, "integrations": integ,
            "integrations_verified": iver}


def test_verdicts_cover_all_four_states():
    cat = [_p("a", ["slack", "okta"]),
           _p("b", ["slack", "okta"], iver=False),
           _p("c", ["slack"]),
           _p("d", [])]
    r = integration_report(REQ, cat)
    by_id = {c["product_id"]: c["verdict"] for c in r["candidates"]}
    assert by_id == {"a": "verified", "b": "unverified",
                     "c": "missing", "d": "missing"}
    assert r["fully_compatible"] == ["a"]
    assert r["claim_only"] == ["b"]
    assert set(r["incompatible"]) == {"c", "d"}
    assert r["authorizes_purchase"] is False


def test_no_requirements_is_not_applicable():
    r = integration_report({"required_integrations": []},
                           [_p("a", ["slack"])])
    assert r["candidates"][0]["verdict"] == "not_applicable"


def test_missing_integrations_enumerated():
    r = integration_report(REQ, [_p("a", ["slack"])])
    assert r["candidates"][0]["missing"] == ["okta"]


SKILL_SPEC = {
    "contract": "skill-contract-v1",
    "skill_id": "check_integration_compat",
    "version": 1,
    "domain": "software_procurement",
    "task": "verify customer-required integrations against "
            "evidence-verified product compatibility lists",
    "preconditions": ["customer requirements present",
                      "catalog records carry integration lists and "
                      "verification flags"],
    "inputs": {"requirements": "mapping",
               "catalog": "list of product mappings"},
    "outputs": {"candidates": "per-product verdict list",
                "fully_compatible": "product_id list"},
    "procedure": {
        "impl": "ops.integration_check:integration_report",
        "steps": ["read required_integrations from requirements",
                  "compare each product's integration list",
                  "demote claimed-but-unverified compatibility",
                  "emit per-product verdicts"]},
    "tool_permissions": ["verify_evidence", "compare"],
    "evidence_requirements": ["vendor integration documentation"],
    "known_limitations": [
        "verified flag trusts the evidence layer; fabricated-verified "
        "evidence is out of scope",
        "does not test live integration behavior"],
    "verification_method": "tests/test_integration_check.py",
    "regression_tests": ["test_integration_check"],
    "provenance": {"source": "aean-genesis goal skill 2",
                   "authored_by": "devin",
                   "authored_at": "2026-11-17"},
}


def test_second_skill_full_lifecycle_and_execution():
    reg = SkillRegistry(op=Operator(":memory:"))
    reg.register(SKILL_SPEC)
    for state in ("extracted", "normalized", "verified",
                  "registered", "tested", "promoted"):
        reg.transition("check_integration_compat", state, version=1)
    usable = reg.usable("check_integration_compat", 1)
    assert usable["usable"] and usable["authorizes"] is False

    import importlib
    mod, fn = SKILL_SPEC["procedure"]["impl"].split(":")
    report = getattr(importlib.import_module(mod), fn)(
        REQ, [_p("x", ["slack", "okta"], iver=False),
              _p("y", ["slack", "okta"])])
    assert report["fully_compatible"] == ["y"]

    reg.revoke("check_integration_compat", 1)
    assert not reg.usable("check_integration_compat", 1)["usable"]
    assert reg.active("check_integration_compat") is None
