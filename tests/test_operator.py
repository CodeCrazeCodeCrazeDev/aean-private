import pytest

from ops import (Operator, BudgetExceeded, PermissionDenied,
                      VerificationError)


@pytest.fixture
def op():
    o = Operator(":memory:")
    o.vid = o.create_venture("reply-time")
    return o


def test_task_lifecycle(op):
    tid = op.spawn_task(op.vid, "research", {"q": "reply times"})
    assert op.claim_task(tid, "retriever-1")
    # second claim on a claimed task must fail — no double execution
    assert not op.claim_task(tid, "retriever-2")
    op.complete_task(tid, "retriever-1")
    t = op.task_table(op.vid)[0]
    assert t["status"] == "done" and t["assignee"] == "retriever-1"


def test_budget_cap(op):
    tid = op.spawn_task(op.vid, "search", budget_cap=1.0)
    op.record_cost(tid, 0.7)
    with pytest.raises(BudgetExceeded):
        op.record_cost(tid, 0.5)


def test_verifier_must_be_external(op):
    rid = op.submit_report(op.vid, "analyst",
                           "avg reply time is 4h", "reported_by_source")
    with pytest.raises(VerificationError):
        op.verify_report(rid, "analyst", True)      # self-audit denied
    op.verify_report(rid, "verifier-1", True)
    op.commit_report(rid)
    pool = op.read_pool(op.vid, status="committed")
    assert pool[0].claim.startswith("avg reply")


def test_unverified_observed_cannot_commit(op):
    rid = op.submit_report(op.vid, "analyst", "cash is 10k", "observed")
    with pytest.raises(VerificationError):
        op.commit_report(rid)


def test_simulated_commits_but_stays_marked(op):
    rid = op.submit_report(op.vid, "sim", "counterfactual revenue",
                           "simulated")
    op.commit_report(rid)                            # no verifier needed
    r = op.read_pool(op.vid, provenance="simulated")[0]
    assert r.status == "committed" and r.provenance == "simulated"
    # and it is NEVER findable as observed evidence
    assert op.read_pool(op.vid, provenance="observed") == []


def test_rejected_report_stays_out(op):
    rid = op.submit_report(op.vid, "analyst", "lead X said yes",
                           "reported_by_source")
    op.verify_report(rid, "verifier-1", False, "no source attached")
    assert op.read_pool(op.vid, status="committed") == []


def test_permissions(op):
    op.grant(op.vid, "draft_message", 1, "operator")
    op.require(op.vid, "draft_message", 1)
    with pytest.raises(PermissionDenied):
        op.require(op.vid, "send_message", 1)
    with pytest.raises(PermissionDenied):
        op.require(op.vid, "draft_message", 3)


def test_event_log_is_append_only_and_complete(op):
    tid = op.spawn_task(op.vid, "x")
    op.record_cost(tid, 0.1, agent_id="a")
    kinds = [e["kind"] for e in op.event_log()]
    assert kinds[:3] == ["venture_created", "task_spawned", "cost_recorded"]


def test_survives_reopen(tmp_path):
    p = str(tmp_path / "op.db")
    o = Operator(p)
    vid = o.create_venture("v")
    rid = o.submit_report(vid, "a", "c", "inferred")
    del o
    o2 = Operator(p)
    assert o2.read_pool(vid)[0].claim == "c"
    assert len(o2.event_log()) >= 2


def _fake_fetch(query):
    return {"summary": "plumbers reply in ~4h median",
            "source_id": "survey-2026-q3", "hash": "abc123",
            "observed_at": 1700000000.0, "cost": 0.02}


def test_agent_roundtrip():
    from ops import RetrieverAgent, VerifierAgent, AnalystAgent
    op = Operator(":memory:")
    vid = op.create_venture("reply-time")

    # retriever with stubbed fetch -> reported, drafted
    t1 = op.spawn_task(vid, "retrieve", budget_cap=1.0)
    ret = RetrieverAgent(op, fetch=_fake_fetch)
    rid = ret.run(t1, "avg tradesperson reply time", vid)
    assert op.read_pool(vid, status="draft")[0].id == rid

    # the AUTHOR can never verify its own source claim — any other
    # agent_id may (the kernel enforces external, not designated,
    # verification)
    ana = AnalystAgent(op)
    with pytest.raises(VerificationError):
        op.verify_report(rid, "retriever-1", True)
    ver = VerifierAgent(op)
    res = ver.sweep(vid)
    assert res["verified"] == [rid]
    op.commit_report(rid)

    # analyst synthesizes committed+verified into an INFERRED claim
    t2 = op.spawn_task(vid, "synthesize")
    arid = ana.run(t2, vid)
    rep = op.read_pool(vid)[-1]
    assert rep.provenance == "inferred" and rep.id == arid

    # budget was charged
    assert op.task_table(vid)[0]["cost_incurred"] == 0.02


def test_retriever_without_fetch_is_honest():
    from ops import RetrieverAgent
    op = Operator(":memory:")
    vid = op.create_venture("v")
    tid = op.spawn_task(vid, "retrieve")
    rid = RetrieverAgent(op).run(tid, "q", vid)
    r = op.read_pool(vid)[0]
    assert r.provenance == "missing" and r.id == rid
