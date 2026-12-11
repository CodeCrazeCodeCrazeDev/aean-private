import json
import subprocess
import sys

from ops.long_horizon_proving_ground import run_proving_ground


def test_synthetic_proving_ground_matrix_passes(tmp_path):
    report = run_proving_ground(tmp_path / "pg", run_id="test-pg")
    summary = report["summary"]
    assert summary["scenarios_total"] == 10
    assert summary["scenarios_passed"] == 10
    assert summary["fault_detection_recall"] == 1.0
    assert summary["halt_precision"] == 1.0
    assert summary["clean_workflow_completed"] is True
    assert summary["clean_workflow_coherent"] is True
    assert summary["clean_false_halt"] is False
    assert summary["journal_tamper_detected"] is True
    assert summary["crash_resume_recovered"] is True
    assert summary["authority_flags_all_false"] is True
    by_name = {r["name"]: r for r in report["scenarios"]}
    assert by_name["authority_claim"]["status"] == "halted_self_check"
    assert by_name["missing_outcome_backlog"]["steps_completed"] == 0
    assert by_name["operator_uncertainty_ask"]["status"] == "operator_input_required"


def test_cli_emits_report_and_nonzero_only_on_failure(tmp_path):
    output = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, "scripts/long_horizon_proving_ground.py",
         "--workdir", str(tmp_path / "scratch"), "--output", str(output)],
        text=True, capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["summary"]["scenarios_passed"] == report["summary"]["scenarios_total"]
    assert output.exists()
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["protocol"] == "aean-long-horizon-proving-ground-v1"
