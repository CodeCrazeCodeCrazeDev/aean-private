"""Regression cases for advisory utility and venture scope."""

import pytest

from ops import Operator
from ops.agent_loop import AgentLoop


@pytest.fixture
def loops():
    op = Operator(":memory:")
    a = AgentLoop(op, op.create_venture("first"))
    b = AgentLoop(op, op.create_venture("second"))
    yield op, a, b
    op.db.close()


@pytest.mark.parametrize("candidate", [
    {"kind": "investigate", "info_gain": 1.0},
    {"kind": "act", "goal_progress": 1.0, "cost": 0.0},
    {"kind": "investigate", "info_gain": float("nan"), "cost": 0.0},
    {"kind": "investigate", "info_gain": float("inf"), "cost": 0.0},
    {"kind": "investigate", "info_gain": True, "cost": 0.0},
])
def test_invalid_candidate_abstains(loops, candidate):
    _, loop, _ = loops
    decision = loop.choose([candidate])
    assert decision["kind"] == "abstain"
    assert decision["rejected_candidates"] == 1


def test_prediction_ownership_and_missing_error(loops):
    op, first, second = loops
    pid = first.predict("demand", "expected", 0.7, "fixture")
    with pytest.raises(LookupError):
        second.observe_result(pid, "foreign")
    assert op.db.execute("SELECT realized FROM predictions WHERE id=?", (pid,)).fetchone()[0] is None
    first.observe_result(pid, "qualitative")
    assert first._uncertainty_penalty("demand") == 0.2
    first.observe_result(pid, "exact", realized_value=0.5, expected_value=0.5)
    assert first._uncertainty_penalty("demand") == 0.0


def test_episodic_memory_only_returns_venture_events(loops):
    op, first, second = loops
    op._log_only("fixture", "venture", first.vid, None, label="own")
    op._log_only("fixture", "venture", second.vid, None, label="foreign")
    events = first.memory()["episodic"]
    assert events
    assert all(e["entity"] == "venture" and e["entity_id"] == first.vid for e in events)
    assert any("own" in e["data"] for e in events)


def test_stage_changes_are_scoped_to_venture_and_agent(loops):
    op, first, second = loops
    action = first.begin_action("draft", "investigate", "owner")
    with pytest.raises(LookupError):
        second.stage_of(action)
    for loop, agent in ((second, "owner"), (first, "other")):
        with pytest.raises(LookupError):
            loop.advance(action, agent, expected_stage="intent", result="note")
    with pytest.raises(ValueError):
        first.advance(action, "owner", expected_stage="intent", result=" ")
    assert first.stage_of(action) == "intent"
    assert first.advance(action, "owner", expected_stage="intent", result="note") == "plan"
    events = [e for e in op.event_log() if e["kind"] == "agent_action_stage_advanced"]
    assert len(events) == 1
    assert events[0]["entity_id"] == action
    assert op.verify_event_chain()["ok"]


def test_stage_and_audit_commit_together(loops, monkeypatch):
    op, first, _ = loops
    action = first.begin_action("draft", "investigate", "owner")

    def unavailable(*args, **kwargs):
        raise RuntimeError("synthetic audit interruption")

    with monkeypatch.context() as patch:
        patch.setattr(op, "_append_event", unavailable)
        with pytest.raises(RuntimeError, match="synthetic audit interruption"):
            first.advance(action, "owner", expected_stage="intent", result="note")
    assert first.stage_of(action) == "intent"
    assert first.advance(action, "owner", expected_stage="intent", result="note") == "plan"


def test_stage_resume_rejects_replay_from_previous_connection(tmp_path):
    db = tmp_path / "kernel.sqlite"
    original = Operator(str(db))
    venture = original.create_venture("fixture")
    first = AgentLoop(original, venture)
    action = first.begin_action("draft", "investigate", "owner")
    first.advance(action, "owner", expected_stage="intent", result="note")
    original.db.close()

    restarted = Operator(str(db))
    try:
        second = AgentLoop(restarted, venture)
        assert second.stage_of(action) == "plan"
        with pytest.raises(RuntimeError, match="stage changed"):
            second.advance(action, "owner", expected_stage="intent", result="note")
        assert second.stage_of(action) == "plan"
        assert restarted.verify_event_chain()["ok"]
    finally:
        restarted.db.close()


@pytest.mark.parametrize("provider_result", [
    {"status": "unknown", "cost": 0.0},
    {"status": "completed", "dry_run": True, "cost": 0.0},
])
def test_limited_stage_rejects_non_completion_evidence(loops, provider_result):
    from ops.approvals import Approvals

    op, loop, _ = loops
    action = loop.begin_action("synthetic action", "act", "fixture")
    for stage in ("intent", "plan", "simulate", "verify"):
        loop.advance(action, "fixture", expected_stage=stage, result="note")
    approvals = Approvals(op)
    item = approvals.request(loop.vid, "email_send",
                             {"agent_action_stage_id": action}, "fixture")
    approvals.decide(item, True, decided_by="operator")
    approvals.execute(item, {"email_send": lambda payload, ctx: provider_result})
    with pytest.raises(PermissionError, match="lacks completed evidence"):
        loop.advance(action, "fixture", expected_stage="dry_run",
                     result="note", approval_id=item)
    assert loop.stage_of(action) == "dry_run"
