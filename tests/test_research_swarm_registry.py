"""Validation tests for the machine-readable research swarm registry."""
import copy

from scripts.research_swarm_registry import (load_registry, summary,
                                             validate_registry)


def test_committed_registry_is_valid():
    reg = load_registry()
    assert validate_registry(reg) == []
    out = summary(reg)
    assert out["program_qualification_status"] == "NO_QUALIFIED_ARCHITECTURE"
    assert out["workers"] == 12
    assert out["paid_credits_authorized"] is False


def test_registry_rejects_dangling_worker_reference():
    reg = copy.deepcopy(load_registry())
    reg["tasks"][0]["worker_ids"].append("W99")
    errors = validate_registry(reg)
    assert any("unknown worker W99" in e for e in errors)


def test_registry_rejects_parallelism_overclaim():
    reg = copy.deepcopy(load_registry())
    reg["execution_mode"]["parallelism_misrepresented"] = True
    errors = validate_registry(reg)
    assert any("parallelism" in e for e in errors)


def test_registry_rejects_same_session_qualification_overclaim():
    reg = copy.deepcopy(load_registry())
    reg["tasks"][0]["independent_qualification_status"] = "qualified"
    errors = validate_registry(reg)
    assert any("overclaims" in e for e in errors)
