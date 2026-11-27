"""Full-system architecture contract stays honest and drift-checked."""
from __future__ import annotations

import copy
import hashlib

from ops.architecture_registry import (
    EXPECTED_GAP_STATUS,
    PLANE_IDS,
    PROTOCOL,
    load_architecture,
    validate_architecture,
)
from scripts.full_system_architecture import main as cli_main


def _data():
    return load_architecture()


def test_real_repository_architecture_contract_is_valid():
    result = validate_architecture(_data())

    assert result["valid"], result["errors"]
    assert result["protocol_id"] == PROTOCOL
    assert result["plane_count"] == len(PLANE_IDS)
    assert result["flow_count"] == 7
    assert result["integration_gap_count"] == 24
    assert result["cross_cutting_control_count"] == 10
    assert result["external_actions_authorized"] is False
    assert result["production_qualified"] is False
    assert result["real_world_competence_demonstrated"] is False
    assert result["mutates"] is False
    assert result["authorizes"] is False


def test_gap_register_is_complete_and_honestly_statused():
    rows = _data()["integration_gap_register"]

    assert tuple(row["id"] for row in rows) == tuple(EXPECTED_GAP_STATUS)
    assert {row["id"] for row in rows if row["status"] == "operator_blocked"} == {
        "CG-04", "CG-07", "EOS-06", "EOS-08", "MKT-08"
    }
    assert {row["id"] for row in rows if row["status"] == "read_only_projection_done"} == {
        "CG-02", "CG-03", "EOS-04", "MKT-06"
    }
    assert rows[0]["remaining_gap"]


def test_cognition_cannot_claim_execution_authority():
    data = copy.deepcopy(_data())
    plane = next(row for row in data["architecture_planes"]
                 if row["id"] == "cognitive_decision")
    plane["execution_authority"] = "kernel_gated"

    result = validate_architecture(data)

    assert not result["valid"]
    assert any("advisory plane cognitive_decision" in error
               for error in result["errors"])


def test_authority_invariants_fail_closed():
    data = copy.deepcopy(_data())
    data["authority_invariants"]["payment_execution_enabled"] = True
    data["authority_invariants"]["cognition_advisory_only"] = False

    result = validate_architecture(data)

    assert not result["valid"]
    assert any("payment_execution_enabled" in error for error in result["errors"])
    assert any("cognition_advisory_only" in error for error in result["errors"])


def test_missing_implementation_path_fails_closed():
    data = copy.deepcopy(_data())
    data["architecture_planes"][0]["implementation_paths"][0] = "ops/does_not_exist.py"

    result = validate_architecture(data)

    assert not result["valid"]
    assert any("missing path ops/does_not_exist.py" in error
               for error in result["errors"])


def test_readme_retired_qwen_reference_fails_closed():
    bad_readme = open("README.md", encoding="utf-8").read() + "\n`aean/qwen.py`\n"

    result = validate_architecture(
        _data(), text_overrides={"README.md": bad_readme})

    assert not result["valid"]
    assert any("README still contains retired reference" in error
               for error in result["errors"])


def test_missing_contract_index_row_fails_closed():
    index = open("docs/24_CONTRACT_INDEX.md", encoding="utf-8").read()
    index = index.replace("observation-adapter-v1", "removed-contract", 1)

    result = validate_architecture(
        _data(), text_overrides={"docs/24_CONTRACT_INDEX.md": index})

    assert not result["valid"]
    assert any("contract index missing architecture contract: observation-adapter-v1"
               in error for error in result["errors"])


def test_wrong_retirement_date_fails_closed():
    spec = open("docs/87_AEAN_MODEL_V1_SPEC.md", encoding="utf-8").read()
    spec = spec.replace("2026-11-26", "2026-11-27", 1)

    result = validate_architecture(
        _data(), text_overrides={"docs/87_AEAN_MODEL_V1_SPEC.md": spec})

    assert not result["valid"]
    assert any("incorrect 2026-11-27 date" in error
               for error in result["errors"])


def test_original_misdated_retirement_row_shape_fails_closed():
    """Regression for the exact original error: a PLAN_STATUS row
    recording the Qwen retirement as done 2026-11-27."""
    plan = open("docs/PLAN_STATUS.md", encoding="utf-8").read()
    plan += ("\n| Qwen program retired | **done 2026-11-27 "
             "(operator decision)** |\n")

    result = validate_architecture(
        _data(), text_overrides={"docs/PLAN_STATUS.md": plan})

    assert not result["valid"]
    assert any("incorrect 2026-11-27" in error
               for error in result["errors"])


def test_bare_calendar_date_in_session_log_does_not_fail():
    """2026-11-27 is a legitimate calendar date. Session headers and
    verdict rows that carry the date WITHOUT retirement context must
    not fail — a bare date ban would keep the verifier red all day
    and train agents to ignore red."""
    plan = open("docs/PLAN_STATUS.md", encoding="utf-8").read()
    plan += ("\n## Some session (2026-11-27, operator-directed)\n\n"
             "| item | **done — verdict rows dated 2026-11-27** |\n")

    result = validate_architecture(
        _data(), text_overrides={"docs/PLAN_STATUS.md": plan})

    assert result["valid"], result["errors"]


def test_simulation_flow_cannot_reach_external_execution():
    data = copy.deepcopy(_data())
    flow = next(row for row in data["flows"] if row["id"] == "simulation_decision")
    flow["steps"].append("external_execution")

    result = validate_architecture(data)

    assert not result["valid"]
    assert any("simulation flow must not execute externally" in error
               for error in result["errors"])


def test_validator_is_read_only_for_key_architecture_docs():
    paths = [
        "README.md",
        "docs/24_CONTRACT_INDEX.md",
        "docs/87_AEAN_MODEL_V1_SPEC.md",
        "docs/89_FULL_SYSTEM_ARCHITECTURE_V1.md",
        "audit/full_system_architecture_v1.json",
    ]
    before = {
        path: hashlib.sha256(open(path, "rb").read()).hexdigest()
        for path in paths
    }

    result = validate_architecture(_data())

    assert result["valid"], result["errors"]
    assert before == {
        path: hashlib.sha256(open(path, "rb").read()).hexdigest()
        for path in paths
    }


def test_cli_verify_is_green():
    assert cli_main(["verify"]) == 0
