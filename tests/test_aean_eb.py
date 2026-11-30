"""Executable checks for aean-eb-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.aean_eb import validate_contract


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/aean_eb_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_valid_and_honest():
    result = validate_contract(current())
    assert result["valid"], result["errors"]
    assert result["arm_count"] == 4
    assert result["simulated_suite_count"] == 5
    assert result["real_world_suite_count"] == 6
    assert result["arm_a_remains_operating_policy"] is True
    assert result["any_arm_real_world_entrepreneurial_competence"] is False
    assert result["external_actions_authorized"] is False
    assert result["new_spending_authorized"] is False
    assert result["scale_authorized"] is False


def test_arm_order_and_status_vocabulary_fail_closed():
    data = current()
    data["comparison_arms"] = list(reversed(data["comparison_arms"]))
    result = validate_contract(data)
    assert any("exactly arm_a..arm_d" in error for error in result["errors"])

    data = current()
    data["comparison_arms"][0]["current_status"] = "general_intelligence"
    result = validate_contract(data)
    assert any("unknown current_status" in error for error in result["errors"])

    data = current()
    data["comparison_arms"][1]["real_world_status"] = "qualified"
    result = validate_contract(data)
    assert any("real_world_status" in error for error in result["errors"])


def test_missing_paths_and_frozen_id_mismatch_fail(tmp_path):
    data = current()
    data["comparison_arms"][0]["implementations"] = ["ops/nope.py"]
    result = validate_contract(data)
    assert any("implementations path missing" in error
               for error in result["errors"])

    data = current()
    fixture = tmp_path / "synthetic-protocol.json"
    fixture.write_text(json.dumps({"protocol_id": "fixture-v1"}), encoding="utf-8")
    artifact = {"path": fixture.name, "frozen_id": "fixture-v1"}
    data["comparison_arms"][0]["measured_artifacts"] = [artifact]
    matching = validate_contract(data, root=tmp_path)
    assert not any(fixture.name in error for error in matching["errors"])

    artifact["frozen_id"] = "wrong-protocol-id"
    result = validate_contract(data, root=tmp_path)
    assert any(f"{fixture.name} frozen id mismatch" in error
               and "'fixture-v1'" in error for error in result["errors"])

    data = current()
    data["simulated_suites"][0]["artifact"] = {
        "path": "data/not_an_artifact.json"}
    result = validate_contract(data)
    assert any("artifact path missing" in error for error in result["errors"])


def test_protocol_requirements_and_threshold_are_enforced():
    data = current()
    for key in ("held_out_environments_and_cases",
                "predeclared_hypotheses_and_casesets",
                "dev_confirmation_split"):
        data["protocol_requirements"][key] = False
    data["protocol_requirements"]["economic_significance_threshold"] = \
        "any improvement counts"
    result = validate_contract(data)
    assert any("held_out_environments_and_cases" in error
               for error in result["errors"])
    assert any("predeclared_hypotheses_and_casesets" in error
               for error in result["errors"])
    assert any("dev_confirmation_split" in error for error in result["errors"])
    assert any("+0.15" in error for error in result["errors"])


def test_verdict_and_authority_claims_fail_closed():
    data = current()
    data["current_verdict"]["any_arm_real_world_entrepreneurial_competence"] \
        = True
    data["current_verdict"]["specialized_neural_candidate_promotable"] = True
    data["current_verdict"]["arm_a_remains_operating_policy"] = False
    data["authority"]["benchmark_pass_grants_authority"] = True
    data["authority"]["simulation_counts_as_real_outcome"] = True
    result = validate_contract(data)
    for fragment in ("any_arm_real_world_entrepreneurial_competence",
                     "specialized_neural_candidate_promotable",
                     "arm_a must remain", "benchmark_pass_grants_authority",
                     "simulation_counts_as_real_outcome"):
        assert any(fragment in error for error in result["errors"]), \
            fragment


def test_real_world_suites_need_evidence_tiers_and_evidence_labels():
    data = current()
    data["real_world_suites"][0].pop("evidence_tier")
    result = validate_contract(data)
    assert any("evidence_tier" in error for error in result["errors"])

    data = current()
    data["current_evidence"][0]["label"] = "PROVEN"
    result = validate_contract(data)
    assert any("current_evidence[0] malformed" in error
               for error in result["errors"])

    data = current()
    data["current_evidence"][1]["artifact"] = "docs/nope.md"
    result = validate_contract(data)
    assert any("artifact missing" in error for error in result["errors"])
