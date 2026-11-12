"""Executable checks for cognitive-architecture-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.cognitive_architecture import validate_architecture


ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "audit/cognitive_architecture_v1.json"


def current():
    return json.loads(ARCH.read_text(encoding="utf-8"))


def test_current_as_built_contract_is_valid_but_explicitly_incomplete():
    result = validate_architecture(current())
    assert result["valid"], result["errors"]
    assert result["component_count"] == 9
    assert result["interface_contract_count"] == 10
    assert result["integration_gap_count"] == 7
    assert result["all_cognitive_components_advisory"] is True
    assert result["kernel_independent"] is True
    assert result["real_domain_world_model_calibrated"] is False
    assert result["complete_cognitive_integration"] is False


def test_missing_component_or_flow_edge_fails():
    data = current()
    data["components"].pop()
    assert not validate_architecture(data)["valid"]
    data = current()
    data["edges"] = [edge for edge in data["edges"]
                     if not (edge["from"] == "planning_decision" and
                             edge["to"] == "experimentation")]
    result = validate_architecture(data)
    assert any("mandatory cognitive flow" in error for error in result["errors"])


def test_cognitive_component_cannot_self_grant_authority():
    data = current()
    data["components"][6]["execution_authority"] = "execute"
    result = validate_architecture(data)
    assert any("self-grants authority" in error for error in result["errors"])
    assert result["all_cognitive_components_advisory"] is False


def test_provenance_and_verification_must_remain_separate():
    data = current()
    data["evidence_contract"]["provenance_separate_from_verification"] = False
    result = validate_architecture(data)
    assert any("provenance_separate_from_verification" in error
               for error in result["errors"])
    data = current()
    data["evidence_contract"]["fields"].remove("verification_status")
    assert not validate_architecture(data)["valid"]


def test_missing_implementation_and_kernel_policy_mutation_fail():
    data = current()
    data["components"][0]["current_implementations"] = ["ops/no_such_module.py"]
    assert any("implementation paths missing" in error
               for error in validate_architecture(data)["errors"])
    data = current()
    data["kernel_boundary"]["learning_can_modify_policy_or_financial_permissions"] = True
    assert any("learning_can_modify" in error
               for error in validate_architecture(data)["errors"])
