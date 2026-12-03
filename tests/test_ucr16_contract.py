"""Regression pin: the original 16-stage UCR contract stays operationalized."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_ucr16_results_qualified():
    data = json.loads((ROOT / "audit" / "ucr16_confirmation_results.json").read_text())
    assert data["qualified"] is True
    assert data["all_cases_passed"] is True
    assert data["cases_passed"] == 20
    assert all(data["acceptance"].values())
    cov = data["stage_operation_coverage"]
    assert cov["_all_evidenced"] is True
    assert len([k for k in cov if k != "_all_evidenced"]) == 16


def test_ucr16_runner_reruns_qualified(tmp_path):
    import scripts.ucr16_lifecycle_runner as runner
    cert = runner.run_original_contract()
    assert cert["qualified"] is True
    assert cert["cases_passed"] == 20
