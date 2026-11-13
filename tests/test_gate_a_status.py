"""Read-only, fail-closed tests for gate-a-status-v1."""

from copy import deepcopy
import json

from scripts import gate_a_status as status


def current():
    return json.loads(status.DEFAULT.read_text(encoding="utf-8"))


def test_current_status_has_exact_seven_control_matrix():
    result = status.derive_status(current())
    assert result["valid"], result["errors"]
    assert result["control_count"] == 7
    assert [row["control_name"] for row in result["control_matrix"]] == [
        row["control_name"] for row in status.EXPECTED_CONTROLS]
    assert all(result["source_integrity"].values())


def test_current_counts_separate_blockers_from_review_candidates():
    result = status.derive_status(current())
    assert result["satisfied_control_count"] == 0
    assert result["blocked_control_count"] == 5
    assert result["awaiting_review_control_count"] == 2
    assert result["readiness_records_created"] == 0
    assert result["overall_status"] == "blocked_before_kernel_review"


def test_status_grants_no_authority_or_consent_and_spends_zero():
    result = status.derive_status(current())
    for field in status.FALSE_FIELDS:
        assert result[field] is False
    assert result["owner_consent_count"] == 0
    assert result["new_spending"] == "0"


def test_mapping_omission_reorder_and_protocol_change_fail():
    for mutation in ("omit", "reorder", "protocol"):
        data = current()
        if mutation == "omit":
            data["controls"].pop()
        elif mutation == "reorder":
            data["controls"].reverse()
        else:
            data["source_contracts"]["technical_evidence"][
                "protocol_id"] = "different-v1"
        result = status.derive_status(data)
        assert result["valid"] is False
        assert result["overall_status"] == "source_or_contract_integrity_failure"


def test_upstream_invalidity_propagates_without_opening_authority():
    technical = json.loads(status.TECHNICAL_DEFAULT.read_text(encoding="utf-8"))
    technical["scope"] = "real_world_proof"
    result = status.derive_status(current(), technical=technical)
    assert result["valid"] is False
    assert result["source_integrity"]["technical_evidence"] is False
    assert result["gate_a_passed"] is False
    assert result["external_actions_authorized"] is False


def test_status_command_exits_nonzero_while_integrity_is_valid(capsys):
    assert status.main(["status"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["valid"] is True
    assert output["gate_a_passed"] is False


def test_render_lists_controls_without_copying_participant_values():
    participant = json.loads(
        status.PARTICIPANT_DEFAULT.read_text(encoding="utf-8"))
    participant["operator"]["operator_alias"] = "PRIVATE-SENTINEL-VALUE"
    result = status.derive_status(current(), participant=participant)
    rendered = status.render_status(result)
    assert all(row["control_name"] in rendered
               for row in status.EXPECTED_CONTROLS)
    assert "PRIVATE-SENTINEL-VALUE" not in rendered
    assert "grants no consent" in rendered
    assert "Gate A passed: **false**" in rendered
