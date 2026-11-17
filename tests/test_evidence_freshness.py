"""Tests for ops/evidence_freshness.py + the third procurement skill
(assess_evidence_freshness v1) through the registry lifecycle."""

from ops import Operator
from ops.evidence_freshness import freshness_report
from ops.skill_registry import SkillRegistry


def _f(verified=True, known_at="2026-11-10"):
    ev = {}
    if verified is not None:
        ev["verified"] = verified
    if known_at is not None:
        ev["known_at"] = known_at
    ev["source"] = "vendor-portal"
    return {"value": "x", "evidence": ev}


def test_field_statuses_cover_all_states():
    cat = [{"product_id": "p", "price": _f(),
            "license": _f(known_at="2026-01-01"),
            "sla": _f(verified=False),
            "features": _f(known_at=None),
            "notes": {"value": "plain mapping no evidence"}}]
    r = freshness_report({"as_of": "2026-11-17"}, cat)
    fields = r["candidates"][0]["fields"]
    assert fields["price"]["status"] == "verified_fresh"
    assert fields["license"]["status"] == "verified_stale"
    assert fields["sla"]["status"] == "unverified"
    assert fields["features"]["status"] == "verified_undated"
    assert fields["notes"]["status"] == "no_evidence_block"
    assert r["authorizes_purchase"] is False


def test_max_age_override_respected():
    cat = [{"product_id": "p",
            "price": _f(known_at="2026-11-10")}]
    strict = freshness_report(
        {"as_of": "2026-11-17", "max_evidence_age_days": 3}, cat)
    lax = freshness_report(
        {"as_of": "2026-11-17", "max_evidence_age_days": 30}, cat)
    assert strict["candidates"][0]["fields"]["price"]["status"] == \
        "verified_stale"
    assert lax["candidates"][0]["fields"]["price"]["status"] == \
        "verified_fresh"


def test_verdicts_and_aggregates():
    cat = [{"product_id": "fresh", "a": _f()},
           {"product_id": "old",
            "a": _f(known_at="2020-01-01")},
           {"product_id": "claim", "a": _f(verified=False)},
           {"product_id": "mixed", "a": _f(), "b": _f(verified=False)}]
    r = freshness_report({"as_of": "2026-11-17"}, cat)
    by_id = {c["product_id"]: c["verdict"] for c in r["candidates"]}
    assert by_id == {"fresh": "healthy", "old": "decaying",
                     "claim": "unsupported", "mixed": "unsupported"}
    assert r["fully_supported"] == ["fresh"]
    assert r["field_totals"]["verified_stale"] == 1


def test_scalar_and_list_fields_ignored():
    cat = [{"product_id": "p", "price": 29,
            "integrations": ["slack"], "a": _f()}]
    r = freshness_report({"as_of": "2026-11-17"}, cat)
    assert set(r["candidates"][0]["fields"]) == {"a"}


SKILL_SPEC = {
    "contract": "skill-contract-v1",
    "skill_id": "assess_evidence_freshness",
    "version": 1,
    "domain": "software_procurement",
    "task": "audit per-field evidence freshness: verified status, "
            "known_at age vs max_evidence_age_days, stale fields",
    "preconditions": ["product fields carry {value, evidence} blocks"],
    "inputs": {"requirements": "mapping (as_of, "
                              "max_evidence_age_days optional)",
               "catalog": "list of product mappings"},
    "outputs": {"candidates": "per-product field audits + verdict",
                "field_totals": "aggregate status counts"},
    "procedure": {
        "impl": "ops.evidence_freshness:freshness_report",
        "steps": ["resolve as_of + max_evidence_age_days",
                  "classify each evidence block per field",
                  "emit per-product healthy/decaying/unsupported "
                  "verdicts"]},
    "tool_permissions": ["verify_evidence", "compare"],
    "evidence_requirements": ["evidence.known_at timestamps",
                              "evidence.verified flags"],
    "known_limitations": [
        "freshness is declared by the evidence layer; a forged "
        "known_at is out of scope",
        "does not re-fetch or re-verify evidence"],
    "verification_method": "tests/test_evidence_freshness.py",
    "regression_tests": ["test_evidence_freshness"],
    "provenance": {"source": "aean-genesis goal skill 3",
                   "authored_by": "devin",
                   "authored_at": "2026-11-17"},
}


def test_third_skill_full_lifecycle_and_execution():
    reg = SkillRegistry(op=Operator(":memory:"))
    reg.register(SKILL_SPEC)
    for state in ("extracted", "normalized", "verified",
                  "registered", "tested", "promoted"):
        reg.transition("assess_evidence_freshness", state, version=1)
    usable = reg.usable("assess_evidence_freshness", 1)
    assert usable["usable"] and usable["authorizes"] is False

    import importlib
    mod, fn = SKILL_SPEC["procedure"]["impl"].split(":")
    report = getattr(importlib.import_module(mod), fn)(
        {"as_of": "2026-11-17"},
        [{"product_id": "x", "a": _f()}])
    assert report["fully_supported"] == ["x"]

    reg.revoke("assess_evidence_freshness", 1)
    assert not reg.usable("assess_evidence_freshness", 1)["usable"]
    assert reg.active("assess_evidence_freshness") is None
