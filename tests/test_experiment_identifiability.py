import json

from ops.experiment_identifiability import REQUIRED_SECTIONS, evaluate_identifiability_gate


def complete_report(status="pass"):
    return {section: {"status": status} for section in REQUIRED_SECTIONS}


def test_missing_sections_block_experiment():
    result = evaluate_identifiability_gate({})
    assert result["verdict"] == "BLOCKED_BY_IDENTIFIABILITY_GATE"
    assert set(result["missing_sections"]) == set(REQUIRED_SECTIONS)


def test_complete_passing_report_passes():
    result = evaluate_identifiability_gate(complete_report())
    assert result["verdict"] == "PASS"
    assert not result["failed_sections"]


def test_warning_does_not_block_but_is_explicit():
    report = complete_report()
    report["discretization_analysis"] = {"status": "warn"}
    result = evaluate_identifiability_gate(report)
    assert result["verdict"] == "PASS_WITH_WARNINGS"
    assert result["warning_sections"] == ["discretization_analysis"]


def test_failed_oracle_check_blocks_experiment():
    report = complete_report()
    report["oracle_manipulation_check"] = {"status": "fail"}
    result = evaluate_identifiability_gate(report)
    assert result["verdict"] == "BLOCKED_BY_IDENTIFIABILITY_GATE"
    assert result["failed_sections"] == ["oracle_manipulation_check"]


def test_hidden_lag_audit_preserves_negative_result_and_gate_warnings():
    with open("data/hidden_lag_identifiability_audit.json", encoding="utf-8") as fh:
        audit = json.load(fh)
    assert audit["schema"] == "hidden-lag-identifiability-audit-v1"
    assert audit["gate"]["verdict"] in {"PASS", "PASS_WITH_WARNINGS"}
    assert audit["methodological_conclusion"]["original_negative_result_preserved"] is True
    assert "exact-bin" in audit["methodological_conclusion"]["interpretation"]
