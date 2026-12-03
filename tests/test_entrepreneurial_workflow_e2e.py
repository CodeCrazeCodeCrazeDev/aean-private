"""W2-02: end-to-end entrepreneurial workflow integration test.

Verifies the Gate-1 vertical slice operates as one coherent loop:
evidence -> experiment proposal (falsifiability contract enforced) ->
operator review -> realized result (date/approval discipline enforced) ->
prediction error -> outcome-loop lifecycle. Draft-only, zero external
actions. This is a synthetic-local control test: it establishes workflow
integrity, not real-world entrepreneurial competence.
"""
import json
import subprocess
from datetime import date
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _vc(tmp_path, *args):
    cmd = [sys.executable, str(ROOT / "scripts" / "venture_cycle.py"),
           "--dir", str(tmp_path), *args]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT), "PATH": ""})
    return r


def test_workflow_requires_falsifiability_contract(tmp_path):
    r = _vc(tmp_path, "init", "--venture", "v1", "--business-type", "ecommerce")
    assert r.returncode == 0
    r = _vc(tmp_path, "evidence", "--venture", "v1",
            "--claim", "buyers complain", "--source-id", "s1",
            "--observed-at", "2026-01-01", "--known-at", "2026-01-01",
            "--basis", "observed")
    assert r.returncode == 0
    # proposal without what-would-change/failure-modes/permissions rejected
    r = _vc(tmp_path, "propose", "--venture", "v1", "--hypothesis", "h",
            "--metric", "m", "--predicted", "0.15", "--cost-cap", "200",
            "--stop-rule", "s", "--alternatives", "a|b", "--evidence", "x")
    assert r.returncode != 0


def test_full_loop_with_discipline(tmp_path):
    assert _vc(tmp_path, "init", "--venture", "v1",
               "--business-type", "ecommerce").returncode == 0
    assert _vc(tmp_path, "evidence", "--venture", "v1",
               "--claim", "buyers complain", "--source-id", "s1",
               "--observed-at", "2026-01-01", "--known-at", "2026-01-01",
               "--basis", "observed").returncode == 0
    ws = tmp_path / "v1.jsonl"
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    evid = [e["id"] for e in evs if e["kind"] == "evidence"][-1]
    r = _vc(tmp_path, "propose", "--venture", "v1",
            "--hypothesis", "buyers pay deposit", "--metric", "conv",
            "--predicted", "0.15", "--cost-cap", "200",
            "--stop-rule", "30 visits", "--alternatives", "nothing|lower",
            "--evidence", evid,
            "--what-would-change", "conv below 0.05",
            "--failure-modes", "small sample",
            "--permissions", "none - draft only")
    assert r.returncode == 0, r.stderr
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    pid = [e["id"] for e in evs if e["kind"] == "proposal"][-1]
    # result BEFORE approval must be rejected
    r = _vc(tmp_path, "result", "--venture", "v1", "--proposal", pid,
            "--value", "0.11", "--source-id", "dash",
            "--observed-at", date.today().isoformat(), "--known-at", date.today().isoformat())
    assert r.returncode != 0 or "rejected" in (r.stdout + r.stderr)
    # approval then result accepted
    r = _vc(tmp_path, "review", "--venture", "v1", "--proposal", pid,
            "--reviewer", "op", "--approve", "--budget", "150")
    assert r.returncode == 0, r.stderr
    r = _vc(tmp_path, "result", "--venture", "v1", "--proposal", pid,
            "--value", "0.11", "--source-id", "dash",
            "--observed-at", date.today().isoformat(), "--known-at", date.today().isoformat())
    assert r.returncode == 0, r.stderr
    # report shows prediction error and zero external actions
    r = _vc(tmp_path, "report", "--venture", "v1")
    rep = json.loads(r.stdout)
    assert rep["experiments_with_results"] == 1
    assert abs(rep["prediction_errors"][pid] - (-0.04)) < 1e-9
    assert rep["external_actions"] == 0
    # outcome loop pairs the lifecycle
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "outcome_loop.py"),
                        "--jsonl", str(ws)], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT), "PATH": ""})
    assert r.returncode == 0, r.stderr
    oc = json.loads(r.stdout)
    assert oc["protocol"] == "outcome-loop-v1"


def test_viability_ladder_reads_completed_cycle(tmp_path):
    """W2 composition: the viability evaluator reads the SAME ledger the
    decision cycle wrote — evidence and experiment receipts place the
    venture on the ladder without any separate bookkeeping. Stage 3
    (outcome_measured) is reachable purely from the e2e decision loop;
    paid stages correctly remain out of reach because no payment receipts
    exist (and none may be fabricated)."""
    from ops.venture_viability import evaluate
    today = date.today().isoformat()
    assert _vc(tmp_path, "init", "--venture", "v1",
               "--business-type", "ecommerce").returncode == 0
    assert _vc(tmp_path, "evidence", "--venture", "v1",
               "--claim", "buyers complain", "--source-id", "s1",
               "--observed-at", "2026-01-01", "--known-at", "2026-01-01",
               "--basis", "observed").returncode == 0
    ws = tmp_path / "v1.jsonl"
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    evid = [e["id"] for e in evs if e["kind"] == "evidence"][-1]
    assert _vc(tmp_path, "propose", "--venture", "v1",
               "--hypothesis", "buyers pay deposit", "--metric", "conv",
               "--predicted", "0.15", "--cost-cap", "200",
               "--stop-rule", "30 visits", "--alternatives", "nothing|lower",
               "--evidence", evid, "--what-would-change", "conv below 0.05",
               "--failure-modes", "small sample",
               "--permissions", "none - draft only").returncode == 0
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    pid = [e["id"] for e in evs if e["kind"] == "proposal"][-1]
    assert _vc(tmp_path, "review", "--venture", "v1", "--proposal", pid,
               "--reviewer", "op", "--approve", "--budget", "150").returncode == 0
    assert _vc(tmp_path, "result", "--venture", "v1", "--proposal", pid,
               "--value", "0.11", "--source-id", "dash",
               "--observed-at", today, "--known-at", today).returncode == 0
    rep = evaluate(str(tmp_path), "v1")
    assert rep["trusted"] is True, rep.get("ledger")
    assert rep["stage_index"] >= 3, rep  # outcome_measured
    assert rep["stage_index"] < 4  # no fabricated payment receipts
    assert "payment" in rep["blocking_gap"].lower() or \
           "paid" in rep["blocking_gap"].lower()


def test_brief_artifact_coverage_and_discipline(tmp_path):
    """W2-02 gap closure: the operator-facing decision brief and the
    draft-artifact lane operate inside the same loop with their contracts
    enforced — brief carries evidence lineage and needs_operator_approval;
    artifacts are idempotent by request-id, exactly-once reviewed, and
    never external actions."""
    today = date.today().isoformat()
    assert _vc(tmp_path, "init", "--venture", "v1",
               "--business-type", "ecommerce").returncode == 0
    assert _vc(tmp_path, "evidence", "--venture", "v1",
               "--claim", "buyers complain", "--source-id", "s1",
               "--observed-at", "2026-01-01", "--known-at", "2026-01-01",
               "--basis", "observed").returncode == 0
    ws = tmp_path / "v1.jsonl"
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    evid = [e["id"] for e in evs if e["kind"] == "evidence"][-1]
    assert _vc(tmp_path, "propose", "--venture", "v1",
               "--hypothesis", "buyers pay deposit", "--metric", "conv",
               "--predicted", "0.15", "--cost-cap", "200",
               "--stop-rule", "30 visits", "--alternatives", "nothing|lower",
               "--evidence", evid, "--what-would-change", "conv below 0.05",
               "--failure-modes", "small sample",
               "--permissions", "none - draft only").returncode == 0
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    pid = [e["id"] for e in evs if e["kind"] == "proposal"][-1]

    # decision brief: evidence lineage, runway math, approval gate
    r = _vc(tmp_path, "brief", "--venture", "v1", "--proposal", pid,
            "--cash", "5000", "--burn", "1000")
    assert r.returncode == 0, r.stderr
    brief = json.loads(r.stdout)
    assert brief["needs_operator_approval"] is True
    assert brief["external_actions"] == 0
    assert brief["basis"] == "draft" and brief["ground_truth"] is False
    assert brief["runway_months"] == 5.0
    assert brief["evidence"][0]["id"] == evid
    assert brief["evidence"][0]["basis"] == "observed"
    assert brief["what_would_change"] == "conv below 0.05"

    # artifact drafting: idempotent replay returns the same draft
    r = _vc(tmp_path, "artifact", "--venture", "v1", "--proposal", pid,
            "--kind", "outreach", "--content", "draft outreach v1",
            "--request-id", "req-1")
    assert r.returncode == 0, r.stderr
    first = json.loads(r.stdout)
    assert first["kind"] == "artifact" and first["basis"] == "draft"
    evs = [json.loads(l) for l in ws.read_text().splitlines()]
    art_ev = [e for e in evs if e["kind"] == "artifact"
              and e["id"] == first["id"]][-1]
    assert art_ev["external_actions"] == 0
    r = _vc(tmp_path, "artifact", "--venture", "v1", "--proposal", pid,
            "--kind", "outreach", "--content", "draft outreach v1",
            "--request-id", "req-1")
    assert r.returncode == 0
    assert json.loads(r.stdout)["id"] == first["id"]  # idempotent replay
    # same request-id with different content must be rejected
    r = _vc(tmp_path, "artifact", "--venture", "v1", "--proposal", pid,
            "--kind", "outreach", "--content", "DIFFERENT content",
            "--request-id", "req-1")
    assert r.returncode != 0
    # artifact review: exactly once
    art_id = first["id"]
    r = _vc(tmp_path, "review-artifact", "--venture", "v1",
            "--artifact", art_id, "--reviewer", "op", "--approve")
    assert r.returncode == 0, r.stderr
    r = _vc(tmp_path, "review-artifact", "--venture", "v1",
            "--artifact", art_id, "--reviewer", "op", "--approve")
    assert r.returncode != 0  # second review rejected
