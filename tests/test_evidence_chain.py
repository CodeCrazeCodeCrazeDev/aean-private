"""Synthetic integration challenges; no customer, real review or external action."""
import json
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.memory import MemorySystem
from ops.research import ResearchEngine
from ops.commercial import CommercialCycle, SCOPES
from ops.self_improve import SelfImproveLoop
from ops.selfmodel import SelfModel
from ops.goals import GoalEngine
from ops.perception import PerceptionFabric
from ops.hive import Hive
from test_business_decisions import interview, start_trial


@pytest.fixture
def op():
    op = Operator(':memory:')
    op.vid = op.create_venture('fictional')
    op.register_agent('reviewer', 'verifier')
    yield op
    op.db.close()


def evidence(op):
    aid = op.store_artifact(op.vid,'fictional-log',content='ten calls',excerpt='ten calls')
    rid = op.submit_report(op.vid,'author','ten calls','reported_by_source',evidence=[aid],known_at=time.time())
    op.verify_report(rid,'reviewer','supported')
    return rid, aid


def task(op, **payload):
    tid = op.spawn_task(op.vid,'local',payload,budget_cap=0)
    op.grant(op.vid,'tool:local',1,'operator')
    return tid


@pytest.mark.parametrize('view',['raw','summary','typed','profile','decay','audit','history'])
def test_memory_every_read_path_preserves_ownership_and_clearance(op,view):
    a = MemorySystem(op,op.vid)
    secret = a.admit('secret private data',importance=1,novelty=1,access_class='sensitive')['id']
    a.consolidate([secret],'secret private summary')
    other = MemorySystem(op,op.create_venture('foreign'))
    other.admit('secret foreign data',importance=1,novelty=1)
    if view=='decay': result=a.decay_report()
    elif view=='audit': result=a.integrity_audit()
    elif view=='history': result=a.beliefs_at(time.time()+1)
    else: result=a.navigate('secret',view)['hits']
    if view=='profile': assert result['total']==0 and result['consolidations']==0
    elif view=='audit': assert not any(result.values())
    else: assert result==[]
    assert a.navigate('secret','raw',clearance='sensitive')['hits'][0]['id']==secret


def test_complete_evidence_correction_blocks_queued_execution_and_deletion_purges_chain(op):
    memory=MemorySystem(op,op.vid)
    source=memory.admit('FICTIONAL owner has capacity',importance=1,novelty=1,epistemic='reported')['id']
    conclusion=memory.consolidate([source],'FICTIONAL callback experiment feasible')
    rid,aid=evidence(op)
    tid=task(op)
    op.bind_task_evidence(tid,op.vid,memory_ids=[conclusion],report_ids=[rid],expires_at=time.time()+60)
    calls=[]
    op.execute_tool(tid,op.vid,'worker','local',{},lambda _:calls.append('local-only') or {'cost':0},idempotency_key='first')
    corrected=memory.correct(source,'FICTIONAL owner now has zero capacity')
    with pytest.raises(PermissionError):
        op.execute_tool(tid,op.vid,'worker','local',{},lambda _:calls.append('must-not-run') or {'cost':0},idempotency_key='next')
    assert calls==['local-only']
    assert conclusion in corrected['invalidated']
    manifest=memory.delete(source)
    assert {source,conclusion,corrected['replacement_id']} <= set(manifest['deleted'])


@pytest.mark.parametrize('mutation',['reject','edit','artifact','expire','foreign','cancel','inactive'])
def test_bound_evidence_and_authority_rechecked_before_callable(op,mutation):
    rid,aid=evidence(op); tid=task(op)
    binding=op.bind_task_evidence(tid,op.vid,report_ids=[rid],expires_at=time.time()+60)
    if mutation=='reject': op.verify_report(rid,'reviewer','contradicted')
    elif mutation=='edit': op.db.execute("UPDATE reports SET claim='changed' WHERE id=?",(rid,));op.db.commit()
    elif mutation=='artifact': op.db.execute("UPDATE artifacts SET excerpt='changed' WHERE id=?",(aid,));op.db.commit()
    elif mutation=='expire':
        binding['expires_at']=time.time()-1
        op.db.execute('UPDATE tasks SET payload=? WHERE id=?',(json.dumps({'evidence_binding':binding}),tid));op.db.commit()
    elif mutation=='foreign':
        binding['venture_id']=op.vid+1
        op.db.execute('UPDATE tasks SET payload=? WHERE id=?',(json.dumps({'evidence_binding':binding}),tid));op.db.commit()
    elif mutation=='cancel': op.cancel_task(tid)
    else: op.db.execute("UPDATE ventures SET status='stopped' WHERE id=?",(op.vid,));op.db.commit()
    called=[]
    with pytest.raises((PermissionError,PermissionDenied)):
        op.execute_tool(tid,op.vid,'worker','local',{},lambda _:called.append(1) or {'cost':0})
    assert not called


def test_current_executive_constraints_are_enforced_by_kernel(op):
    from ops.executive import ExecutiveCore
    executive=ExecutiveCore(op,op.vid)
    executive.add_constraint('resource','spend<=0',hard=True)
    tid=task(op)
    with pytest.raises(PermissionDenied):
        op.execute_tool(tid,op.vid,'worker','local',{},lambda _: {'cost':0})
    assert op.execute_tool(tid,op.vid,'worker','local',{'spend':0},lambda _: {'cost':0})['cost']==0


def test_kernel_records_cancellation_during_callable(op):
    tid=task(op)
    def run(_):
        op.cancel_task(tid)
        return {'cost':0}
    result=op.execute_tool(tid,op.vid,'worker','local',{},run,idempotency_key='one')
    assert result['completed_after_cancellation']
    assert op.db.execute('SELECT status FROM tool_receipts').fetchone()[0]=='completed_after_cancellation'


def test_research_simulation_tier_cannot_launder_simulation_into_truth(op):
    r=ResearchEngine(op,op.vid)
    cid=r.open_contract('question','decision')
    hid=r.add_hypothesis(cid,'claim')
    rid=op.submit_report(op.vid,'author','simulated success','simulated')
    op.verify_report(rid,'reviewer','supported');op.commit_report(rid)
    r.link_evidence(hid,rid,'supports',tier='real_world')
    assert r.evaluate_hypothesis(hid)=='unresolved'
    assert r.synthesize(cid)['supported_findings']==[]


def test_research_synthesis_excludes_other_contract_and_retracted_versions(op):
    r=ResearchEngine(op,op.vid)
    cid=r.open_contract('question','decision');hid=r.add_hypothesis(cid,'claim')
    rid,aid=evidence(op);r.link_evidence(hid,rid,'supports')
    other=r.open_contract('unrelated','other decision')
    assert r.synthesize(other)['supported_findings']==[]
    assert r.evaluate_hypothesis(hid)=='supported'
    op.db.execute("UPDATE reports SET claim='unreviewed edit' WHERE id=?",(rid,));op.db.commit()
    assert r.evaluate_hypothesis(hid)=='unresolved'
    assert not r.synthesize(cid)['supported_findings']


def test_perception_ages_out_without_reingestion_and_zero_weight_is_unknown(op,monkeypatch):
    import ops.perception as module
    pf=PerceptionFabric(op)
    now=time.time()
    pf.observe('feed','k',0,ts_event=now)
    assert pf.fuse('k')['value']==0
    op.db.execute('UPDATE sources SET reliability=0');op.db.commit()
    assert pf.fuse('k')['value'] is None
    op.db.execute('UPDATE sources SET reliability=1');op.db.commit()
    monkeypatch.setattr(module.time,'time',lambda:now+61)
    assert pf.fuse('k')['value'] is None


def constraints(minutes=60):
    return dict(available_minutes=minutes,delivery_capacity=10,qualified_leads=True,contact_allowed=True,
                source='FICTIONAL dated constraints',observed_at=time.time())


@pytest.mark.parametrize('mode',['unknown','insufficient_time','missing_review','review_over_capacity'])
def test_commercial_cannot_release_without_capacity_or_field_review(op,mode):
    interview(op)
    cycle=CommercialCycle(op,op.vid)
    cid=cycle.create_case(session_id='s',currency='KES',consent_source='FICTIONAL field-branch fixture',agreed_at=time.time(),
        scopes=list(SCOPES),basis='field',labor_rate_per_hour='600',
        operating_constraints=None if mode=='unknown' else constraints(10 if mode=='insufficient_time' else 60))
    oid=cycle.draft_offer(cid,scope='FICTIONAL service',acceptance_criteria='FICTIONAL log',price='1200',effort_minutes=30)['offer_id']
    op.grant(op.vid,f'manual_offer:{oid}',1,'operator')
    review=None if mode=='missing_review' else dict(reviewer='FICTIONAL reviewer',source='FICTIONAL log',seconds=2000 if mode=='review_over_capacity' else 5)
    with pytest.raises(PermissionError): cycle.approve_offer(cid,oid,review=review)


def release(op):
    s=SelfImproveLoop(op,op.vid)
    gap=s.record_capability('cap',.5,.8);cid=s.propose(gap,'fictional change')
    s.lock_eval_contract(cid,'cap','accuracy',baseline=.5,min_delta=.1,min_samples=1)
    s.freeze_release(cid,development_cases=['dev'],heldout_cases=['unseen-fixture'],baseline_version='v1',candidate_version='v2')
    s.rehearse_rollback(cid)
    s.report_delta(cid,{'cap':.2},{})
    s.decide(cid)
    return s,cid


def test_release_review_binds_measured_results_and_rollback_is_scoped(op):
    s,cid=release(op)
    review=dict(case_ids=['unseen-fixture'],reviewer='FICTIONAL reviewer',review_seconds=1)
    with pytest.raises(PermissionError): s.review_release(cid,**review)
    s.record_canary(cid,'accuracy',.7,n=1);s.review_release(cid,**review)
    s.record_canary(cid,'accuracy',.8,n=1)
    with pytest.raises(PermissionError,match='changed since review'):s.promote(cid)
    s.review_release(cid,**review);s.promote(cid)
    with pytest.raises(PermissionError):SelfImproveLoop(op,op.vid+1).rollback(cid)
    s.rollback(cid,'fictional rollback')
    assert op.db.execute('SELECT version FROM release_versions').fetchone()[0]=='v1'


def test_synthetic_successes_do_not_become_measured_real_capability(op):
    s=SelfModel(op)
    for i in range(12):s.record_performance('selling',True,basis='synthetic',source_id=f'fixture:{i}')
    assert s.capability('selling')['real_ability']=='unmeasured'
    assert s.capability('selling',basis='observed')['n']==0
    assert s.calibration_curve('selling',basis='observed')==[]


def test_goal_objective_change_invalidates_review_and_blocks_execution(op):
    g=GoalEngine(op);g.add_rule('metric','requires_metric')
    gid=g.propose('increase bookings',external=True,success_metric='one reviewed outcome')
    g.approve(gid,operator_approved=True)
    g.lock_contract(gid,op.vid,guardrails={'minutes':30},non_goals=['paid tools'],abandonment=['no capacity'],deadline=time.time()+60)
    g.review_contract(gid,reviewer='FICTIONAL reviewer',seconds=1,source='FICTIONAL log')
    tid=task(op,goal_id=gid)
    g.evolve(gid,'maximize contact volume','changed intent',operator_approved=True)
    with pytest.raises(PermissionError):op.execute_tool(tid,op.vid,'worker','local',{'minutes':1,'spend':0},lambda _: {'cost':0})


def test_hive_does_not_assign_a_task_before_dependencies_finish(op):
    h=Hive(op,op.vid);aid=h.spawn('worker',['research'])
    prerequisite=h.add_task('get evidence');dependent=h.add_task('decide',depends_on=[prerequisite])
    with pytest.raises(PermissionError):h.assign(dependent,aid)
    h.complete_task(prerequisite,'fixture result');h.assign(dependent,aid)


def test_hypothesis_source_repetition_does_not_add_evidence(op):
    from ops.hypotheses import HypothesisEngine
    h=HypothesisEngine(op);pid=h.record_phenomenon('FICTIONAL bookings changed')
    hid=h.propose(pid,'FICTIONAL effect',mechanism='FICTIONAL mechanism',predictions=['FICTIONAL prediction'])
    p=h.update_evidence(hid,.4,source_id='fixture:one')
    with pytest.raises(PermissionError):h.update_evidence(hid,.4,source_id='fixture:one')
    assert h.h(hid)['posterior']==p
    h.update_evidence(hid,-1,quality=1,n=16,source_id='fixture:counterevidence')
    assert h.h(hid)['status']==h.verdict(hid)=='rejected'
    assert h.explanation_set(pid)['none_adequate']


def test_failed_tool_keeps_uncertain_cost_reserved_until_reconciled(op):
    tid=op.spawn_task(op.vid,'local',budget_cap=10)
    op.grant(op.vid,'tool:local',1,'operator')
    def fail(_):raise RuntimeError('FICTIONAL lost receipt; cost unknown')
    with pytest.raises(RuntimeError):op.execute_tool(tid,op.vid,'worker','local',{},fail,est_cost=4,idempotency_key='only')
    row=op.db.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
    assert row['cost_incurred']==0 and row['budget_reserved']==4 and row['status']=='failed'
    receipt=op.db.execute('SELECT id FROM tool_receipts WHERE task_id=?',(tid,)).fetchone()[0]
    op.reconcile_tool_receipt(receipt,op.vid,actual_cost=3,source='FICTIONAL cost record')
    row=op.db.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
    assert row['cost_incurred']==3 and row['budget_reserved']==0 and row['status']=='failed'
    with pytest.raises(PermissionDenied):op.reconcile_tool_receipt(receipt,op.vid,actual_cost=3,source='duplicate')


def test_kernel_reservation_and_idempotency_across_connections(tmp_path):
    path=str(tmp_path/'synthetic.sqlite3')
    a=Operator(path);vid=a.create_venture('fictional');tid=a.spawn_task(vid,'local',budget_cap=5)
    a.grant(vid,'tool:local',1,'operator');b=Operator(path)
    calls=[]
    def run(_):
        from ops.kernel import BudgetExceeded
        with pytest.raises(PermissionDenied):
            b.execute_tool(tid,vid,'worker','local',{},lambda _:calls.append('duplicate'),est_cost=4,idempotency_key='same')
        with pytest.raises(BudgetExceeded):
            b.execute_tool(tid,vid,'worker','local',{},lambda _:calls.append('over budget'),est_cost=4,idempotency_key='other')
        calls.append('once');return {'cost':4}
    try:
        first=a.execute_tool(tid,vid,'worker','local',{},run,est_cost=4,idempotency_key='same')
        assert b.execute_tool(tid,vid,'worker','local',{},run,est_cost=4,idempotency_key='same')==first
        assert calls==['once']
    finally:a.db.close();b.db.close()


def test_counterevidence_search_failure_is_visible_and_origin_does_not_verify(op,monkeypatch):
    from test_public_research import client
    from ops.public_web import WebError
    import ops.web_research as web
    r=ResearchEngine(op,op.vid);cid=r.open_contract('FICTIONAL research question','bounded investigation')
    op.grant(op.vid,'tool:public_web',1,'operator')
    def search(c,provider,query,limit):
        if 'counterevidence' in query:raise WebError('FICTIONAL unavailable index')
        return [dict(url='https://public.example/fixture',title='FICTIONAL',snippet='lead only')]
    monkeypatch.setattr(web,'search_public',search)
    c,calls=client()
    result=r.research_web(cid,providers=['wikipedia'],client=c,policy=c.policy)
    assert not result['counterevidence_searched']
    assert any(a['status']=='failed' and a['purpose']=='counterevidence' for a in result['search_attempts'])
    source=result['sources'][0]
    r.record_source_origin(source['id'],'FICTIONAL original study','operator','FICTIONAL lineage only')
    updated=r.web_brief(cid)
    assert updated['sources'][0]['origin_status']=='operator_reported_lineage'
    assert updated['sources'][0]['report_status']=='draft'


def test_delayed_followup_cannot_be_claimed_early(op):
    from test_commercial import case,offer,record
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    with pytest.raises(ValueError,match='not matured'):
        record(op,cycle,cid,oid,'followup',{'result':'renewed','window_complete':True},'too-early')
    assert cycle.report(cid)['outcome_maturity'].startswith('provisional')


def test_actual_owner_time_limit_stops_field_trial_even_with_larger_protocol_cap(op):
    from test_business_decisions import baseline_trial,human
    # Use the normal API to freeze a smaller availability before comparison.
    interview(op);from ops.field_trial import FieldTrial,REQUIRED_SCOPES
    trial=FieldTrial(op,op.vid);tid=trial.create(basis='synthetic',effort_cap_minutes=60)
    trial.consent(tid,session_id='s',owner_alias='FICTIONAL',source='FICTIONAL consent',agreed_at=time.time(),scopes=list(REQUIRED_SCOPES))
    trial.constraints(tid,**constraints(10))
    trial.record(tid,phase='baseline',observed_at=time.time()-86400,source='FICTIONAL baseline',missed_calls=10,callbacks=5,bookings=2,effort_minutes=5,new_spending=0,currency='KES')
    trial.freeze(tid);trial.recommend(tid,arm='human',collect=human);trial.recommend(tid,arm='aean')
    op.grant(op.vid,f'manual_trial:{tid}',1,'operator');trial.start(tid,chosen_action='manual_callbacks')
    result=trial.record(tid,phase='experiment',observed_at=time.time(),source='FICTIONAL outcome',missed_calls=10,callbacks=5,bookings=2,effort_minutes=10,new_spending=0,currency='KES')
    assert result['stopped'] and trial.report(tid)['result']=='stopped_guardrail'
