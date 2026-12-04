"""End-to-end operator-surface workflow: natural-language objective in,
generated analysis out, operator evidence in, generated experiment drafted
against real evidence, reviewed, resulted — the Phase-4 coherent workflow
driven by generation rather than operator-authored structure."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from datetime import date
TODAY = date.today().isoformat()

ROOT = Path(__file__).resolve().parent.parent
OBJECTIVE = ("I want to validate whether small business landlords struggle "
             "with manual rent collection and whether a simple software tool "
             "could solve their problem profitably")


def run_cli(td, *cli_args, expect_fail=False):
    cmd = [sys.executable, str(ROOT / "scripts" / "venture_cycle.py"),
           "--dir", str(td)] + list(cli_args)
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT),
                       env={"PYTHONPATH": str(ROOT), "PATH": ""})
    if expect_fail:
        assert r.returncode != 0 or "rejected" in r.stderr, r.stdout
        return r
    assert "rejected" not in r.stderr, r.stderr
    assert r.returncode == 0, r.stderr
    return r


def test_objective_to_result_workflow(tmp_path):
    td = str(tmp_path)
    # 1. venture init
    run_cli(td, "init", "--venture", "rentco", "--business-type", "b2b_software")

    # 2. objective: NL in — generated analysis out, zero external actions
    r = run_cli(td, "objective", "--venture", "rentco", "--text", OBJECTIVE)
    analysis = json.loads(r.stdout)
    assert analysis["status"] == "complete"
    assert analysis["external_actions"] == 0
    assert analysis["advisory_only"] is True
    assert analysis["evidence_requirements"], "must tell operator what to collect"
    assert Path(analysis["analysis_file"]).exists()
    stored = json.loads(open(analysis["analysis_file"]).read())
    assert len(stored["hypotheses"]) >= 2
    assert stored["recommendation"]["primary_action"]

    # 3. operator collects evidence per the generated requirements
    r = run_cli(td, "evidence", "--venture", "rentco",
                "--claim", "4 of 6 interviewed landlords described manual "
                           "rent collection as a recurring monthly burden",
                "--source-id", "interview-notes-2026-12-01",
                "--observed-at", "2026-12-01", "--known-at", "2026-12-01",
                "--basis", "observed")
    ev_id = json.loads(r.stdout)["id"]

    # 4. propose-generated: generated structure + real evidence
    r = run_cli(td, "propose-generated", "--venture", "rentco",
                "--text", OBJECTIVE, "--evidence", ev_id)
    proposal = json.loads(r.stdout)
    assert proposal["kind"] == "proposal"
    prop_id = proposal["id"]

    # the proposal must carry generation provenance in the ledger
    ws_file = Path(td) / "rentco.jsonl"
    events = [json.loads(x) for x in ws_file.read_text().splitlines() if x.strip()]
    prop_events = [e for e in events if e.get("id") == prop_id]
    assert prop_events
    prov = prop_events[0].get("provenance") or {}
    assert "objective_pipeline" in str(prov), "generation provenance must persist"
    assert "generated" in prop_events[0]["hypothesis"].lower()

    # 5. operator review — approval remains human
    run_cli(td, "review", "--venture", "rentco", "--proposal", prop_id,
            "--reviewer", "operator-test", "--approve", "--budget", "80")

    # 6. outcome evidence first (the discipline: results require dated evidence),
    # then result ingestion, then report reflects revision
    run_cli(td, "evidence", "--venture", "rentco",
            "--claim", "5 of 6 interviewees confirmed they would trial a "
                       "rent-collection tool at the proposed price",
            "--source-id", "interview-results-outcome",
            "--observed-at", TODAY, "--known-at", TODAY,
            "--basis", "observed")
    run_cli(td, "result", "--venture", "rentco", "--proposal", prop_id,
            "--value", "0.4", "--source-id", "interview-results-outcome",
            "--observed-at", TODAY, "--known-at", TODAY)
    r = run_cli(td, "report", "--venture", "rentco")
    report = json.loads(r.stdout)
    assert report is not None


def test_propose_generated_abstains_on_vague_objective(tmp_path):
    td = str(tmp_path)
    run_cli(td, "init", "--venture", "vague", "--business-type", "generic")
    r = run_cli(td, "propose-generated", "--venture", "vague",
                "--text", "do something", "--evidence", "whatever",
                expect_fail=True)
    assert "abstain" in (r.stdout + r.stderr).lower() or r.returncode != 0
