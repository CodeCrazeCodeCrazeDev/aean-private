"""Adversarial organization isolation for research, evidence and memory."""
from __future__ import annotations

import json
import time

import pytest

from ops import Operator
from ops.evidence_guard import memory_snapshot, report_snapshot
from ops.kernel import PermissionDenied
from ops.memory import MemorySystem
from ops.research import ResearchEngine
from ops.tenant_access import TenantAccess


READ = "data:research:read"
MUTATIONS = (
    ("research:write", 1),
    ("research:correct", 1),
    ("research:delete", 2),
    ("research:export", 1),
)


def protected_world():
    op = Operator(":memory:")
    venture_a = op.create_venture("research-a")
    venture_b = op.create_venture("research-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "verifier-a", "member", expires_at=None,
        idempotency_key="verifier-a")
    access.add_member(
        "org-b", "verifier-b", "member", expires_at=None,
        idempotency_key="verifier-b")
    access.add_member(
        "org-a", "source-a", "member", expires_at=None,
        idempotency_key="source-a")
    access.add_member(
        "org-b", "source-b", "member", expires_at=None,
        idempotency_key="source-b")
    access.add_member(
        "org-a", "reader-a", "viewer", expires_at=None,
        idempotency_key="reader-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, READ, 0, data_class="sensitive",
            idempotency_key=f"{org}-read")
        for action, level in MUTATIONS:
            access.set_policy(
                org, action, level, data_class="research",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", venture_a, idempotency_key="bind-a")
    access.bind_venture("org-b", venture_b, idempotency_key="bind-b")
    for agent, role in (("source-a", "worker"),
                        ("source-b", "worker"),
                        ("verifier-a", "verifier"),
                        ("verifier-b", "verifier")):
        op.register_agent(agent, role)
    return op, access, venture_a, venture_b


def reviewed_report(op, venture_id, owner, author, verifier, marker):
    now = time.time()
    claim = f"private research claim {marker}"
    artifact_id = op.store_artifact(
        venture_id, f"source-{marker}", locator=f"fixture:{marker}",
        content=claim, excerpt=claim, observed_at=now, agent_id=author)
    report_id = op.submit_report(
        venture_id, author, claim, provenance="reported_by_source",
        evidence=[artifact_id], known_at=now)
    op.verify_report(report_id, verifier, "supported", "synthetic fixture")
    op.commit_report(report_id, by=owner)
    return report_id


def stored(memory, content):
    result = memory.admit(
        content, novelty=1, importance=1, usefulness=1,
        epistemic="reported", access_class="internal")
    assert result["stored"] is True
    return result["id"]


def test_memory_reads_and_auxiliary_tables_are_tenant_scoped():
    op, _, venture_a, venture_b = protected_world()
    a = MemorySystem(op, venture_a, "alice")
    b = MemorySystem(op, venture_b, "bob")
    stored(a, "tenant alpha evidence")
    stored(b, "tenant beta evidence")
    a.learn_procedure("alpha-procedure", [], [], "review", [])
    b.learn_procedure("beta-procedure", [], [], "review", [])
    a.schedule("alpha-trigger", "alpha-action")
    b.schedule("beta-trigger", "beta-action")

    assert [row["content"] for row in a.retrieve("tenant")] == [
        "tenant alpha evidence"]
    assert [row["action"] for row in a.due()] == ["alpha-action"]
    assert op.db.execute(
        "SELECT COUNT(*) FROM procedures WHERE venture_id=?",
        (venture_a,)).fetchone()[0] == 1
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        MemorySystem(op, venture_a, "bob").retrieve("tenant")
    with pytest.raises(PermissionDenied, match="explicit venture"):
        MemorySystem(op, principal_id="alice").retrieve("tenant")


def test_corrections_deletions_and_snapshots_cannot_cross_tenants():
    op, _, venture_a, venture_b = protected_world()
    a = MemorySystem(op, venture_a, "alice")
    b = MemorySystem(op, venture_b, "bob")
    premise = stored(a, "alpha premise")
    conclusion = stored(a, "alpha derived conclusion")
    foreign = stored(b, "beta premise")
    a.link(conclusion, premise, "depends_on")
    frozen = memory_snapshot(
        op, venture_a, [conclusion], principal_id="alice")
    assert {row["id"] for row in frozen} == {premise, conclusion}

    with pytest.raises(PermissionDenied, match="principal_not_member"):
        MemorySystem(op, venture_a, "bob").correct(
            premise, "malicious correction")
    with pytest.raises(PermissionError, match="unknown or foreign"):
        a.correct(foreign, "malicious correction")

    correction = a.correct(premise, "alpha corrected premise")
    assert set(correction["invalidated"]) == {premise, conclusion}
    with pytest.raises(PermissionError, match="expired or invalidated"):
        memory_snapshot(
            op, venture_a, [conclusion], principal_id="alice")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        MemorySystem(op, venture_a, "bob").delete(
            correction["replacement_id"])
    deleted = a.delete(correction["replacement_id"])
    assert deleted["deleted"] == [correction["replacement_id"]]
    assert b.retrieve("beta")[0]["id"] == foreign


def test_reports_exports_and_invalidation_remain_inside_one_organization():
    op, _, venture_a, venture_b = protected_world()
    report_a = reviewed_report(
        op, venture_a, "alice", "source-a", "verifier-a", "a")
    report_b = reviewed_report(
        op, venture_b, "bob", "source-b", "verifier-b", "b")
    snapshot = report_snapshot(
        op, report_a, venture_a, principal_id="alice")
    assert snapshot["id"] == report_a
    assert [row.id for row in op.read_pool(
        venture_a, principal_id="alice")] == [report_a]
    assert [row["id"] for row in op.get_artifacts(
        snapshot["artifact_ids"], venture_id=venture_a,
        principal_id="alice")] == snapshot["artifact_ids"]
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        op.read_pool(venture_a, principal_id="bob")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        op.store_artifact(
            venture_a, "foreign-write", content="foreign",
            agent_id="source-b")
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        op.submit_report(
            venture_a, "source-b", "foreign report", provenance="inferred")
    with pytest.raises(PermissionError, match="owned reviewed"):
        report_snapshot(
            op, report_b, venture_a, principal_id="alice")

    research = ResearchEngine(op, venture_a, principal_id="alice")
    contract = research.open_contract("alpha question", "alpha decision")
    hypothesis = research.add_hypothesis(contract, "alpha explanation")
    research.link_evidence(hypothesis, report_a, "supports")
    with pytest.raises(PermissionError, match="foreign evidence"):
        research.link_evidence(hypothesis, report_b, "supports")
    result = research.synthesize(contract)
    assert [row["report_id"] for row in result["supported_findings"]] == [
        report_a]
    deliverable = op.db.execute(
        "SELECT id FROM deliverables WHERE contract_id=?", (contract,)
    ).fetchone()[0]
    assert research.is_stale(deliverable) is False
    assert research.invalidate(report_a) == [hypothesis]
    assert research.is_stale(deliverable) is True


def test_foreign_attack_and_policy_outcome_mutations_are_denied():
    op, _, venture_a, venture_b = protected_world()
    research_a = ResearchEngine(op, venture_a, principal_id="alice")
    research_b = ResearchEngine(op, venture_b, principal_id="bob")
    contract_a = research_a.open_contract("a question", "a decision")
    contract_b = research_b.open_contract("b question", "b decision")
    hypothesis_a = research_a.add_hypothesis(contract_a, "a hypothesis")
    hypothesis_b = research_b.add_hypothesis(contract_b, "b hypothesis")
    attack_b = research_b.generate_attacks(hypothesis_b)[0]
    research_a.next_investigations(contract_a)
    research_b.next_investigations(contract_b)
    decision_b = op.db.execute(
        "SELECT d.id FROM research_decisions d JOIN research_contracts c "
        "ON c.id=d.contract_id WHERE c.venture_id=?", (venture_b,)
    ).fetchone()[0]

    with pytest.raises(PermissionError, match="foreign research attack"):
        research_a.resolve_attack(attack_b, "survived")
    with pytest.raises(PermissionError, match="foreign research decision"):
        research_a.record_decision_outcome(decision_b, "dead_end")
    assert research_a.board(contract_a)[0]["id"] == hypothesis_a


def test_revocation_is_immediate_and_read_audits_contain_no_claim_data():
    op, access, venture_a, _ = protected_world()
    memory = MemorySystem(op, venture_a, "alice")
    stored(memory, "do not copy this claim into access events")
    assert MemorySystem(op, venture_a, "reader-a").retrieve("claim")
    access.revoke_member(
        "org-a", "reader-a", idempotency_key="revoke-reader-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        MemorySystem(op, venture_a, "reader-a").retrieve("claim")

    rows = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_read_authorized'"
    ).fetchall()
    assert rows
    for row in rows:
        payload = json.loads(row["data"])
        assert set(payload) == {"action_class", "org_id", "role"}
        assert "do not copy" not in row["data"]
    assert op.verify_event_chain()["ok"] is True


def test_executive_record_access_uses_kernel_research_policy():
    from ops.executive import ExecutiveCore

    op, _, venture, _ = protected_world()
    try:
        owner = ExecutiveCore(op, venture, principal_id="alice")
        reader = ExecutiveCore(op, venture, principal_id="reader-a")
        foreign = ExecutiveCore(op, venture, principal_id="bob")
        objective = owner.compile_goal("synthetic objective", metrics=["demand"])
        owner.record_belief("synthetic belief", 0.7)
        assert reader.goal(objective)["venture_id"] == venture
        assert len(reader.stale_beliefs(older_than=0)) == 1
        with pytest.raises(PermissionDenied):
            reader.record_belief("insufficient write authority", 0.7)
        with pytest.raises(PermissionDenied):
            foreign.goal(objective)
        with pytest.raises(PermissionDenied):
            foreign.tick({})
    finally:
        op.db.close()


def test_transactional_report_snapshot_preserves_policy_and_transaction():
    op, _, venture, _ = protected_world()
    try:
        report = reviewed_report(op, venture, "alice", "source-a",
                                 "verifier-a", "transaction fixture")
        op.db.execute("BEGIN IMMEDIATE")
        assert report_snapshot(op, report, venture, principal_id="alice",
                               audit_access=False)["id"] == report
        assert op.db.in_transaction
        with pytest.raises(PermissionError):
            report_snapshot(op, report, venture, principal_id="bob",
                            audit_access=False)
        assert op.db.in_transaction
        op.db.rollback()
    finally:
        op.db.close()
