"""decision-trace-v1: end-to-end correlation across venture ledgers and
the kernel — explicit keys only, never inferred, read-only."""
import hashlib
import json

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


def test_time_unsafe_result_makes_ledger_untrusted(world):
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

    assert report["ventures"] == {}
    assert report["ledgers_seen"] == 1
    assert report["ledgers_scanned"] == 0
    bad = report["untrusted_ledgers"][0]
    assert bad["chain_ok"] is False
    assert "acme" in (bad["path"], bad["venture"])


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
