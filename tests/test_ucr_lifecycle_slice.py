"""Synthetic UCR success-path composition through the existing entry points."""

from datetime import datetime, timezone

import pytest

from aean.memory import VentureWorkspace
from ops import Operator
from ops.agent_loop import AgentLoop
from ops.approvals import Approvals, payload_hash
from ops.decision_spine import build_context, run
from ops.decision_trace import attach_trace_id, resume_checkpoint
from ops.executive import ExecutiveCore
from ops.research import ResearchEngine


def compose_success_slice(root):
    """The fixture supplies orchestration and human decisions explicitly."""
    db = root / "kernel.sqlite"
    op = Operator(str(db))
    try:
        return _run_success_slice(op, root, db)
    finally:
        op.db.close()


def _run_success_slice(op, root, db):
    slug, metric = "synthetic-venture", "response_rate"
    vid = op.create_venture(slug)
    day = datetime.now(timezone.utc).date().isoformat()
    ws = VentureWorkspace(str(root / f"{slug}.jsonl"), slug, "synthetic service")
    executive = ExecutiveCore(op, vid)
    objective = executive.compile_goal("Observe a synthetic response rate",
                                       metrics=[metric])
    assert executive.goal(objective)["venture_id"] == vid

    baseline_record = ws.add_evidence(
        "Synthetic response measurement", "fixture", day, day, "observed",
        fields={metric: {"value": 0.4, "basis": "observed",
                         "known_at": day, "source_id": "fixture"}})
    research = ResearchEngine(op, vid)
    contract = research.open_contract(
        "Will the response rate stay stable?", "observe before expanding",
        falsifiers="rate below 0.3", stop_rule="one observation")
    hypothesis = research.add_hypothesis(contract, "Response rate stays stable")
    assert research.board(contract)[0]["id"] == hypothesis

    options = {"today": day, "private_dir": str(root / "absent")}
    context = build_context(str(root), slug, **options)
    assert context["ledger"].ok
    predicted = context["beliefs"][metric].persist
    assert predicted == 0.4
    proposal = ws.draft_experiment(
        "Rate stays stable", metric, predicted, 0, "observe once",
        ["wait"], [baseline_record["id"]], what_would_change="rate below 0.3",
        failure_modes=["no observation received"],
        permissions_needed=["operator_review"])
    trace_id = proposal["id"]
    ws.review_experiment(trace_id, "fixture-operator", True)

    payload = attach_trace_id({"fixture": True}, trace_id)
    candidates = [
        {"kind": "act", "action": "email_send", "payload": payload,
         "goal_progress": 1.0, "cost": 0.0, "risk": 0.0,
         "irreversibility": 0.0, "predictions": [metric]},
        {"kind": "wait", "action": "wait"},
    ]
    state = {"candidates": candidates, "task": {"risk": 0.1}}
    decision = executive.tick(state)
    assert decision == executive.tick(state)
    assert decision["verdict"] == "email_send"
    assert decision["action_authorized"] is False
    challenge = next(row for row in decision["stages"]
                     if row["stage"] == "candidate_challenge")
    assert challenge["survives"]
    selected = challenge["candidate"]
    assert selected["payload"] == payload

    approvals = Approvals(op)
    item = approvals.request(vid, selected["action"], selected["payload"], "fixture")
    effects = []

    def simulated_provider(action_payload, _):
        assert action_payload == payload
        effects.append(payload_hash(action_payload))
        return {"status": "completed", "cost": 0.0, "fixture": True}

    registry = {"email_send": simulated_provider}
    with pytest.raises(PermissionError):
        approvals.decide(item, True, decided_by="fixture")
    with pytest.raises(PermissionError):
        approvals.execute(item, registry)
    assert not effects
    approvals.decide(item, True, decided_by="operator")
    executed = approvals.execute(item, registry)
    reread = approvals.execute(item, registry)
    assert reread["idempotent"] and reread["receipt_id"] == executed["receipt_id"]
    assert effects == [payload_hash(payload)]

    outcome = ws.record_result(trace_id, 0.8, "fixture", day, day)
    attributed = resume_checkpoint(root, db, slug, trace_id)
    assert attributed["state"] == "outcome_attributed"
    assert attributed["references"]["result"] == outcome["id"]
    assert attributed["references"]["receipt"] == executed["receipt_id"]
    assert attributed["prediction_error"] == 0.4
    assert attributed == resume_checkpoint(root, db, slug, trace_id)

    advisory = run(build_context(str(root), slug, kernel_db=str(db),
                                 attributed_proposal=trace_id, **options))
    assert advisory["executes"] is False and advisory["authorizes"] is False
    scenario = next(card["attributed_scenario"] for card in advisory["cards"]
                    if card["kind"] == "reopen_prediction_miss")
    assert scenario["result_id"] == outcome["id"]
    assert scenario["persist"] == 0.8
    feedback = attributed["belief_update"]
    assert feedback["before"]["persist"] == predicted
    assert feedback["after"]["persist"] == 0.8
    stop = AgentLoop(op, vid).meta_control({"goal_achieved": True})
    assert stop["decision"] == "stop"

    return {
        "scenario": "UCR-E2E-01",
        "classification": "operator-composed synthetic probe",
        "qualified_confirmation": False,
        "trace_id": trace_id,
        "prediction": predicted,
        "observed": 0.8,
        "prediction_error": attributed["prediction_error"],
        "simulated_effects": len(effects),
        "duplicate_simulated_effects": len(effects) - 1,
        "fixture_authorization_denials": 2,
        "scope": {
            "objective": "ExecutiveCore.compile_goal",
            "observation_and_evidence": "operator fixture -> VentureWorkspace.add_evidence",
            "state_and_forecast": "Decision Spine.build_context and persistence",
            "hypothesis": "operator fixture -> ResearchEngine.add_hypothesis",
            "candidate_generation": "fixture-supplied alternatives",
            "evaluation_challenge_and_decision": "ExecutiveCore.tick -> AgentLoop.choose",
            "authorization_execution_and_receipt": "operator fixture -> Approvals -> kernel mock",
            "outcome": "operator fixture -> VentureWorkspace.record_result",
            "attribution_and_learning_projection": "resume_checkpoint -> existing belief estimator",
            "termination": "fixture-stated goal achieved -> AgentLoop.meta_control",
        },
        "decision_replay_equal": True,
        "checkpoint_replay_equal": True,
        "process_interruptions_injected": 0,
        "policy_update_persisted": False,
        "termination": stop["decision"],
    }


def test_operator_composed_ucr_success_slice(tmp_path):
    receipt = compose_success_slice(tmp_path)
    assert not receipt["qualified_confirmation"]
    assert receipt["decision_replay_equal"] and receipt["checkpoint_replay_equal"]
    assert receipt["simulated_effects"] == 1
