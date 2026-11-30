"""decision-trace-v1: end-to-end correlation across venture ledgers and
the kernel — explicit keys only, never inferred, read-only."""
import hashlib
import json
from pathlib import Path

import pytest

from ops.approvals import Approvals
from ops.decision_trace import (
    PROTOCOL, attach_trace_id, collect, render, trace_key,
    trace_id_for_proposal,
)
from ops.kernel import Operator


def _ledger(path, events):
    """Append events through the real workspace machinery."""
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(str(path), venture_id=path.stem,
                          business_type="b2b-service")
    return ws


@pytest.fixture
def world(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ledger = vdir / "acme.jsonl"
    ws = _ledger(ledger, None)

    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    vid = op.create_venture("acme")
    appr = Approvals(op)
    return {"ws": ws, "op": op, "appr": appr, "vid": vid,
            "vdir": vdir, "db": db,
            "provider": lambda payload, ctx: {
                "status": "completed", "cost": 0.0}}


def _today() -> str:
    from datetime import date
    return date.today().isoformat()


def _draft(ws):
    ev = ws.add_evidence("claim", source_id="s", observed_at=_today(),
                         known_at=_today(), basis="observed")
    return ws.draft_experiment(
        hypothesis="h", metric="m", predicted_value=0.5, cost_cap=10.0,
        stop_rule="s", alternatives=["wait"], evidence_ids=[ev["id"]],
        what_would_change="w", failure_modes=["f"],
        permissions_needed=["manual_operator_execution"])


def test_full_chain_reaches_receipt_and_outcome(world):
    prop = _draft(world["ws"])
    tid = trace_id_for_proposal(prop)
    payload = attach_trace_id({"to_alias": "c1"}, tid)
    iid = world["appr"].request(world["vid"], "email_send", payload,
                                "agent")
    world["appr"].decide(iid, True, decided_by="operator")
    world["appr"].execute(iid, {"email_send": world["provider"]})
    world["ws"].review_experiment(tid, reviewer="operator", approve=True)
    world["ws"].record_result(tid, 1.0, source_id="src",
                              observed_at=_today(), known_at=_today())

    report = collect(world["vdir"], world["db"])

    assert report["protocol"] == PROTOCOL
    assert report["mutates"] is False and report["authorizes"] is False
    trace = report["ventures"]["acme"]["traces"][0]
    assert trace["trace_id"] == tid
    for stage in ("proposal", "review", "approval_request",
                  "operator_decision", "execution", "receipt", "outcome"):
        assert trace["stages"][stage]["present"], stage
    assert trace["stages"]["approval_request"]["link"] == \
        "explicit_trace_key"
    assert trace["gaps"] == []
    assert report["kernel"]["linked"] == 1
    assert report["kernel"]["unlinked"] == 0
    assert report["kernel"]["orphan_approvals"] == []


def test_bare_proposal_reports_honest_gaps(world):
    _draft(world["ws"])
    report = collect(world["vdir"], world["db"])
    trace = report["ventures"]["acme"]["traces"][0]
    assert "no_review" in trace["gaps"]
    assert "no_approval_link" in trace["gaps"]
    assert "no_outcome" in trace["gaps"]
    assert trace["stages"]["approval_request"]["link"] == "none"


def test_unlinked_and_orphan_approvals_are_visible_not_joined(world):
    prop = _draft(world["ws"])
    tid = trace_id_for_proposal(prop)
    # approval with no key at all
    world["appr"].request(world["vid"], "email_send", {"x": 1}, "agent")
    # approval whose key names a proposal no ledger contains
    world["appr"].request(world["vid"], "email_send",
                          {"trace_id": "deadbeefdeadbeef"}, "agent")

    report = collect(world["vdir"], world["db"])

    trace = report["ventures"]["acme"]["traces"][0]
    assert trace["trace_id"] == tid
    assert not trace["stages"]["approval_request"]["present"]
    assert report["kernel"]["approvals_total"] == 2
    assert report["kernel"]["unlinked"] == 1
    assert report["kernel"]["orphan_approvals"] == [
        {"id": 2, "kind": "email_send", "trace_key": "deadbeefdeadbeef"}]
    assert report["kernel"]["linked"] == 0


def test_legacy_proposal_id_key_joins(world):
    prop = _draft(world["ws"])
    tid = trace_id_for_proposal(prop)
    world["appr"].request(world["vid"], "email_send",
                          {"proposal_id": tid}, "agent")
    report = collect(world["vdir"], world["db"])
    trace = report["ventures"]["acme"]["traces"][0]
    assert trace["stages"]["approval_request"]["present"]
    assert report["kernel"]["linked"] == 1


def test_ordering_violation_not_credited_as_outcome(world):
    prop = _draft(world["ws"])
    tid = trace_id_for_proposal(prop)
    # hand-append a result event dated before the proposal — bypassing
    # workspace guards to simulate a corrupted/manual ledger
    path = world["vdir"] / "acme.jsonl"
    prev = world["ws"].events[-1]
    event = {"kind": "result", "proposal_id": tid, "value": 1.0,
             "created_at": "2000-01-01T00:00:00+00:00",
             "known_at": "2000-01-01", "previous_hash": prev["hash"]}
    event["hash"] = hashlib.sha256(json.dumps(
        event, sort_keys=True).encode()).hexdigest()
    event["id"] = event["hash"][:16]
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, sort_keys=True) + "\n")

    report = collect(world["vdir"], world["db"])

    trace = report["ventures"]["acme"]["traces"][0]
    assert "ordering_violation" in trace["gaps"]
    assert not trace["stages"]["outcome"]["present"]
    assert report["gap_counts"]["ordering_violation"] == 1


def test_attach_trace_id_refuses_rebinding():
    payload = attach_trace_id({"a": 1}, "prop-1")
    assert payload["trace_id"] == "prop-1"
    assert {"a": 1, "trace_id": "prop-1"} == payload
    with pytest.raises(ValueError):
        attach_trace_id(payload, "prop-2")
    # idempotent re-attach of the same id is fine
    assert attach_trace_id(payload, "prop-1")["trace_id"] == "prop-1"
    with pytest.raises(ValueError):
        attach_trace_id({}, "")


def test_trace_key_explicit_only():
    assert trace_key({"trace_id": "x"}) == "x"
    assert trace_key({"proposal_id": "y"}) == "y"
    assert trace_key({"trace_id": "", "proposal_id": "y"}) == "y"
    assert trace_key({"subject": "hello"}) is None
    assert trace_key("not-a-dict") is None


def test_projection_is_byte_identical_read_only(world):
    prop = _draft(world["ws"])
    tid = trace_id_for_proposal(prop)
    payload = attach_trace_id({"to_alias": "c1"}, tid)
    world["appr"].request(world["vid"], "email_send", payload, "agent")

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    ledger_path = world["vdir"] / "acme.jsonl"
    before = (digest(ledger_path), digest(world["db"]))
    collect(world["vdir"], world["db"])
    after = (digest(ledger_path), digest(world["db"]))
    assert before == after


def test_missing_kernel_db_degrades_gracefully(world):
    _draft(world["ws"])
    report = collect(world["vdir"], world["vdir"] / "absent.sqlite")
    assert report["kernel"]["approvals_total"] == 0
    assert report["ventures"]["acme"]["proposals"] == 1


def test_render_lists_traces(world):
    prop = _draft(world["ws"])
    text = render(collect(world["vdir"], world["db"]))
    assert "acme" in text
    assert prop["id"][:12] in text
    assert "no_approval_link" in text


@pytest.mark.parametrize(("scenario", "expected"), [
    ("unknown_proposal", "proposal_missing"),
    ("missing_ledger", "ledger_unavailable_or_invalid"),
    ("invalid_chain", "ledger_unavailable_or_invalid"),
    ("missing_evidence", "evidence_missing"),
    ("draft", "awaiting_ledger_review"),
    ("rejected_review", "review_rejected"),
    ("corrected", "evidence_requires_review"),
    ("missing_kernel", "kernel_unavailable_or_invalid"),
    ("unknown_venture", "kernel_venture_unresolved"),
    ("no_request", "awaiting_approval_request"),
    ("pending", "awaiting_operator_decision"),
    ("rejected_approval", "approval_rejected"),
    ("expired", "approval_expired"),
    ("approved", "execution_requires_reconciliation"),
    ("failed", "execution_requires_reconciliation"),
    ("duplicate_request", "approval_requires_reconciliation"),
    ("wrong_venture", "awaiting_approval_request"),
    ("invalid_receipt", "execution_requires_reconciliation"),
    ("no_result", "awaiting_outcome"),
    ("result", "outcome_attributed"),
])
def test_resume_checkpoint_cases(world, scenario, expected):
    from ops.decision_trace import resume_checkpoint

    ws, op, approvals = world["ws"], world["op"], world["appr"]
    venture, db = "acme", world["db"]
    proposal = _draft(ws)
    tid = proposal["id"]
    if scenario == "missing_evidence":
        draft = {key: value for key, value in proposal.items()
                 if key not in ("id", "hash", "previous_hash", "kind", "created_at")}
        tid = ws._append("proposal", **{**draft, "evidence_ids": []})["id"]
    if scenario == "unknown_proposal":
        tid = "missing"
    if scenario == "missing_ledger":
        venture = "absent"
    if scenario == "invalid_chain":
        with open(ws.path, "a") as file:
            file.write("{\n")
    if scenario not in {"missing_evidence", "unknown_proposal",
                        "missing_ledger", "invalid_chain", "draft"}:
        ws.review_experiment(tid, "operator", scenario != "rejected_review")
    if scenario == "corrected":
        ws._append("correction", evidence_id=proposal["evidence_ids"][0])
    if scenario == "missing_kernel":
        db = db.with_name("missing.sqlite")
    if scenario == "unknown_venture":
        op.db.execute("UPDATE ventures SET name='other' WHERE id=?", (world["vid"],))
        op.db.commit()

    if scenario in {"pending", "rejected_approval", "expired", "approved",
                    "failed", "duplicate_request", "wrong_venture",
                    "invalid_receipt", "no_result", "result"}:
        vid = world["vid"]
        if scenario == "wrong_venture":
            vid = op.create_venture("other")
        payload = attach_trace_id({"fixture": 1}, tid)
        request = approvals.request(vid, "email_send", payload, "agent")
        if scenario == "duplicate_request":
            approvals.request(vid, "email_send",
                              attach_trace_id({"fixture": 2}, tid), "agent")
        if scenario == "expired":
            approvals._expire(request)
        if scenario in {"rejected_approval", "approved", "failed",
                        "invalid_receipt", "no_result", "result"}:
            approvals.decide(request, scenario != "rejected_approval",
                             decided_by="operator")
        if scenario in {"failed", "invalid_receipt", "no_result", "result"}:
            provider = world["provider"]
            if scenario == "failed":
                provider = lambda payload, context: {"status": "failed", "cost": 0.0}
            approvals.execute(request, {"email_send": provider})
        if scenario == "invalid_receipt":
            op.db.execute("UPDATE tool_receipts SET status='interrupted'")
            op.db.commit()
        if scenario == "result":
            ws.record_result(tid, 1.0, "fixture", _today(), _today())

    ledger_contents = Path(ws.path).read_bytes()
    approvals_before = op.db.execute("SELECT * FROM pending_items ORDER BY id").fetchall()
    receipts_before = op.db.execute("SELECT * FROM tool_receipts ORDER BY id").fetchall()
    first = resume_checkpoint(world["vdir"], db, venture, tid)
    assert first["state"] == expected
    assert first == resume_checkpoint(world["vdir"], db, venture, tid)
    assert first["mutates"] is False and first["authorizes"] is False
    assert Path(ws.path).read_bytes() == ledger_contents
    assert op.db.execute("SELECT * FROM pending_items ORDER BY id").fetchall() == approvals_before
    assert op.db.execute("SELECT * FROM tool_receipts ORDER BY id").fetchall() == receipts_before
    if scenario == "wrong_venture":
        assert "approval" not in first["references"]
    if scenario == "result":
        assert first["prediction_error"] == 0.5
        update = first["belief_update"]
        assert update["before"] is None
        assert update["after"]["n"] == 1
        assert update["after"]["persist"] == 1.0


def test_resume_checkpoint_process_restart(world):
    import subprocess
    import sys

    ws, op, approvals = world["ws"], world["op"], world["appr"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    command = [sys.executable, "scripts/decision_trace.py",
               "--ventures-dir", str(world["vdir"]), "--db", str(world["db"]),
               "--venture", "acme", "--resume-proposal", tid]

    def read_after_restart():
        return json.loads(subprocess.check_output(command, text=True))

    before = read_after_restart()
    assert before == read_after_restart()
    assert before["state"] == "execution_requires_reconciliation"
    assert before["execution_attempts"] == []
    approvals.execute(request, {"email_send": world["provider"]})
    after = read_after_restart()
    assert after == read_after_restart()
    assert after["state"] == "awaiting_outcome"
    op.db.close()


def test_resume_checkpoint_after_process_dies_during_mock_execution(world, tmp_path):
    import subprocess
    import sys

    from ops.decision_trace import resume_checkpoint

    ws, approvals = world["ws"], world["appr"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    marker = tmp_path / "mock-effect"
    process = subprocess.run([
        sys.executable, "-c", """
import os
import sys
from pathlib import Path
from ops.approvals import Approvals
from ops.kernel import Operator

def fixture_provider(payload, context):
    with Path(sys.argv[3]).open("x") as output:
        output.write("synthetic effect")
    os._exit(42)

Approvals(Operator(sys.argv[1])).execute(
    int(sys.argv[2]), {"email_send": fixture_provider})
""", str(world["db"]), str(request), str(marker),
    ], check=False)
    assert process.returncode == 42 and marker.read_text() == "synthetic effect"
    first = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    assert first["state"] == "execution_requires_reconciliation"
    assert first == resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    receipt = world["op"].db.execute("SELECT id,task_id,status FROM tool_receipts").fetchone()
    assert receipt["status"] == "running"
    assert first["execution_attempts"] == [{
        "task_id": receipt["task_id"], "receipt_id": receipt["id"],
        "receipt_status": "running",
    }]
    assert not first["authorizes"]


def test_attributed_result_projects_only_known_empirical_history(world):
    from ops.decision_trace import resume_checkpoint

    ws, approvals = world["ws"], world["appr"]
    today = _today()

    def evidence(value, basis="observed"):
        return ws.add_evidence(
            "fixture", "source", today, today, basis, fields={
                "m": {"value": value, "basis": basis, "known_at": today,
                      "source_id": "source"}
            })

    evidence(0.2)
    amended = evidence(0.9)
    evidence(0.8, "simulated")
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    ws.correct_evidence(amended["id"], "fixture correction")
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    approvals.execute(request, {"email_send": world["provider"]})
    outcome = ws.record_result(tid, 0.8, "fixture", today, today)
    evidence(0.7)

    report = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    update = report["belief_update"]
    assert report["state"] == "outcome_attributed"
    assert update["result_id"] == outcome["id"]
    assert update["before"]["n"] == 1
    assert update["before"]["persist"] == 0.2
    assert update["after"]["n"] == 2
    assert update["after"]["persist"] == 0.8
    assert update["after"]["ewma"] == 0.38
    assert report == resume_checkpoint(world["vdir"], world["db"], "acme", tid)


@pytest.mark.parametrize("effect", [
    {"status": "unknown", "cost": 0.0},
    {"status": "completed", "dry_run": True, "cost": 0.0},
])
def test_nonexecuting_receipts_cannot_update_beliefs(world, effect):
    from ops.decision_trace import resume_checkpoint

    ws, approvals = world["ws"], world["appr"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    approvals.execute(request, {"email_send": lambda payload, context: effect})
    ws.record_result(tid, 0.8, "fixture", _today(), _today())

    report = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    assert report["state"] == "execution_requires_reconciliation"
    assert "belief_update" not in report


@pytest.mark.parametrize(("metric", "basis"), [
    ("different_metric", "observed"),
    ("m", "simulated"),
])
def test_unattributable_outcome_cannot_update_beliefs(world, metric, basis):
    from ops.decision_trace import resume_checkpoint

    ws, approvals = world["ws"], world["appr"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    approvals.execute(request, {"email_send": world["provider"]})
    ws._append("result", proposal_id=tid, metric=metric, metric_value=0.8,
               observed_at=_today(), known_at=_today(), source_id="fixture",
               basis=basis)
    report = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    assert report["state"] == "outcome_requires_reconciliation"
    assert "belief_update" not in report


def test_decision_spine_consumes_only_date_eligible_attributed_outcomes(world, tmp_path):
    from datetime import date, timedelta

    from ops.decision_spine import build_context, run

    ws, approvals = world["ws"], world["appr"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    approvals.execute(request, {"email_send": world["provider"]})
    outcome = ws.record_result(tid, 0.0, "fixture", _today(), _today())

    options = dict(kernel_db=str(world["db"]), private_dir=str(tmp_path/"private"))
    baseline = run(build_context(str(world["vdir"]), "acme", **options))
    candidate = run(build_context(str(world["vdir"]), "acme",
                                  attributed_proposal=tid, **options))
    scenarios = [c["attributed_scenario"] for c in candidate["cards"]
                 if "attributed_scenario" in c]
    assert scenarios
    assert {s["result_id"] for s in scenarios} == {outcome["id"]}
    assert {s["persist"] for s in scenarios} == {0.0}
    for c in candidate["cards"]:
        c.pop("attributed_scenario", None)
    assert candidate == baseline

    before = (date.today() - timedelta(days=1)).isoformat()
    snapshot = run(build_context(str(world["vdir"]), "acme", today=before,
                                 attributed_proposal=tid, **options))
    assert not any("attributed_scenario" in c for c in snapshot["cards"])
    assert "attributed result unavailable for the requested date" in snapshot["warnings"]


def test_unlinked_attempt_blocks_attribution_even_with_a_completed_receipt(world):
    from ops.decision_trace import resume_checkpoint

    ws, approvals, op = world["ws"], world["appr"], world["op"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    request = approvals.request(world["vid"], "email_send",
                                attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(request, True, decided_by="operator")
    earlier = op.spawn_task(world["vid"], "approval:email_send",
                            payload={"approval_id": request})
    execution = approvals.execute(request, {"email_send": world["provider"]})
    ws.record_result(tid, 0.8, "fixture", _today(), _today())

    report = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    assert report["state"] == "execution_requires_reconciliation"
    assert report["execution_attempts"] == [
        {"task_id": earlier, "receipt_id": None, "receipt_status": None},
        {"task_id": execution["task_id"], "receipt_id": execution["receipt_id"],
         "receipt_status": "completed"},
    ]
    assert "belief_update" not in report
    assert not report["authorizes"]


@pytest.mark.parametrize("invalid_history", ["missing_operator", "premature_start"])
def test_checkpoint_requires_operator_approval_before_receipt_start(world, invalid_history):
    from ops.decision_trace import resume_checkpoint

    ws, approvals, op = world["ws"], world["appr"], world["op"]
    tid = _draft(ws)["id"]
    ws.review_experiment(tid, "operator", True)
    item = approvals.request(world["vid"], "email_send",
                             attach_trace_id({"fixture": 1}, tid), "agent")
    approvals.decide(item, True, decided_by="operator")
    approvals.execute(item, {"email_send": world["provider"]})
    ws.record_result(tid, 0.8, "fixture", _today(), _today())
    with op.db:
        if invalid_history == "missing_operator":
            op.db.execute("UPDATE pending_items SET decided_by=NULL WHERE id=?", (item,))
        else:
            op.db.execute(
                "UPDATE tool_receipts SET started_at=(SELECT decided_at-1 "
                "FROM pending_items WHERE id=?)", (item,))
    report = resume_checkpoint(world["vdir"], world["db"], "acme", tid)
    assert report["state"] == "execution_requires_reconciliation"
    assert report["execution_attempts"][0]["receipt_status"] == "completed"
    assert "belief_update" not in report
