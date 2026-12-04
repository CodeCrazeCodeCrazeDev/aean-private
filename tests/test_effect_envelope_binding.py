"""REL-03 mandatory acceptance tests — exact effect authorization.

Every tamper case must produce a PermissionError BEFORE the registry is
invoked, and the counting registry wrapper proves zero invocations. The
durable approval record is the sole authority: recomputing task or challenge
state consistently with a tampered effect cannot override it.
"""
import sys, os, copy, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from ops.cognitive_runtime import UnifiedCognitiveRuntime, synthetic_cycle_spec
from ops.kernel import Operator
from ops.tool_registry import TrustedToolRegistry

STAGES = ["observe", "ground", "understand", "predict",
          "generate_alternatives", "evaluate", "challenge", "authorize"]


class CountingRegistry:
    """Wraps TrustedToolRegistry and counts actual tool invocations."""
    def __init__(self, inner):
        self.inner = inner
        self.invocations = 0

    def execute(self, *args, **kwargs):
        self.invocations += 1
        return self.inner.execute(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def make_runtime(tmp_path):
    op = Operator(str(tmp_path / "ucr.sqlite"))
    vid = op.create_venture("UCR Envelope Test")
    op.grant(vid, "tool:synthetic_measure", 1, "operator")
    reg = TrustedToolRegistry(op)

    def measure(args):
        return {"cost": 0.0, "metric_value": args["value"], "synthetic": True}
    reg.register("synthetic_measure", measure,
                 irreversible=False, requires_idempotency=True)
    rt = UnifiedCognitiveRuntime(op, str(tmp_path / "ws.jsonl"), vid, reg)
    return rt, op, reg


def base_spec():
    return synthetic_cycle_spec()


def drive_to_authorized(rt, spec):
    """Run all pre-execution stages, returning (run_id, outputs)."""
    run_id = rt.run_id_for(spec)
    outputs = {}
    for stage in STAGES:
        outputs[stage] = getattr(rt, f"_stage_{stage}")(spec, run_id, outputs)
    assert outputs["challenge"]["proceed"] is True
    assert outputs["authorize"]["operator_approved"] is True
    return run_id, outputs


def attempt_execute(rt, spec, run_id, outputs):
    return rt._stage_execute(spec, run_id, outputs)


def tamper_case(tmp_path, mutate):
    """Build a fully authorized cycle, apply the mutation immediately before
    execution, and require fail-closed rejection with zero invocations."""
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    run_id, outputs = drive_to_authorized(rt, spec)
    before = counting.invocations
    mutate(spec, outputs, rt, run_id)
    with pytest.raises((PermissionError, ValueError)):
        attempt_execute(rt, spec, run_id, outputs)
    assert counting.invocations == before, \
        "rejected effect must produce zero registry invocations"


# ---------- positive control ----------

def test_valid_bound_approval_permits_exact_invocation(tmp_path):
    rt, op, reg = make_runtime(tmp_path)
    spec = base_spec()
    run_id, outputs = drive_to_authorized(rt, spec)
    out = attempt_execute(rt, spec, run_id, outputs)
    assert out["skipped"] is False
    assert out["effect_envelope_sha256"]
    # the digest in the execution output equals the durable approval binding
    from aean.memory import VentureWorkspace
    ws = rt._ws()
    review = next(e for e in ws.events if e["kind"] == "review")
    assert review["effect_envelope_sha256"] == out["effect_envelope_sha256"]
    # separate approved and executed identities, both preserved, same effect
    assert out["approved_effect_sha256"] == out["effect_envelope_sha256"]
    assert out["executed_request_hash"]
    assert out["executed_request_hash"] != out["approved_effect_sha256"]


# ---------- tamper cases: each must fail closed with zero invocations ----------

def test_changed_tool_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["measurement"]["tool"] = "synthetic_measure_evil"
    tamper_case(tmp_path, mutate)


def test_changed_normalized_argument_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["measurement"]["value"] = 0.99  # any normalized arg change
    tamper_case(tmp_path, mutate)


def test_changed_measurement_value_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["measurement"]["value"] = 0.0
    tamper_case(tmp_path, mutate)


def test_changed_metric_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["metric"] = "other_metric"
    tamper_case(tmp_path, mutate)


def test_changed_candidate_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        swapped = copy.deepcopy(outputs["evaluate"]["choice"])
        swapped["action"] = "different_action"
        outputs["evaluate"]["choice"] = swapped
    tamper_case(tmp_path, mutate)


def test_changed_venture_identity_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["venture_id"] = "other-venture"
    tamper_case(tmp_path, mutate)


def test_changed_run_identity_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        pass  # run identity enters via the run_id argument, changed below
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    run_id, outputs = drive_to_authorized(rt, spec)
    before = counting.invocations
    with pytest.raises((PermissionError, ValueError)):
        attempt_execute(rt, spec, "ucr-forged-run-id", outputs)
    assert counting.invocations == before


def test_changed_proposal_identity_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        outputs["predict"]["proposal_id"] = "forged-proposal-id"
    tamper_case(tmp_path, mutate)


def test_changed_budget_constraints_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        spec["cost_cap"] = 999.0
    tamper_case(tmp_path, mutate)


def test_recomputed_task_challenge_cannot_override_approval(tmp_path):
    """Even a fully self-consistent corruption — challenge output, evaluate
    choice AND task payload all rewritten to the attacker's candidate — must
    fail: the recomputed envelope differs from the durable approval binding."""
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    run_id, outputs = drive_to_authorized(rt, spec)
    attacker = copy.deepcopy(outputs["evaluate"]["choice"])
    attacker["action"] = "attacker_controlled"
    outputs["evaluate"]["choice"] = attacker
    outputs["challenge"]["candidate_sha256"] = "f" * 64
    outputs["challenge"]["selection_kind"] = "act"
    task_id = outputs["authorize"]["task_id"]
    row = op.db.execute("SELECT payload FROM tasks WHERE id=?",
                        (task_id,)).fetchone()
    forged = json.loads(row["payload"])
    forged["candidate_sha256"] = "f" * 64
    op.db.execute("UPDATE tasks SET payload=? WHERE id=?",
                  (json.dumps(forged), task_id))
    op.db.commit()
    before = counting.invocations
    with pytest.raises((PermissionError, ValueError)):
        attempt_execute(rt, spec, run_id, outputs)
    assert counting.invocations == before


def test_legacy_unbound_approval_cannot_authorize(tmp_path):
    """An approval record without an effect-envelope binding — the exact
    shape pre-fix code produced — must never acquire execution authority."""
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    run_id = rt.run_id_for(spec)
    outputs = {}
    for stage in STAGES[:-1]:  # stop before authorize
        outputs[stage] = getattr(rt, f"_stage_{stage}")(spec, run_id, outputs)
    assert outputs["challenge"]["proceed"] is True
    # legacy approval: valid hash-chained record, but no envelope binding —
    # written exactly the way pre-remediation code wrote it
    pid = outputs["predict"]["proposal_id"]
    rt._ws().review_experiment(pid, spec["operator_review"]["reviewer"],
                               spec["operator_review"]["approve"],
                               spec["operator_review"].get("approved_budget", 0.0))
    outputs["authorize"] = rt._stage_authorize(spec, run_id, outputs)
    assert outputs["authorize"]["operator_approved"] is True
    before = counting.invocations
    with pytest.raises((PermissionError, ValueError)):
        attempt_execute(rt, spec, run_id, outputs)
    assert counting.invocations == before
    # and the message must be the legacy-rejection boundary, not an accident
    try:
        attempt_execute(rt, spec, run_id, outputs)
    except (PermissionError, ValueError) as exc:
        assert "legacy unbound" in str(exc) or "envelope" in str(exc)


def test_changed_challenge_disposition_rejected(tmp_path):
    """The candidate-specific challenge disposition is a bound field."""
    def mutate(spec, outputs, rt, run_id):
        outputs["challenge"]["selected_adversarial"] = dict(
            outputs["challenge"].get("selected_adversarial") or {},
            survives=False)
    tamper_case(tmp_path, mutate)


def test_changed_candidate_kind_rejected(tmp_path):
    def mutate(spec, outputs, rt, run_id):
        outputs["challenge"]["selection_kind"] = "investigate"
    tamper_case(tmp_path, mutate)


def test_changed_execution_mode_rejected(tmp_path):
    """Mode is bound in the envelope; tampering must never produce an
    invocation — whether rejected or skipped upstream."""
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    run_id, outputs = drive_to_authorized(rt, spec)
    before = counting.invocations
    spec["mode"] = "real_world"  # any non-approved mode
    out = attempt_execute(rt, spec, run_id, outputs)
    assert out.get("skipped") is True
    assert counting.invocations == before


# ---------- replay, restart, lineage ----------

def test_replay_preserves_original_effect_identity(tmp_path):
    rt, op, reg = make_runtime(tmp_path)
    spec = base_spec()
    out1 = rt.run(spec)
    sha_first = out1["stages"]["execute"]["effect_envelope_sha256"]
    out2 = rt.run(spec)  # same spec, same run id — replay
    assert out2["stages"]["execute"]["effect_envelope_sha256"] == sha_first
    review = next(e for e in rt._ws().events if e["kind"] == "review")
    assert review["effect_envelope_sha256"] == sha_first


def test_restart_produces_no_duplicate_completed_effect(tmp_path):
    rt, op, reg = make_runtime(tmp_path)
    counting = CountingRegistry(reg)
    rt.registry = counting
    spec = base_spec()
    rt.run(spec)
    first_invocations = counting.invocations
    rt.run(spec)  # restart/replay
    receipts = [r for r in op.db.execute(
        "SELECT status FROM tool_receipts").fetchall()
        if r["status"] == "completed"]
    assert len(receipts) == 1, "exactly one completed effect may exist"
    # restart + replay must not cross the registry boundary again at all:
    # exactly one total invocation for the approved request
    assert counting.invocations - first_invocations == 0


def test_outcome_lineage_identifies_exact_effect(tmp_path):
    rt, op, reg = make_runtime(tmp_path)
    spec = base_spec()
    out = rt.run(spec)
    sha = out["stages"]["execute"]["effect_envelope_sha256"]
    result = next(e for e in rt._ws().events if e["kind"] == "result")
    assert result.get("effect_envelope_sha256") == sha,         "outcome record must identify the exact executed effect"
