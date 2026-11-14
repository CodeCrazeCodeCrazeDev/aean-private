"""Bounded marketplace Brain-outage drill honesty and replay checks."""

from copy import deepcopy
import json

from scripts import marketplace_brain_failure_drill as drill


def current():
    return json.loads(drill.DEFAULT.read_text(encoding="utf-8"))


def test_frozen_receipt_validates_bounded_surfaces_only():
    result = drill.validate_receipt(current())
    assert result["valid"], result["errors"]
    assert result["tested_surface_count"] == 5
    assert result["unqualified_surface_count"] == 6
    assert result["bounded_implemented_surfaces_passed"] is True
    assert result["production_brain_independence_demonstrated"] is False
    assert result["real_transaction_executed"] is False


def test_fresh_drill_injects_failure_and_preserves_reads():
    result = drill.run_drill()
    assert result["brain_failure_observed"] is True
    assert result["all_tested_surfaces_available"] is True
    assert result["all_tested_surfaces_unchanged"] is True
    assert result["marketplace_data_files_unchanged"] is True
    assert result["payment_executed"] is False
    assert result["external_actions_authorized"] is False


def test_unqualified_surfaces_cannot_be_dropped_or_promoted():
    data = current()
    data["drill"]["unqualified_required_surfaces"].pop()
    data["drill"]["production_brain_independence_demonstrated"] = True
    result = drill.validate_receipt(data)
    assert result["valid"] is False
    assert any("unqualified" in error for error in result["errors"])
    assert any("production_brain_independence" in error
               for error in result["errors"])


def test_failed_or_changed_surface_fails_closed():
    data = current()
    data["drill"]["all_tested_surfaces_unchanged"] = False
    data["drill"]["tested_surfaces"].reverse()
    result = drill.validate_receipt(data)
    assert result["valid"] is False
    assert any("tested surfaces changed" in error for error in result["errors"])
    assert any("all_tested_surfaces_unchanged" in error
               for error in result["errors"])


def test_source_hash_drift_fails_closed():
    data = deepcopy(current())
    first = next(iter(data["source_hashes"]))
    data["source_hashes"][first] = "0" * 64
    result = drill.validate_receipt(data)
    assert result["valid"] is False
    assert any("source hash drifted" in error for error in result["errors"])


def test_replay_matches_frozen_receipt(capsys):
    assert drill.main(["replay"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is True
    assert result["replay_match"] is True


def test_freeze_refuses_overwrite(tmp_path):
    out = tmp_path / "receipt.json"
    assert drill.main(["freeze", "--out", str(out)]) == 0
    assert drill.main(["freeze", "--out", str(out)]) == 1
