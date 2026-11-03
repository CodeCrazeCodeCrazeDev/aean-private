"""Fictional local checks of versions, privacy and review boundaries."""
import time

import pytest

from ops.kernel import Operator
from ops.memory import MemorySystem
from ops.research import ResearchEngine
from ops.self_improve import SelfImproveLoop


@pytest.fixture
def op():
    operator = Operator(':memory:')
    operator.vid = operator.create_venture('fictional-version-check')
    operator.register_agent('fixture-reviewer', 'verifier')
    yield operator
    operator.db.close()


def reviewed(op):
    aid = op.store_artifact(op.vid, 'fictional-source', content='ten', excerpt='ten')
    rid = op.submit_report(op.vid, 'fixture-author', 'ten', 'reported_by_source',
                           evidence=[aid], known_at=time.time())
    op.verify_report(rid, 'fixture-reviewer', 'supported')
    return rid, aid


def local_task(op):
    tid = op.spawn_task(op.vid, 'local-only', budget_cap=0)
    op.grant(op.vid, 'tool:local-only', 1, 'operator')
    return tid


@pytest.mark.parametrize('change', ['artifact', 'confidence'])
def test_review_freezes_artifacts_and_report_metadata_before_binding(op, change):
    rid, aid = reviewed(op)
    if change == 'artifact':
        op.db.execute("UPDATE artifacts SET excerpt='twenty' WHERE id=?", (aid,))
    else:
        op.db.execute('UPDATE reports SET confidence=.99 WHERE id=?', (rid,))
    op.db.commit()
    with pytest.raises(PermissionError):
        op.bind_task_evidence(local_task(op), op.vid, report_ids=[rid], expires_at=time.time()+60)
    assert op.evidence_bundle(op.vid) == []
    op.verify_report(rid, 'fixture-reviewer', 'supported')
    op.bind_task_evidence(local_task(op), op.vid, report_ids=[rid], expires_at=time.time()+60)


@pytest.mark.parametrize('change', ['new_dependency', 'premise_content'])
def test_bound_task_freezes_complete_memory_premise_graph(op, change):
    memory = MemorySystem(op, op.vid)
    source = memory.admit('FICTIONAL capacity ten', importance=1, novelty=1)['id']
    conclusion = memory.consolidate([source], 'FICTIONAL feasible action')
    tid = local_task(op)
    op.bind_task_evidence(tid, op.vid, memory_ids=[conclusion], expires_at=time.time()+60)
    if change == 'new_dependency':
        extra = memory.admit('FICTIONAL new condition', importance=1, novelty=1)['id']
        memory.link(conclusion, extra, 'depends_on')
    else:
        op.db.execute("UPDATE memories SET content='changed imported premise' WHERE id=?", (source,))
        op.db.commit()
    called = []
    with pytest.raises(PermissionError):
        op.execute_tool(tid, op.vid, 'worker', 'local-only', {}, lambda _: called.append(1) or {'cost': 0})
    assert called == []


def test_research_brief_expires_on_changed_support_even_if_verdict_stays_supported(op):
    research = ResearchEngine(op, op.vid)
    cid = research.open_contract('FICTIONAL question', 'FICTIONAL decision')
    hid = research.add_hypothesis(cid, 'FICTIONAL claim')
    rid, aid = reviewed(op)
    research.link_evidence(hid, rid, 'supports')
    research.synthesize(cid)
    did = op.db.execute('SELECT MAX(id) FROM deliverables').fetchone()[0]
    assert not research.is_stale(did)
    # A new, reviewed support leaves the coarse hypothesis status unchanged.
    newer, _ = reviewed(op)
    research.link_evidence(hid, newer, 'supports')
    assert research.evaluate_hypothesis(hid) == 'supported'
    assert research.is_stale(did)


def test_belief_promotion_does_not_disclose_sensitive_content(op):
    memory = MemorySystem(op, op.vid)
    mid = memory.admit('FICTIONAL sensitive record', importance=1, novelty=1,
                       epistemic='observed', access_class='sensitive')['id']
    with pytest.raises(PermissionError):
        memory.promote_to_belief(mid)
    assert memory.promote_to_belief(mid, clearance='sensitive')['promotable']


def test_memory_deletion_manifest_cannot_disclose_foreign_artifact_locations(op):
    memory = MemorySystem(op, op.vid)
    mid = memory.admit('FICTIONAL owner record', source='shared-label', importance=1, novelty=1)['id']
    own = op.store_artifact(op.vid, 'shared-label', locator='fictional-own')
    foreign = op.create_venture('fictional-other')
    op.store_artifact(foreign, 'shared-label', locator='fictional-foreign-private')
    result = memory.delete(mid)
    assert [a['artifact_id'] for a in result['external_copies']] == [own]


def test_previously_exposed_development_case_cannot_be_new_holdout(op):
    loop = SelfImproveLoop(op, op.vid)
    gap = loop.record_capability('fixture', .2, .8)
    def freeze(dev, held):
        cid = loop.propose(gap, 'FICTIONAL candidate')
        loop.lock_eval_contract(cid, 'fixture', 'accuracy', baseline=.2, min_delta=.1, min_samples=1)
        loop.freeze_release(cid, development_cases=dev, heldout_cases=held,
                            baseline_version='v1', candidate_version='v2')
    freeze(['already-exposed'], ['previous-heldout'])
    with pytest.raises(PermissionError):
        freeze(['new-dev'], ['already-exposed'])


def test_deleted_source_can_still_be_rejected(op):
    rid, aid = reviewed(op)
    op.db.execute('DELETE FROM artifacts WHERE id=?', (aid,))
    op.db.commit()
    op.verify_report(rid, 'fixture-reviewer', 'contradicted')
    assert op.evidence_bundle(op.vid) == []


def test_binding_does_not_copy_private_source_content(op):
    import json
    rid, _ = reviewed(op)
    tid = local_task(op)
    binding = op.bind_task_evidence(tid, op.vid, report_ids=[rid], expires_at=time.time()+60)
    assert 'excerpt' not in json.dumps(binding) and 'locator' not in json.dumps(binding)
    assert 'artifacts' not in binding['reports'][0]


def test_retrieval_access_counters_do_not_invalidate_bound_evidence(op):
    memory = MemorySystem(op, op.vid)
    mid = memory.admit('FICTIONAL premise', importance=1, novelty=1)['id']
    tid = local_task(op)
    op.bind_task_evidence(tid, op.vid, memory_ids=[mid], expires_at=time.time()+60)
    assert memory.retrieve('FICTIONAL')
    assert op.execute_tool(tid, op.vid, 'worker', 'local-only', {}, lambda _: {'cost': 0}) == {'cost': 0}


def test_unrelated_research_evidence_does_not_expire_a_brief(op):
    research = ResearchEngine(op, op.vid)
    cid = research.open_contract('FICTIONAL question', 'FICTIONAL decision')
    hid = research.add_hypothesis(cid, 'FICTIONAL claim')
    rid, _ = reviewed(op)
    research.link_evidence(hid, rid, 'supports')
    research.synthesize(cid)
    did = op.db.execute('SELECT MAX(id) FROM deliverables').fetchone()[0]
    other = research.open_contract('different question', 'different decision')
    hid2 = research.add_hypothesis(other, 'different claim')
    rid2, _ = reviewed(op)
    research.link_evidence(hid2, rid2, 'supports')
    assert not research.is_stale(did)


def test_commercial_changed_source_with_updated_hash_still_needs_review(op):
    from test_commercial import case, offer, record
    # This fixture creates its own dedicated venture.
    isolated = Operator(':memory:')
    try:
        cycle, cid, _ = case(isolated)
        oid = offer(isolated, cycle, cid)
        record(isolated, cycle, cid, oid, 'acceptance', {'accepted': True}, 'fictional-yes')
        event = record(isolated, cycle, cid, oid, 'payment', {'amount': '1200', 'currency': 'KES'}, 'fictional-receipt')
        aid = isolated.db.execute('SELECT artifact_id FROM commercial_events WHERE id=?', (event['event_id'],)).fetchone()[0]
        assert cycle.report(cid)['collected'] == '1200.00'
        isolated.db.execute('UPDATE artifacts SET excerpt=?,content_hash=? WHERE id=?',
                            ('FICTIONAL revised source', isolated._hash('FICTIONAL revised source'), aid))
        isolated.db.commit()
        assert cycle.report(cid)['collected'] is None
    finally:
        isolated.db.close()


def test_legacy_review_without_source_version_requires_fresh_review(op):
    rid, _ = reviewed(op)
    op.db.execute('UPDATE verifications SET context_hash=NULL WHERE report_id=?', (rid,))
    op.db.commit()
    assert op.evidence_bundle(op.vid) == []
    op.verify_report(rid, 'fixture-reviewer', 'supported')
    assert len(op.evidence_bundle(op.vid)) == 1


def test_research_does_not_save_a_brief_with_mixed_evidence_versions(op, monkeypatch):
    research = ResearchEngine(op, op.vid)
    cid = research.open_contract('FICTIONAL question', 'FICTIONAL decision')
    hid = research.add_hypothesis(cid, 'FICTIONAL claim')
    rid, aid = reviewed(op)
    research.link_evidence(hid, rid, 'supports')
    original = op.evidence_bundle
    def changed(vid):
        result = original(vid)
        op.db.execute("UPDATE artifacts SET excerpt='changed during synthesis' WHERE id=?", (aid,))
        op.db.commit()
        return result
    monkeypatch.setattr(op, 'evidence_bundle', changed)
    with pytest.raises(PermissionError, match='changed during synthesis'):
        research.synthesize(cid)
    assert op.db.execute('SELECT COUNT(*) FROM deliverables').fetchone()[0] == 0
