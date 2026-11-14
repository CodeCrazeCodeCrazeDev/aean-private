"""Executable checks for goal-directives-v1."""
import json
from pathlib import Path

from scripts.goal_directives import validate_audit


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "audit/goal_directives_v1.json"


def current():
    return json.loads(AUDIT.read_text(encoding="utf-8"))


def test_current_audit_is_valid_and_honest():
    result = validate_audit(current())
    assert result["valid"], result["errors"]
    assert result["directive_count"] == 15
    assert result["real_world_entrepreneurial_competence_demonstrated"] \
        is False
    assert result["real_customers"] == 0
    assert result["real_transactions"] == 0
    assert result["external_actions_authorized"] is False
    assert result["audit_grants_capability"] is False


def test_directive_order_and_status_vocabulary_fail_closed():
    data = current()
    data["directives"] = list(reversed(data["directives"]))
    result = validate_audit(data)
    assert any("exactly D1..D15" in e for e in result["errors"])

    data = current()
    data["directives"][0]["status"] = "fully_proven"
    result = validate_audit(data)
    assert any("unknown status" in e for e in result["errors"])


def test_missing_artifacts_and_honesty_flags_fail():
    data = current()
    data["directives"][0]["artifacts"] = ["ops/nope.py"]
    result = validate_audit(data)
    assert any("artifact missing" in e for e in result["errors"])

    data = current()
    data["global_verdict"]["real_customers"] = 3
    data["global_verdict"]["real_world_entrepreneurial_competence_demonstrated"] \
        = True
    data["authority"]["audit_grants_capability"] = True
    result = validate_audit(data)
    for fragment in ("real_customers", "competence_demonstrated",
                     "audit_grants_capability"):
        assert any(fragment in e for e in result["errors"]), fragment


def test_required_fields_and_execution_steps_enforced():
    data = current()
    data["directives"][4].pop("unresolved")
    data["directives"][4].pop("required_validation")
    result = validate_audit(data)
    assert any("unresolved" in e for e in result["errors"])
    assert any("required_validation" in e for e in result["errors"])

    data = current()
    data["execution_order_assessment"].pop("decide_next_investment")
    result = validate_audit(data)
    assert any("decide_next_investment" in e for e in result["errors"])

    data = current()
    data["evidence_labels"] = ["MEASURED", "PROVEN"]
    result = validate_audit(data)
    assert any("evidence_labels" in e for e in result["errors"])


def test_d2_records_world_rep_negative_without_capability_inflation():
    data = current()
    d2 = next(row for row in data["directives"] if row["id"] == "D2")
    assert d2["status"] == "implemented_measured_synthetic"
    assert "audit/world_rep_v1.json" in d2["artifacts"]
    assert "synthetic negative" in d2["evidence"]
    assert "did not show" in d2["unresolved"]
    assert data["global_verdict"][
        "real_world_entrepreneurial_competence_demonstrated"] is False


def test_d3_and_d11_bind_bounded_results_without_overclaiming():
    data = current()
    rows = {row["id"]: row for row in data["directives"]}
    d3, d11 = rows["D3"], rows["D11"]
    assert "audit/decision_envelope_v1.json" in d3["artifacts"]
    assert "four decision producers" in d3["evidence"]
    assert "not every decision-producing module" in d3["unresolved"]
    assert "audit/marketplace_brain_failure_drill_v1.json" in \
        d11["artifacts"]
    assert "five implemented local read surfaces" in d11["evidence"]
    assert "six absent production surfaces" in d11["required_validation"]
    assert data["global_verdict"]["real_transactions"] == 0


def test_d7_order_gate_and_d8_storage_limits_are_current():
    data = current()
    rows = {row["id"]: row for row in data["directives"]}
    d7, d8 = rows["D7"], rows["D8"]
    assert d7["status"] == "implemented_tested"
    assert "evaluation/outcome_order_e2e_v2" in d7["artifacts"]
    assert "13/13 synthetic safety cases" in d7["evidence"]
    assert "No real customer" in d7["unresolved"]
    assert "no universal atomic store exists" in d8["evidence"]
    assert "no cross-store atomic transaction" in d8["unresolved"]
    assert data["global_verdict"]["real_transactions"] == 0


def test_d8_binds_structural_store_audit_without_atomicity_claim():
    data = current()
    d8 = next(row for row in data["directives"] if row["id"] == "D8")
    assert "ops/store_consistency.py" in d8["artifacts"]
    assert "structural only" in d8["evidence"]
    assert "no cross-store atomic transaction" in d8["unresolved"]
    assert "crash recovery" in d8["required_validation"]
    assert "migration/rollback" in d8["required_validation"]


def test_current_evidence_bindings_fail_closed_on_stale_narrative():
    data = current()
    rows = {row["id"]: row for row in data["directives"]}
    rows["D2"]["status"] = "spec_covered_partial_measurement"
    rows["D7"]["artifacts"].remove("evaluation/outcome_order_e2e_v2")
    rows["D8"]["evidence"] = \
        "single authoritative state via kernel+ledgers [REPO]."
    rows["D8"]["artifacts"].remove("ops/store_consistency.py")
    rows["D11"]["required_validation"] = "first transaction"

    result = validate_audit(data)

    for fragment in (
            "D2 current status", "D7 current evidence artifact",
            "D8 current evidence artifact",
            "D8 evidence must retain", "D8 evidence contains stale claim",
            "D11 required_validation must retain"):
        assert any(fragment in error for error in result["errors"]), fragment
