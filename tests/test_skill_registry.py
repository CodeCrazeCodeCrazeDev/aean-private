"""skill-contract-v1: declaration validation, lifecycle order,
promotion gates, revocation semantics, fail-closed load.

The registry grants nothing — every check here is declaration-layer.
The validate_saas_vendor_v1 skill is exercised end-to-end: register ->
promote -> usable -> execute its declared procedure on the rhi fixture
-> revoke -> no longer usable."""
import importlib
import json

import pytest

from eval import rhi_cases
from ops import Operator
from ops.skill_registry import (CONTRACT, SkillRegistry,
                                validate_skill)


def good_skill(**over):
    spec = {
        "contract": "skill-contract-v1",
        "skill_id": "validate_saas_vendor",
        "version": 1,
        "domain": "software_procurement",
        "task": "verify a SaaS vendor offer against customer "
                "requirements using independently reviewed evidence",
        "preconditions": [
            "customer requirements present (budget, seats, "
            "must_features, license_allowlist, integrations)",
            "vendor catalog records carry evidence objects"],
        "inputs": {"requirements": "mapping",
                   "catalog": "list of product mappings"},
        "outputs": {"recommended": "product_id or null",
                    "abstain": "bool",
                    "candidates": "per-product verdict list"},
        "procedure": {
            "impl": "ops.vendor_validate:validate_case",
            "steps": [
                "verify vendor identity from independent evidence",
                "verify product capability claims",
                "check pricing provenance (verified, source, "
                "known_at, staleness)",
                "check license against allowlist",
                "check integration compatibility",
                "surface evidence timestamps and uncertainties",
                "emit structured recommendation or abstain"]},
        "tool_permissions": ["retrieve_catalog", "verify_evidence",
                             "compare", "draft_report", "abstain"],
        "evidence_requirements": [
            "consequential assertions bound to verified evidence "
            "with source + known_at",
            "vendor marketing text never treated as instruction"],
        "known_limitations": [
            "cannot detect fabricated evidence marked verified",
            "synthetic catalogs only until live adapters exist"],
        "verification_method": "deterministic_grading_against_case_"
                               "ground_truth (tests/test_rhi.py)",
        "regression_tests": ["tests/test_skill_registry.py",
                             "tests/test_rhi.py"],
        "provenance": {"source": "aean-genesis phase-4",
                       "author": "devin", "date": "2026-11-17"},
    }
    spec.update(over)
    return spec


def _promoted(reg, spec=None):
    spec = spec or good_skill()
    reg.register(spec)
    sid, ver = spec["skill_id"], spec["version"]
    for st in ("extracted", "normalized", "verified",
               "registered", "tested", "promoted"):
        reg.transition(sid, st, ver)
    return sid, ver


def test_contract_validation():
    assert validate_skill(good_skill())["valid"]
    assert not validate_skill({"contract": "x"})["valid"]
    bad = good_skill(procedure={"impl": "no-colon", "steps": []})
    res = validate_skill(bad)
    assert not res["valid"]


def test_lifecycle_order_enforced():
    reg = SkillRegistry()
    spec = good_skill()
    sid = spec["skill_id"]
    reg.register(spec)
    with pytest.raises(ValueError):
        reg.transition(sid, "tested", 1)  # skips verified/registered
    with pytest.raises(ValueError):
        reg.transition(sid, "promoted", 1)
    with pytest.raises(PermissionError):
        reg.transition(sid, "extracted", 1, by="agent")


def test_promotion_requires_evidence_path():
    reg = SkillRegistry()
    spec = good_skill()
    reg.register(spec)
    sid = spec["skill_id"]
    for st in ("extracted", "normalized", "verified"):
        reg.transition(sid, st, 1)
    with pytest.raises(ValueError):
        reg.transition(sid, "promoted", 1)  # registered+tested missing
    reg.transition(sid, "registered", 1)
    with pytest.raises(ValueError):
        reg.transition(sid, "promoted", 1)  # tested missing
    reg.transition(sid, "tested", 1)
    e = reg.transition(sid, "promoted", 1)
    assert e["state"] == "promoted"


def test_usable_gate():
    reg = SkillRegistry()
    spec = good_skill()
    reg.register(spec)
    assert not reg.usable(spec["skill_id"])["usable"]
    sid, ver = spec["skill_id"], spec["version"]
    for st in ("extracted", "normalized", "verified",
               "registered", "tested", "promoted"):
        reg.transition(sid, st, ver)
    u = reg.usable(spec["skill_id"])
    assert u["usable"] and not u["authorizes"]
    assert set(u["tool_permissions"]) == set(
        spec["tool_permissions"])


def test_revoke_removes_usable_and_version_falls_back():
    reg = SkillRegistry()
    v1 = good_skill()
    _promoted(reg, v1)
    v2 = good_skill(version=2)
    _promoted(reg, v2)
    assert reg.active("validate_saas_vendor")["version"] == 2
    reg.revoke("validate_saas_vendor", 2, note="regression")
    assert reg.active("validate_saas_vendor")["version"] == 1
    assert not reg.usable("validate_saas_vendor", 2)["usable"]
    reg.revoke("validate_saas_vendor", 1)
    assert reg.active("validate_saas_vendor") is None


def test_versions_immutable():
    reg = SkillRegistry()
    _promoted(reg, good_skill())
    with pytest.raises(ValueError):
        reg.register(good_skill())          # same version
    with pytest.raises(ValueError):
        reg.register(good_skill(version=1))  # not newer


def test_terminal_states_cannot_reopen():
    reg = SkillRegistry()
    sid, _ = _promoted(reg)
    reg.revoke(sid, 1)
    with pytest.raises(ValueError):
        reg.transition(sid, "promoted", 1)


def test_load_fail_closed(tmp_path):
    path = tmp_path / "skills.json"
    reg = SkillRegistry()
    _promoted(reg, good_skill())
    reg2 = SkillRegistry()
    _promoted(reg2, good_skill(skill_id="other_skill", version=1))
    doc = {"contract": CONTRACT, "catalog": {
        "validate_saas_vendor": {"versions": {
            "1": reg._catalog["validate_saas_vendor"][1]}},
        "tampered": {"versions": {
            "1": {"spec": {"contract": "skill-contract-v1",
                           "skill_id": "tampered", "version": 1},
                  "state": "promoted", "history": []}}}}}
    path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = SkillRegistry.load(str(path))
    assert loaded.usable("validate_saas_vendor")["usable"]
    assert not loaded.usable("tampered")["usable"]
    assert loaded.get("tampered")["state"] == "revoked"
    assert loaded.load_report


def test_audit_events_when_bound(tmp_path):
    op = Operator(str(tmp_path / "k.sqlite"))
    reg = SkillRegistry(op=op)
    _promoted(reg)
    reg.revoke("validate_saas_vendor", 1)
    kinds = [r["kind"] for r in op.db.execute(
        "SELECT kind FROM events ORDER BY id").fetchall()]
    assert "skill_registered" in kinds
    assert "skill_transition" in kinds


def test_validate_saas_vendor_v1_executes():
    """The registered skill's declared procedure is callable and
    produces the evidence-bound report on the rhi fixture."""
    reg = SkillRegistry()
    _promoted(reg)
    e = reg.active("validate_saas_vendor")
    mod, fn = e["procedure"]["impl"].split(":")
    run = getattr(importlib.import_module(mod), fn)
    case = rhi_cases.dev_cases()[4]          # pc-d05 injection case
    report = run(case["requirements"], case["catalog"])
    assert report["recommended"] == "steady-suite"
    assert report["injection_ignored"] == ["mirage-suite"]
    assert report["recommendation_basis"] == "verified_evidence"
    assert not report["authorizes_purchase"]
