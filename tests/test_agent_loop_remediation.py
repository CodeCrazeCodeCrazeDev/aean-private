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
