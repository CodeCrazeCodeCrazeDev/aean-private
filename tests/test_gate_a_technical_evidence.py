"""Integrity gates for gate-a-technical-evidence-v1."""

from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace

from scripts import gate_a_technical_evidence as gate


def receipt():
    return gate.build_receipt(
        source_commit="39b5823", run_at="2026-11-13T00:00:00+03:00",
        duration_seconds=1.0, stdout_sha256="0" * 64)


def test_built_receipt_validates_but_grants_nothing():
    result = gate.validate_receipt(receipt())
    assert result["valid"], result["errors"]
    assert result["control_count"] == 2
    assert result["focused_test_count"] == 12
    assert result["frozen_suite_count"] == 2
    assert result["eligible_for_commercial_readiness_record"] is False
    assert result["legal_clearance"] is False
    assert result["pilot_execution_authorized"] is False


def test_frozen_current_receipt_validates():
    data = json.loads(gate.DEFAULT.read_text(encoding="utf-8"))
    result = gate.validate_receipt(data)
    assert result["valid"], result["errors"]
    assert data["source_commit"] == \
        "337f15d12e1e71f7253691405061d728625b6e71"
    assert data["test_run"]["passed_count"] == 12
    assert data["test_run"]["reserved_cases_opened"] is False


def test_source_hash_change_fails_closed():
    data = receipt()
    data["source_hashes"]["ops/outcome_orders.py"] = "0" * 64
    result = gate.validate_receipt(data)
    assert any("source hash mismatch: ops/outcome_orders.py" == error
               for error in result["errors"])


def test_control_coverage_and_test_nodes_are_exact():
    data = receipt()
    data["controls"].pop()
    data["test_run"]["nodes"].pop()
    result = gate.validate_receipt(data)
    assert any("two ordered technical controls" in error
               for error in result["errors"])
    assert "replay test nodes changed" in result["errors"]


def test_legal_review_and_authority_cannot_be_invented():
    data = receipt()
    data["review_status"] = "approved"
    data["professional_review_completed"] = True
    data["legal_clearance"] = True
    data["pilot_execution_authorized"] = True
    result = gate.validate_receipt(data)
    assert any("review_status" in error or "await" in error
               for error in result["errors"])
    assert any("professional_review_completed" in error
               for error in result["errors"])
    assert any("legal_clearance" in error for error in result["errors"])
    assert any("pilot_execution_authorized" in error
               for error in result["errors"])


def test_replay_uses_only_frozen_synthetic_test_nodes(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return SimpleNamespace(
            returncode=0, stdout="12 passed in 1.00s\n", stderr="")

    monkeypatch.setattr(gate.subprocess, "run", fake_run)
    result = gate.replay(receipt())
    assert result["valid"] is True
    assert result["reserved_cases_opened"] is False
    assert list(gate.REPLAY_TESTS) == captured["command"][3:15]
    assert "evaluation" not in " ".join(captured["command"])
    assert captured["kwargs"]["env"]["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"


def test_recorded_stdout_hash_is_a_digest_not_raw_output():
    data = receipt()
    output = b"12 passed in 1.00s\n"
    data["test_run"]["stdout_sha256"] = hashlib.sha256(output).hexdigest()
    assert gate.validate_receipt(data)["valid"] is True
