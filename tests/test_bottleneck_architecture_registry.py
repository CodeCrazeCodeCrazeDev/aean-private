import copy

from scripts.bottleneck_architecture_registry import load_registry, summary, validate_registry


def test_repository_bottleneck_registry_valid():
    assert validate_registry(load_registry()) == []


def test_missing_simple_resolution_fails():
    reg = copy.deepcopy(load_registry())
    reg["capability_bottlenecks"][0]["simple_or_data_resolution"] = ""
    assert any("simple/data resolution" in e for e in validate_registry(reg))


def test_unknown_targeted_bottleneck_fails():
    reg = copy.deepcopy(load_registry())
    reg["candidate_families"][0]["targeted_bottlenecks"].append("missing_capability")
    assert any("unknown bottleneck" in e for e in validate_registry(reg))


def test_registry_summary_identifies_unblocked_direction():
    out = summary(load_registry())
    assert out["capabilities"] == 10
    assert out["candidate_families"] == 9
    assert "exogenous-instrument identifiability" in out["highest_value_unblocked"]
