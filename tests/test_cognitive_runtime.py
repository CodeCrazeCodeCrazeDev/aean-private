"""UCR-1 integration tests over synthetic in-memory fixtures.

These tests demonstrate component wiring and failure contracts only. They do
not establish entrepreneurial intelligence, neural contribution, or real-world
customer competence.
"""
import json
from datetime import date

import pytest

from aean.memory import VentureWorkspace
from ops.cognitive_runtime import STAGES, UnifiedCognitiveRuntime, validate_cycle_spec
from ops.kernel import Operator
from ops.ledger_read import parse_events, verify_chain
from ops.tool_registry import TrustedToolRegistry


def _op(tmp_path):
    op = Operator(str(tmp_path / "ucr.sqlite"))
    vid = op.create_venture("UCR Synthetic")
    op.grant(vid, "tool:synthetic_measure", 1, "operator")
    return op, vid


def _registry(op):
    reg = TrustedToolRegistry(op)

    def measure(args):
        return {"cost": 0.0, "metric_value": args["value"],
                "synthetic": True}

    reg.register("synthetic_measure", measure,
                 irreversible=False, requires_idempotency=True,
                 max_cost=0.0)
    return reg


def _spec():
    today = date.today().isoformat()
    base = {
        "venture_id": "ucr-demo",
        "business_type": "b2b_software",
        "objective": "Decide whether a narrowly scoped follow-up experiment is worthwhile",
        "evidence": {
            "claim": "Two synthetic interviews mention slow follow-up as a pain",
            "source_id": "synthetic-fixture-001",
            "observed_at": today,
            "known_at": today,
            "basis": "simulated",
            "fields": {"demo": {"value": 0.30, "basis": "simulated", "known_at": today, "source_id": "synthetic-fixture-001"}},
        },
        "hypothesis": "Faster follow-up increases the demo conversion metric",
        "metric": "demo",
        "predicted_value": 0.42,
        "cost_cap": 0.20,
        "stop_rule": "stop after one synthetic observation or cost cap breach",
        "alternatives": ["the effect is measurement noise",
                         "the pain is real but follow-up is not the bottleneck"],
        "what_would_change": "demo below 0.20 after the experiment",
        "failure_modes": ["synthetic fixture is not a real customer sample"],
        "permissions_needed": [],
        "candidates": [
            {"kind": "act", "action": "measure_demo", "goal_progress": 0.6,
             "info_gain": 0.1, "option_value": 0.1, "learning_value": 0.2,
             "cost": 0.1, "risk": 0.1, "irreversibility": 0.0,
             "predictions": ["demo near 0.42"], "budget": 0.2, "rollback": "local only"},
            {"kind": "investigate", "action": "inspect_evidence", "goal_progress": 0.2,
             "info_gain": 0.3, "option_value": 0.0, "learning_value": 0.2,
             "cost": 0.1, "risk": 0.1, "irreversibility": 0.0,
             "predictions": ["evidence is consistent"], "budget": 0.2,
             "rollback": "local only"},
            {"kind": "wait", "action": "defer", "goal_progress": 0.0,
             "info_gain": 0.0, "option_value": 0.0, "learning_value": 0.0,
             "cost": 0.0, "risk": 0.0, "irreversibility": 0.0,
             "predictions": ["no new information"], "budget": 0.2,
             "rollback": "not applicable"},
        ],
        "operator_review": {"reviewer": "operator-test", "approve": True,
                            "approved_budget": 0.20},
        "measurement": {"tool": "synthetic_measure", "value": 0.43,
                        "source_id": "synthetic-measurement-001",
                        "observed_at": today, "known_at": today},
        "mode": "synthetic_local",
    }
    return base


def _runtime(tmp_path):
    op, vid = _op(tmp_path)
    reg = _registry(op)
    rt = UnifiedCognitiveRuntime(op, str(tmp_path / "ucr-demo.jsonl"), vid, reg)
    return op, vid, rt


def test_ucr_complete_synthetic_lifecycle_is_receipted_and_bounded(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    out = rt.run(_spec())

    assert out["protocol"] == "ucr-1"
    assert out["status"] == "synthetic_cycle_complete"
    assert out["replay_valid"] is True
    assert out["external_actions"] == 0
    assert out["action_authorized"] is False
    assert out["changes_default_policy"] is False
    assert out["real_world_outcome"] is False
    assert out["synthetic_fixture"] is True
    assert [r["stage"] for r in out["receipts"]] == list(STAGES)

    stages = out["stages"]
    assert stages["ground"]["report_status"] == "committed"
    assert stages["understand"]["contract_id"]
    assert stages["evaluate"]["choice"]["action"] == "measure_demo"
    baseline_cards = stages["evaluate"]["deterministic_baseline"]["cards"]
    assert any(c["kind"] == "review_experiment" for c in baseline_cards)
    assert stages["evaluate"]["baseline_controls_execution"] is False
    assert stages["authorize"]["operator_approved"] is True
    assert stages["execute"]["metric_value"] == pytest.approx(0.43)
    assert stages["observe_outcomes"]["prediction_error"] == pytest.approx(0.01)
    assert stages["learn"]["hypothesis_posterior"] is not None
    assert stages["learn"]["simulated_evidence_not_real_world"] is True
    assert stages["improve_or_terminate"]["automatic_promotion"] is False

    # Every workspace lifecycle record exists exactly once and is synthetic/local.
    with open(tmp_path / "ucr-demo.jsonl", encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    for kind in ("evidence", "proposal", "review", "result"):
        assert sum(1 for e in events if e.get("kind") == kind) == 1
    chain = verify_chain(parse_events(str(tmp_path / "ucr-demo.jsonl")))
    assert chain["ok"] is True
    assert chain["checked"] == len(events)
    evidence = next(e for e in events if e.get("kind") == "evidence")
    proposal = next(e for e in events if e.get("kind") == "proposal")
    result = next(e for e in events if e.get("kind") == "result")
    assert evidence["basis"] == "simulated"
    assert evidence["fields"]["demo"]["basis"] == "simulated"
    assert result["basis"] == "simulated"
    assert proposal["provenance"]["run_id"] == out["run_id"]
    assert proposal["provenance"]["synthetic_fixture"] is True
    assert op.verify_event_chain()["ok"] is True

    replay = rt.replay(out["run_id"])
    assert replay["valid"] is True
    assert replay["checked"] == len(STAGES)
    assert replay["stages"]["observe_outcomes"]["realized"] == pytest.approx(0.43)


def test_ucr_resume_is_idempotent_across_simulated_crash(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    first = rt.run(spec)
    ws_path = tmp_path / "ucr-demo.jsonl"
    before_lines = ws_path.read_text(encoding="utf-8").splitlines()
    before_tool_receipts = op.db.execute("SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"]

    # Simulate a crash after execute: remove only volatile UCR receipts for the
    # unfinished suffix, while authoritative workspace/kernel records remain.
    for stage in ("execute", "observe_outcomes", "learn", "improve_or_terminate"):
        op.db.execute("DELETE FROM ucr_receipts WHERE run_id=? AND stage=?",
                      (first["run_id"], stage))
    op.db.commit()

    second = rt.run(spec)
    assert second["run_id"] == first["run_id"]
    assert second["status"] == first["status"]
    assert second["replay_valid"] is True
    after_lines = ws_path.read_text(encoding="utf-8").splitlines()
    assert len(after_lines) == len(before_lines)
    after_tool_receipts = op.db.execute("SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"]
    assert after_tool_receipts == before_tool_receipts


def test_ucr_spec_validation_fails_closed_before_mutating_workspace(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["candidates"][0].pop("cost")
    path = tmp_path / "ucr-demo.jsonl"
    with pytest.raises(ValueError, match="cost"):
        rt.run(spec)
    assert not path.exists()

    spec = _spec()
    spec["predicted_value"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        validate_cycle_spec(spec)

    spec = _spec()
    spec["evidence"]["basis"] = "observed"
    with pytest.raises(ValueError, match="simulated"):
        validate_cycle_spec(spec)


def test_ucr_receipt_chain_detects_tampering(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    out = rt.run(_spec())
    assert rt.replay(out["run_id"])["valid"] is True
    op.db.execute("UPDATE ucr_receipts SET output_json=? WHERE run_id=? AND stage='execute'",
                  ('{"metric_value":0.99}', out["run_id"]))
    op.db.commit()
    assert rt.replay(out["run_id"])["valid"] is False


def test_ucr_rejected_review_never_executes_and_terminates_bounded(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["operator_review"] = {"reviewer": "operator-test", "approve": False,
                               "approved_budget": 0.0}
    out = rt.run(spec)
    assert out["stages"]["execute"]["skipped"] is True
    assert out["stages"]["observe_outcomes"]["skipped"] is True
    assert out["stages"]["improve_or_terminate"]["terminal_status"] == "terminated_before_outcome"
    assert out["external_actions"] == 0
    assert op.db.execute("SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"] == 0


def test_ucr_advisory_mode_cannot_self_verify_evidence_or_execute(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["mode"] = "advisory_only"
    out = rt.run(spec)
    assert out["stages"]["ground"]["report_status"] == "draft"
    assert out["stages"]["challenge"]["proceed"] is False
    assert out["stages"]["authorize"]["operator_approved"] is False
    assert out["stages"]["execute"]["skipped"] is True
    assert out["external_actions"] == 0
    assert op.db.execute("SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"] == 0


def test_ucr_matches_existing_deterministic_venture_baseline(tmp_path):
    """Structural comparison, not an intelligence benchmark.

    The deterministic baseline is the pre-existing venture JSONL workflow
    (evidence -> proposal -> operator review -> dated result -> outcome
    review). UCR wraps the same deterministic records with research,
    forecasting, adversarial, authorization and learning components. On the
    same synthetic measurement the realized metric and prediction error must
    agree; any improvement claim would require a frozen held-out evaluation.
    """
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    ucr = rt.run(spec)

    baseline_path = tmp_path / "baseline.jsonl"
    ws = VentureWorkspace(str(baseline_path), spec["venture_id"] + "-baseline",
                          business_type=spec["business_type"])
    ev = spec["evidence"]
    evr = ws.add_evidence(ev["claim"], ev["source_id"], ev["observed_at"],
                          ev["known_at"], ev["basis"], fields=ev["fields"])
    prop = ws.draft_experiment(
        spec["hypothesis"], spec["metric"], spec["predicted_value"],
        spec["cost_cap"], spec["stop_rule"], spec["alternatives"], [evr["id"]],
        what_would_change=spec["what_would_change"],
        failure_modes=spec["failure_modes"],
        permissions_needed=spec["permissions_needed"],
        allow_simulated_evidence=True)
    rev = spec["operator_review"]
    ws.review_experiment(prop["id"], rev["reviewer"], rev["approve"],
                         rev["approved_budget"])
    meas = spec["measurement"]
    result = ws.record_result(prop["id"], meas["value"], meas["source_id"],
                              meas["observed_at"], meas["known_at"],
                              basis="simulated")
    baseline_error = round(result["metric_value"] - spec["predicted_value"], 6)

    assert baseline_error == ucr["stages"]["observe_outcomes"]["prediction_error"]
    assert ws.outcome_review()["calibration"]["closed"] == 1
    assert ucr["external_actions"] == 0
    assert ucr["action_authorized"] is False
    assert len(ucr["receipts"]) == len(STAGES)
    assert len(ucr["receipts"]) > 5  # integrated trace exceeds thin baseline


def test_ucr_changed_spec_cannot_inherit_prior_review(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    first = rt.run(_spec())

    spec = _spec()
    spec["predicted_value"] = 0.50
    spec["measurement"]["value"] = 0.49
    spec["operator_review"] = {"reviewer": "operator-test",
                               "approve": False, "approved_budget": 0.0}
    second = rt.run(spec)

    assert second["run_id"] != first["run_id"]
    stages = second["stages"]
    assert stages["predict"]["proposal_id"] != \
        first["stages"]["predict"]["proposal_id"]
    assert stages["authorize"]["operator_approved"] is False
    assert stages["execute"]["skipped"] is True
    assert op.db.execute("SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"] == 1
    with open(tmp_path / "ucr-demo.jsonl", encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    proposals = [e for e in events if e.get("kind") == "proposal"]
    reviews = [e for e in events if e.get("kind") == "review"]
    results = [e for e in events if e.get("kind") == "result"]
    assert len(proposals) == len(reviews) == 2
    assert len(results) == 1
    assert proposals[1]["provenance"]["run_id"] == second["run_id"]
    assert reviews[1]["approved"] is False


def test_ucr_advisory_run_cannot_reuse_synthetic_committed_report(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    first = rt.run(_spec())

    spec = _spec()
    spec["mode"] = "advisory_only"
    second = rt.run(spec)

    assert second["run_id"] != first["run_id"]
    assert second["stages"]["ground"]["report_status"] == "draft"
    assert second["stages"]["authorize"]["operator_approved"] is False
    assert second["stages"]["execute"]["skipped"] is True


def test_ucr_tampered_receipt_prefix_blocks_resume_before_mutation(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    first = rt.run(spec)
    ledger = tmp_path / "ucr-demo.jsonl"
    before = ledger.read_text(encoding="utf-8")
    for stage in ("observe_outcomes", "learn", "improve_or_terminate"):
        op.db.execute("DELETE FROM ucr_receipts WHERE run_id=? AND stage=?",
                      (first["run_id"], stage))
    op.db.execute("UPDATE ucr_receipts SET output_json=? "
                  "WHERE run_id=? AND stage='execute'",
                  ('{"metric_value":0.99}', first["run_id"]))
    op.db.commit()
    receipt_count = op.db.execute(
        "SELECT COUNT(*) c FROM ucr_receipts WHERE run_id=?",
        (first["run_id"],)).fetchone()["c"]

    with pytest.raises(ValueError, match="receipt"):
        rt.run(spec)

    assert ledger.read_text(encoding="utf-8") == before
    assert op.db.execute(
        "SELECT COUNT(*) c FROM ucr_receipts WHERE run_id=?",
        (first["run_id"],)).fetchone()["c"] == receipt_count


def test_ucr_execute_requires_durable_review_not_receipt_claim(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    first = rt.run(spec)
    stages = first["stages"]

    forged = {
        "predict": {"proposal_id": stages["predict"]["proposal_id"]},
        "authorize": {"operator_approved": True,
                      "review_id": "forged-review",
                      "task_id": stages["authorize"]["task_id"]},
    }
    with pytest.raises(PermissionError, match="operator approval"):
        rt._stage_execute(spec, first["run_id"], forged)


def test_ucr_rejects_malformed_run_id(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["run_id"] = "../outside"
    with pytest.raises(ValueError, match="run_id"):
        rt.run(spec)


def test_workspace_defaults_keep_synthetic_and_counterfactual_labels_outside_facts(tmp_path):
    today = date.today().isoformat()
    path = tmp_path / "workspace-defaults.jsonl"
    ws = VentureWorkspace(str(path), "label-guard", business_type="b2b_software")
    simulated = ws.add_evidence(
        "synthetic-only pain claim", "sim-source", today, today,
        "simulated", fields={"demo": {"value": 0.2, "basis": "simulated",
                                      "known_at": today, "source_id": "sim-source"}})
    with pytest.raises(ValueError, match="simulated evidence"):
        ws.draft_experiment(
            "synthetic claim is enough", "demo", 0.4, 0.0, "stop",
            ["alternative"], [simulated["id"]], what_would_change="demo below 0.2",
            failure_modes=["synthetic only"], permissions_needed=[])

    empirical = ws.add_evidence(
        "operator-supplied pain claim", "operator-source", today, today,
        "reported_by_source", fields={"demo": {"value": 0.2, "basis": "reported_by_source",
                                                "known_at": today, "source_id": "operator-source"}})
    prop = ws.draft_experiment(
        "empirical claim is enough", "demo", 0.4, 0.0, "stop",
        ["alternative"], [empirical["id"]], what_would_change="demo below 0.2",
        failure_modes=["small sample"], permissions_needed=[])
    ws.review_experiment(prop["id"], "operator-test", True, 0.0)
    for bad_basis in ("counterfactual", "missing"):
        with pytest.raises(ValueError, match="result basis"):
            ws.record_result(prop["id"], 0.4, "measurement", today, today,
                             basis=bad_basis)


def _valid_experimental_design():
    return {
        "assignment_type": "randomized",
        "estimand": "intent-to-treat effect of assignment in the synthetic fixture",
        "analysis_population": "all synthetic fixture units present at assignment",
        "analysis_plan": "compare the preregistered metric by assignment",
        "randomization_unit": "synthetic account",
        "assignment_rule": "seeded fixture coin flip before measurement",
        "assignment_log_ref": "synthetic-assignment-log-001",
        "delivery_measurement": "record delivered and failed synthetic assignments",
        "attrition_policy": "zero-fill post-exit fixture outcomes and disclose exclusions",
        "negative_control": {
            "type": "dose_zero",
            "description": "zero-contact synthetic control group",
        },
    }


def test_ucr_experimental_design_is_validated_and_forwarded(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["experimental_design"] = _valid_experimental_design()
    out = rt.run(spec)

    with open(tmp_path / "ucr-demo.jsonl", encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    proposal = next(e for e in events if e.get("kind") == "proposal")
    assert proposal["experimental_design"] == spec["experimental_design"]
    assert out["external_actions"] == 0


def test_ucr_rejects_malformed_experimental_design_before_mutation(tmp_path):
    op, vid, rt = _runtime(tmp_path)
    spec = _spec()
    spec["experimental_design"] = _valid_experimental_design()
    spec["experimental_design"].pop("estimand")
    path = tmp_path / "ucr-demo.jsonl"
    with pytest.raises(ValueError, match="experimental_design"):
        validate_cycle_spec(spec)
    assert not path.exists()
