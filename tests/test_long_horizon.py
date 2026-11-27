import json
import os

import pytest

from ops import AgentLoop, Operator
from ops.long_horizon import (HashChainJournal, HorizonConfig,
                              LongHorizonAgentRunner, verify_journal)


@pytest.fixture
def op():
    o = Operator(":memory:")
    o.vid = o.create_venture("long-horizon-test")
    o.register_agent("analyst-1", "worker")
    return o


def _loop(op):
    return AgentLoop(op, op.vid)


def _candidate(kind="investigate", **fields):
    base = {"kind": kind, "info_gain": 0.8, "cost": 0.1,
            "domain": "research"}
    base.update(fields)
    return base


def _cfg(tmp_path, **kw):
    kw.setdefault("journal_path", str(tmp_path / "horizon.jsonl"))
    return HorizonConfig(**kw)


def test_runner_completes_bounded_horizon_and_journal_verifies(op, tmp_path):
    report = LongHorizonAgentRunner(_cfg(tmp_path, max_steps=3)).run(
        _loop(op), candidates=[_candidate()], context={"uncertainty": 0.1})
    assert report["status"] == "completed"
    assert report["steps_completed"] == 3
    assert report["authority"]["external_actions_executed"] is False
    assert verify_journal(report["journal_path"])["valid"] is True
    events = HashChainJournal(report["journal_path"]).events
    steps = [e for e in events if e["kind"] == "step"]
    assert len(steps) == 3
    assert all(any(c["name"] == "authority_boundary" and c["ok"]
                   for c in e["checks"]) for e in steps)


def test_runner_stops_when_meta_control_requires_operator(op, tmp_path):
    report = LongHorizonAgentRunner(_cfg(tmp_path, max_steps=5)).run(
        _loop(op), candidates=[_candidate()], context={"uncertainty": 0.9})
    assert report["status"] == "operator_input_required"
    assert report["steps_completed"] == 1
    assert "uncertainty" in report["reason"]


def test_runner_halts_on_invalid_tick_schema(op, tmp_path):
    class BadLoop:
        def __init__(self, operator):
            self.op = operator
            self.vid = operator.vid

        def tick(self, candidates, context=None):
            return {"choice": {"kind": "teleport"}, "meta": {"decision": "continue"}}

    report = LongHorizonAgentRunner(_cfg(tmp_path)).run(BadLoop(op))
    assert report["status"] == "halted_self_check"
    assert any(c["name"] == "choice_schema" for c in report["halting_checks"])


def test_runner_treats_execution_claim_as_authority_boundary_failure(op, tmp_path):
    class ExecutingLoop:
        def __init__(self, operator):
            self.op = operator
            self.vid = operator.vid

        def tick(self, candidates, context=None):
            return {"choice": {"kind": "act"}, "meta": {"decision": "continue"},
                    "executed": True, "execution_receipt": {"id": "x"}}

    report = LongHorizonAgentRunner(_cfg(tmp_path)).run(ExecutingLoop(op))
    assert report["status"] == "halted_self_check"
    assert any(c["name"] == "authority_boundary"
               for c in report["halting_checks"])


def test_miscalibration_escalates_uncertainty_into_meta_ask(op, tmp_path):
    al = _loop(op)
    for i in range(3):
        pid = al.predict("sales", f"pred{i}", 0.9, "analyst-1")
        al.observe_result(pid, "real", realized_value=0.1,
                          expected_value=1.0)
    report = LongHorizonAgentRunner(_cfg(tmp_path, max_steps=4)).run(
        al, candidates=[_candidate("act", goal_progress=0.5, info_gain=0.0)],
        context={"uncertainty": 0.1})
    assert report["status"] == "operator_input_required"
    events = HashChainJournal(report["journal_path"]).events
    step = next(e for e in events if e["kind"] == "step")
    assert step["context"]["uncertainty"] == pytest.approx(0.8)
    assert any(c["name"] == "self_model_calibration" and not c["ok"]
               for c in step["checks"])


def test_repeated_miscalibration_becomes_critical_halt(op, tmp_path):
    al = _loop(op)
    for i in range(3):
        pid = al.predict("sales", f"pred{i}", 0.9, "analyst-1")
        al.observe_result(pid, "real", realized_value=0.1,
                          expected_value=1.0)

    # Keep the loop in continue state even though the runner escalates
    # uncertainty: the hard repeated-breach check must still fire.
    class ContinueLoop:
        def __init__(self, operator, wrapped):
            self.op = operator
            self.vid = operator.vid
            self.wrapped = wrapped

        def self_model(self, domain=None):
            return self.wrapped.self_model(domain)

        def tick(self, candidates, context=None):
            return {"choice": {"kind": "investigate"},
                    "meta": {"decision": "continue", "reason": "test"}}

    report = LongHorizonAgentRunner(_cfg(tmp_path, max_steps=4)).run(ContinueLoop(op, al))
    assert report["status"] == "halted_self_check"
    assert report["steps_completed"] == 1
    assert any(c["name"] == "self_model_calibration"
               for c in report["halting_checks"])


def test_unresolved_prediction_backlog_halts_before_tick(op, tmp_path):
    al = _loop(op)
    for i in range(9):
        al.predict("ops", f"open{i}", 0.5, "analyst-1")
    report = LongHorizonAgentRunner(
        _cfg(tmp_path, max_unresolved_predictions=8)).run(
        al, candidates=[_candidate()])
    assert report["status"] == "halted_self_check"
    assert report["steps_completed"] == 0
    assert any(c["name"] == "prediction_backlog"
               for c in report["halting_checks"])
    events = HashChainJournal(report["journal_path"]).events
    assert not any(e.get("tick_executed") for e in events if e["kind"] == "step")


def test_no_progress_budget_halts_repeated_abstention(op, tmp_path):
    report = LongHorizonAgentRunner(
        _cfg(tmp_path, max_steps=5, max_consecutive_no_progress=2)).run(
        _loop(op),
        candidates=[{"kind": "wait", "info_gain": 0.8, "cost": 0.1}],
        context={"uncertainty": 0.0})
    assert report["status"] == "halted_no_progress"
    assert report["steps_completed"] == 2


def test_stop_file_and_wall_clock_budgets_preempt_ticks(op, tmp_path):
    stop = tmp_path / "STOP"
    stop.write_text("halt", encoding="utf-8")
    report = LongHorizonAgentRunner(
        _cfg(tmp_path, stop_file=str(stop))).run(_loop(op), candidates=[_candidate()])
    assert report["status"] == "stopped_by_operator"
    assert report["steps_completed"] == 0

    report2 = LongHorizonAgentRunner(
        _cfg(tmp_path / "clock", max_wall_clock_s=0.0)).run(
        _loop(op), candidates=[_candidate()])
    assert report2["status"] == "budget_exceeded"
    assert report2["steps_completed"] == 0


def test_resume_after_crash_preserves_step_count_and_chain(op, tmp_path):
    journal = tmp_path / "resume.jsonl"
    run_id = "lh-test-resume"

    class Crash(BaseException):
        pass

    class FlakyLoop:
        def __init__(self, operator, fail_at=None):
            self.op = operator
            self.vid = operator.vid
            self.calls = 0
            self.fail_at = fail_at

        def tick(self, candidates, context=None):
            self.calls += 1
            if self.calls == self.fail_at:
                raise Crash()
            return {"choice": {"kind": "investigate"},
                    "meta": {"decision": "continue", "reason": "ok"}}

    cfg = HorizonConfig(max_steps=3, journal_path=str(journal), run_id=run_id)
    with pytest.raises(Crash):
        LongHorizonAgentRunner(cfg).run(FlakyLoop(op, fail_at=2))
    assert sum(1 for e in HashChainJournal(journal).events
               if e["kind"] == "step" and e.get("tick_executed")) == 1

    resumed = LongHorizonAgentRunner(
        HorizonConfig(max_steps=3, journal_path=str(journal), run_id=run_id,
                      resume=True)).run(FlakyLoop(op))
    assert resumed["status"] == "completed"
    assert resumed["steps_completed"] == 3
    assert resumed["steps_this_process"] == 2
    assert verify_journal(journal)["valid"] is True
    assert any(e["kind"] == "resume" for e in HashChainJournal(journal).events)


def test_closed_journal_cannot_be_reused(op, tmp_path):
    journal = tmp_path / "closed.jsonl"
    cfg = HorizonConfig(max_steps=1, journal_path=str(journal), run_id="closed")
    first = LongHorizonAgentRunner(cfg).run(_loop(op), candidates=[_candidate()])
    assert first["status"] == "completed"
    with pytest.raises(ValueError, match="already closed"):
        LongHorizonAgentRunner(
            HorizonConfig(max_steps=1, journal_path=str(journal), run_id="closed",
                          resume=True)).run(_loop(op), candidates=[_candidate()])


def test_tampered_journal_fails_closed(op, tmp_path):
    journal = tmp_path / "tamper.jsonl"
    cfg = HorizonConfig(max_steps=1, journal_path=str(journal), run_id="tamper")
    LongHorizonAgentRunner(cfg).run(_loop(op), candidates=[_candidate()])
    lines = journal.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[-2])          # final step, before run_end
    event["output"]["choice"]["kind"] = "act"
    lines[-2] = json.dumps(event, sort_keys=True, separators=(",", ":"))
    journal.write_text("\n".join(lines) + "\n", encoding="utf-8")

    verdict = verify_journal(journal)
    assert verdict["valid"] is False
    assert "hash mismatch" in verdict["error"]
    with pytest.raises(ValueError, match="journal corrupt"):
        HashChainJournal(journal)


def test_cli_runs_bounded_advisory_horizon(tmp_path):
    import subprocess
    import sys

    db = tmp_path / "kernel.sqlite"
    journal = tmp_path / "cli.jsonl"
    o = Operator(str(db))
    vid = o.create_venture("cli-venture")
    assert vid
    proc = subprocess.run(
        [sys.executable, "scripts/long_horizon_agent.py",
         "--venture", "cli-venture", "--db", str(db),
         "--steps", "2", "--journal", str(journal)],
        cwd=os.path.dirname(os.path.dirname(__file__)),
        text=True, capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["status"] == "completed"
    assert report["steps_completed"] == 2
    assert report["authority"]["external_actions_executed"] is False
    assert verify_journal(journal)["valid"] is True
