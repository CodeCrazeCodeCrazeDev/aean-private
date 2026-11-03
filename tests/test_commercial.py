"""Fictional commercial fixtures; no human or customer ability is measured."""
import json
import time

import pytest

from ops.commercial import CommercialCycle, SCOPES, money
from ops.customer import delete_session
from ops.executive import ExecutiveCore
from ops.kernel import Operator, PermissionDenied
from ops.revenue import RevenueGraph
from ops.venture import Venture
from test_business_decisions import interview


@pytest.fixture
def op(tmp_path):
    instance = Operator(str(tmp_path/'commercial-fixture.sqlite3'))
    yield instance
    instance.db.close()


def case(op, *, basis='synthetic', wtp='KES 100 per month', session='s'):
    interview(op, session=session, wtp=wtp)
    vid = op.db.execute("SELECT id FROM ventures WHERE name='fictional'").fetchone()[0]
    cycle = CommercialCycle(op, vid)
    cid = cycle.create_case(session_id=session, currency='KES', consent_source='FICTIONAL consent fixture',
                            agreed_at=time.time(), scopes=list(SCOPES|{'followup'}), basis=basis,
                            labor_rate_per_hour='600.00', operating_constraints=dict(available_minutes=60,
                            delivery_capacity=10,qualified_leads=True,contact_allowed=True,
                            source='FICTIONAL constraints',observed_at=time.time()))
    return cycle, cid, vid


def offer(op, cycle, cid, *, price='1200.00'):
    oid = cycle.draft_offer(cid, scope='Fictional manual callback service', acceptance_criteria='Owner checks the dated callback log',
                             price=price, effort_minutes=30)['offer_id']
    op.grant(cycle.vid, f'manual_offer:{oid}', 1, 'operator')
    cycle.approve_offer(cid, oid, review=dict(reviewer='FICTIONAL reviewer', source='FICTIONAL timed fixture', seconds=5))
    return oid


def record(op, cycle, cid, oid, kind, data, ref, *, review=True, source_kind=None):
    source_kind = source_kind or ('payment_record' if kind in ('payment','refund') else
                                 'customer_report' if kind in ('acceptance','decline','delivery','followup') else 'work_log')
    result = cycle.record(cid, oid, kind=kind, data=data, source_kind=source_kind, source_ref=ref,
                          source_excerpt='FICTIONAL source excerpt, not a real receipt or customer',
                          observed_at=time.time(), known_at=time.time())
    if review:
        op.register_agent('fixture-reviewer', 'verifier')
        cycle.review(cid, result['event_id'], reviewer='fixture-reviewer', outcome='supported', notes='FICTIONAL source review fixture')
    return result


@pytest.mark.parametrize('value', [-1, True, 1.2, None, '-1', 'NaN', 'Infinity', '0.001', '1e999999999', '1,200.00'])
def test_money_rejects_ambiguous_nonfinite_and_inexact_inputs(value):
    with pytest.raises(ValueError):
        money(value)


def test_money_is_exact_for_split_receipts():
    assert money('0.10') + money('0.20') == money('0.30')
    assert money('0') == 0


@pytest.mark.parametrize('first', ['venture','revenue'])
def test_revenue_and_venture_patterns_compose_in_both_orders_without_mixing_meanings(op, first):
    vid = op.create_venture('fixture')
    if first == 'venture':
        venture = Venture(op, vid); revenue = RevenueGraph(op)
    else:
        revenue = RevenueGraph(op); venture = Venture(op, vid)
    a = venture.record_pattern('callback', .4, 25, segment='fixture')
    b = revenue.record_pattern('sales', 'fixture', 'manual', {}, 'conversion_rate', 25, True, .5)['id']
    assert op.db.execute('SELECT metric_value,record_family FROM winning_patterns WHERE id=?',(a,)).fetchone()['metric_value'] == .4
    assert op.db.execute('SELECT metric_name FROM winning_patterns WHERE id=?',(b,)).fetchone()[0] == 'conversion_rate'
    assert len(revenue.patterns_for('fixture')) == 1
    assert len(venture.board()['winning_patterns']) == 1


def test_no_commercial_case_without_customer_consent(op):
    vid = op.create_venture('fixture')
    cycle = CommercialCycle(op, vid)
    with pytest.raises(PermissionError):
        cycle.create_case(session_id='missing', currency='KES', consent_source='unconfirmed',
                           agreed_at=time.time(), scopes=list(SCOPES))
    assert not op.db.execute('SELECT 1 FROM commercial_cases').fetchone()
    assert all(x['real_ability']=='unmeasured' for x in cycle.capability_report()['capabilities'])


def test_pricing_counteroffers_and_walkaway_floor_preserve_versions(op):
    cycle, cid, vid = case(op)
    original = cycle.draft_offer(cid, scope='Fictional service', acceptance_criteria='Customer confirms log', price='1200.00', effort_minutes=30)
    assert original['evaluation']['base_contribution'] == '900.00'
    assert original['evaluation']['adverse_contribution'] == '510.00'
    counter = cycle.draft_offer(cid, scope='Fictional service', acceptance_criteria='Customer confirms log', price='100.00', effort_minutes=30)
    assert counter['version'] == 2 and not counter['evaluation']['eligible_for_manual_test']
    op.grant(vid, f"manual_offer:{counter['offer_id']}", 1, 'operator')
    with pytest.raises(PermissionError):
        cycle.approve_offer(cid, counter['offer_id'])
    with pytest.raises(PermissionError):
        cycle.approve_offer(cid, original['offer_id'])
    assert op.db.execute('SELECT COUNT(*) FROM commercial_offers').fetchone()[0] == 2


def test_zero_wtp_blocks_paid_offer_but_not_a_free_bounded_process_test(op):
    cycle, cid, vid = case(op, wtp='I will not pay')
    paid = cycle.draft_offer(cid, scope='Fictional offer', acceptance_criteria='Check log', price='1200.00', effort_minutes=20)
    assert not paid['evaluation']['checks']['respects_zero_wtp']
    op.grant(vid, f"manual_offer:{paid['offer_id']}", 1, 'operator')
    with pytest.raises(PermissionError): cycle.approve_offer(cid, paid['offer_id'])
    oid = offer(op, cycle, cid, price='0.00')
    record(op, cycle, cid, oid, 'acceptance', {'accepted':True}, 'free-acceptance')
    report = cycle.report(cid)
    assert report['free_order'] and report['payment_settled'] and report['collected'] is None
    assert cycle.capability_report()['reviewed_field_paid_deliveries'] == 0


def test_sales_receipts_delivery_refunds_and_reopen_are_separate(op):
    cycle, cid, vid = case(op)
    oid = offer(op, cycle, cid)
    record(op, cycle, cid, oid, 'acceptance', {'accepted':True}, 'a1')
    assert cycle.report(cid)['collected'] is None
    payment = record(op, cycle, cid, oid, 'payment', {'amount':'400.00','currency':'KES'}, 'p1', review=False)
    assert cycle.report(cid)['collected'] is None  # a pending receipt is not collected evidence
    op.register_agent('fixture-reviewer','verifier')
    cycle.review(cid, payment['event_id'], reviewer='fixture-reviewer', outcome='supported', notes='Fictional receipt checked')
    assert cycle.report(cid)['outstanding'] == '800.00'
    record(op, cycle, cid, oid, 'payment', {'amount':'800.00','currency':'KES'}, 'p2')
    assert cycle.report(cid)['payment_settled'] and not cycle.report(cid)['delivery_accepted_reviewed']
    record(op, cycle, cid, oid, 'delivery', {'result':'accepted','criteria_met':True,'customer_acknowledged':True}, 'd1')
    record(op, cycle, cid, oid, 'expense', {'amount':'0.00','currency':'KES'}, 'e1')
    record(op, cycle, cid, oid, 'effort', {'minutes':30}, 'w1')
    report = cycle.report(cid)
    assert report['recorded_cash_contribution'] == '1200.00' and report['full_profit'] is None
    assert report['owner_minutes'] == 30
    record(op, cycle, cid, oid, 'refund', {'amount':'200.00','currency':'KES'}, 'r1')
    assert cycle.report(cid)['outstanding'] == '200.00' and not cycle.report(cid)['payment_settled']
    assert cycle.capability_report()['reviewed_field_paid_deliveries'] == 0  # synthetic is excluded
    path = op.db.execute('PRAGMA database_list').fetchone()['file']
    reopened = Operator(path)
    try:
        assert CommercialCycle(reopened,vid).report(cid)['refunded'] == '200.00'
    finally: reopened.db.close()


def test_duplicate_receipts_are_rejected_atomically_and_cannot_inflate_revenue(op):
    cycle, cid, vid = case(op); oid = offer(op,cycle,cid)
    record(op,cycle,cid,oid,'acceptance',{'accepted':True},'accept')
    record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'KES'},'same-transaction')
    before = tuple(op.db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('artifacts','reports','commercial_events'))
    with pytest.raises(ValueError, match='already recorded'):
        record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'KES'},'same-transaction')
    after = tuple(op.db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('artifacts','reports','commercial_events'))
    assert before == after and cycle.report(cid)['collected'] == '1200.00'


@pytest.mark.parametrize('attack', ['self_review','currency','internal_test','refund_overrun','evidence_edit'])
def test_business_evidence_failures_do_not_become_sales_or_quality_proof(op, attack):
    cycle,cid,vid = case(op); oid = offer(op,cycle,cid)
    event = record(op,cycle,cid,oid,'acceptance',{'accepted':True},'accept',review=False)
    if attack == 'self_review':
        op.register_agent('operator','verifier')
        with pytest.raises(PermissionError): cycle.review(cid,event['event_id'],reviewer='operator',outcome='supported',notes='self')
    elif attack == 'currency':
        with pytest.raises(ValueError): record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'USD'},'p')
    elif attack == 'internal_test':
        with pytest.raises(ValueError): record(op,cycle,cid,oid,'delivery',{'result':'accepted','criteria_met':True,'customer_acknowledged':True},'d',source_kind='software_test')
    elif attack == 'refund_overrun':
        with pytest.raises(ValueError): record(op,cycle,cid,oid,'refund',{'amount':'1.00','currency':'KES'},'r')
    else:
        op.register_agent('fixture-reviewer','verifier')
        cycle.review(cid,event['event_id'],reviewer='fixture-reviewer',outcome='supported',notes='fixture')
        op.db.execute("UPDATE commercial_events SET payload='{}' WHERE id=?",(event['event_id'],));op.db.commit()
    assert cycle.report(cid)['collected'] is None
    assert not cycle.report(cid)['delivery_accepted_reviewed']
    if attack in ('self_review','evidence_edit'): assert not cycle.report(cid)['customer_acceptance_reviewed']


@pytest.mark.parametrize('event', ['expense','effort','support'])
def test_guardrail_breaches_stop_further_actions_but_remain_recorded(op,event):
    cycle,cid,vid = case(op); oid=offer(op,cycle,cid)
    values={'expense':{'amount':'1.00','currency':'KES'},'effort':{'minutes':61},
            'support':{'issue_ref':'issue','severity':'major','status':'open'}}
    record(op,cycle,cid,oid,event,values[event],'breach')
    assert cycle.report(cid)['state']=='stopped'
    with pytest.raises(PermissionError):op.authorize_commercial_offer(oid,vid)
    assert cycle.report(cid)['observations']==1


def test_kernel_rechecks_consent_and_exact_offer_before_callable(op):
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    task=op.db.execute('SELECT task_id FROM commercial_offers WHERE id=?',(oid,)).fetchone()[0]
    op.grant(vid,'tool:local-draft',1,'operator')
    op.db.execute("UPDATE interview_sessions SET status='stopped' WHERE id='s'");op.db.commit()
    called=[]
    with pytest.raises(PermissionError):
        op.execute_tool(task,vid,'fixture','local-draft',{},lambda _:called.append(1) or {'cost':0})
    assert not called


def test_executive_routes_to_commercial_evidence_instead_of_unchecked_candidates(op):
    cycle,cid,vid=case(op)
    report=ExecutiveCore(op,vid).tick({'commercial_case_id':cid,'candidates':[{'action':'build','value':999}]})
    assert report['verdict']=='draft_bounded_offer' and report['action_authorized'] is False


def test_closure_lessons_delete_with_interview_and_do_not_train_or_prove_ability(op):
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    with pytest.raises(PermissionError):cycle.close(cid,outcome='delivered_paid',lesson='unsupported')
    cycle.close(cid,outcome='abandoned',lesson='Fixture: unresolved demand, reconsider the offer')
    memory=op.db.execute('SELECT id,epistemic FROM memories WHERE source=?',(f'commercial-case:{cid}',)).fetchone()
    assert memory['epistemic']=='reported'
    delete_session(op,'s')
    assert not op.db.execute('SELECT 1 FROM commercial_offers WHERE case_id=?',(cid,)).fetchone()
    assert not op.db.execute('SELECT 1 FROM memories WHERE id=?',(memory['id'],)).fetchone()
    with pytest.raises(PermissionError):cycle.report(cid)


def test_field_paid_delivery_indicators_are_not_general_ability_or_repeat_sales(op):
    # Fictional fixture exercises the field indicator branch, never exported as real data.
    cycle,cid,vid=case(op,basis='field');oid=offer(op,cycle,cid)
    record(op,cycle,cid,oid,'acceptance',{'accepted':True},'a')
    record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'KES'},'p')
    record(op,cycle,cid,oid,'delivery',{'result':'accepted','criteria_met':True,'customer_acknowledged':True},'d')
    report=cycle.capability_report()
    assert report['reviewed_field_paid_deliveries']==1 and report['repeat_paid_sessions']==0
    assert report['entrepreneurial_ability']=='not_established'
    assert all(c['real_ability']=='unmeasured' for c in report['capabilities'])


def test_two_distinct_reviewed_orders_are_required_for_repeat_paid_indicator(op):
    cycle,cid,vid=case(op,basis='field')
    for index in range(2):
        if index:
            cid=cycle.create_case(session_id='s',currency='KES',consent_source='FICTIONAL repeated order consent',
                                  agreed_at=time.time(),scopes=list(SCOPES),basis='field',labor_rate_per_hour='600.00',
                                  operating_constraints=dict(available_minutes=60,delivery_capacity=10,qualified_leads=True,
                                      contact_allowed=True,source='FICTIONAL constraints',observed_at=time.time()))
        oid=offer(op,cycle,cid)
        record(op,cycle,cid,oid,'acceptance',{'accepted':True},f'a{index}')
        record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'KES'},f'p{index}')
        record(op,cycle,cid,oid,'delivery',{'result':'accepted','criteria_met':True,'customer_acknowledged':True},f'd{index}')
        cycle.close(cid,outcome='delivered_paid',lesson='FICTIONAL fixture outcome, no actual entrepreneur evaluated')
    report=cycle.capability_report()
    assert report['reviewed_field_paid_deliveries']==2 and report['repeat_paid_sessions']==1
    assert report['entrepreneurial_ability']=='not_established'
    record(op,cycle,cid,oid,'refund',{'amount':'1200.00','currency':'KES'},'full-refund')
    assert cycle.capability_report()['repeat_paid_sessions']==0
    assert op.db.execute('SELECT epistemic FROM memories WHERE source=?',(f'commercial-case:{cid}',)).fetchone()[0]=='deprecated'


@pytest.mark.parametrize('change',['expired','changed_answers','foreign','changed_offer'])
def test_commercial_preflight_fails_closed_on_changed_context(op,change):
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    if change=='expired':
        import ops.commercial as commercial
        old=time.time
        # The timestamp is in the frozen protocol; advancing time must stop it.
        from unittest.mock import patch
        with patch.object(commercial.time,'time',return_value=old()+15*86400):
            with pytest.raises(PermissionError):op.authorize_commercial_offer(oid,vid)
        return
    if change=='changed_answers':op.db.execute("UPDATE interview_answers SET structured='{}' WHERE session_id='s' AND field='cost'")
    elif change=='foreign':vid=op.create_venture('foreign')
    else:op.db.execute("UPDATE commercial_offers SET payload='{}' WHERE id=?",(oid,))
    op.db.commit()
    with pytest.raises(PermissionError):op.authorize_commercial_offer(oid,vid)


def test_legacy_revenue_rejects_fake_consent_and_negative_received_amounts(op):
    revenue=RevenueGraph(op)
    with pytest.raises(ValueError):revenue.lead({'consent':'false'},[])
    lead=revenue.lead({'consent':True},[])['lead_id']
    deal=revenue.close_deal(lead,100)
    with pytest.raises(ValueError):revenue.reconcile(deal,-100)
    assert revenue.unreconciled()[0]['id']==deal


def test_cli_init_does_not_invent_customers_sales_or_ability(tmp_path,capsys):
    from scripts.commercial_cycle import main
    main(['--db',str(tmp_path/'empty.sqlite3'),'--venture','empty','init'])
    status=json.loads(capsys.readouterr().out)
    assert status['reviewed_field_paid_deliveries']==0
    assert status['entrepreneurial_ability']=='not_established'


@pytest.mark.parametrize('kind,data', [
    ('effort', {'minutes':30}),
    ('support', {'issue_ref':'i','severity':'minor','status':'resolved'}),
    ('followup', {'result':'renewed','window_complete':True}),
])
def test_internal_tests_cannot_establish_human_effort_or_customer_followup(op,kind,data):
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    with pytest.raises(ValueError):
        record(op,cycle,cid,oid,kind,data,'internal-only',source_kind='software_test')


def test_offer_periods_are_explicit_and_changed_terms_invalidate_readouts(op):
    cycle,cid,vid=case(op)
    with pytest.raises(ValueError):
        cycle.draft_offer(cid,scope='x',acceptance_criteria='y',price='100.00',effort_minutes=10,price_period='month')
    oid=offer(op,cycle,cid)
    op.db.execute("UPDATE commercial_offers SET payload='{}' WHERE id=?",(oid,));op.db.commit()
    with pytest.raises(PermissionError):cycle.report(cid)


def test_session_deletion_purges_commercial_source_reports_and_receipts(op):
    cycle,cid,vid=case(op);oid=offer(op,cycle,cid)
    record(op,cycle,cid,oid,'acceptance',{'accepted':True},'privacy-a')
    record(op,cycle,cid,oid,'payment',{'amount':'1200.00','currency':'KES'},'privacy-p')
    rows=op.db.execute('SELECT report_id,artifact_id FROM commercial_events WHERE case_id=?',(cid,)).fetchall()
    delete_session(op,'s')
    for row in rows:
        assert not op.db.execute('SELECT 1 FROM reports WHERE id=?',(row['report_id'],)).fetchone()
        assert not op.db.execute('SELECT 1 FROM verifications WHERE report_id=?',(row['report_id'],)).fetchone()
        assert not op.db.execute('SELECT 1 FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()
    assert op.db.execute('SELECT snapshot FROM commercial_cases WHERE id=?',(cid,)).fetchone()[0]=='{}'
