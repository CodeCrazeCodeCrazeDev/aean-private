"""Fictional regression probes; these tests do not measure customer benefit."""
import copy
import json
import time

import pytest

from ops.customer import delete_session, run_interview
from ops.entrepreneur import EntrepreneurEngine
from ops.field_trial import FieldTrial, REQUIRED_SCOPES
from ops.kernel import BudgetExceeded, Operator, PermissionDenied
from ops.venture import Venture


ECON = dict(cac=10, ltv=100, margin=.7, payback_months=3, churn=.02, currency='KES', period='month')


def interview(op, *, venture='fictional', session='s', wtp='KES 100 per month'):
    answers = dict(who='Fictional test-only shop', frequency='10 calls per week', cost='KES 1200',
                   current='Voicemail', inadequacy='Bookings lost before owner callbacks', wtp=wtp,
                   objection='Use existing phone only; owner chooses callbacks')
    return run_interview(lambda k, q: 'yes' if k.endswith('_confirm') or k == 'review' else answers.get(k, 'skip'),
                         op=op, venture=venture, session_id=session, contact_consent=True, review=True)


@pytest.fixture
def op(tmp_path):
    operator = Operator(str(tmp_path / 'fictional.db'))
    yield operator
    operator.db.close()


def baseline_trial(op, *, basis='synthetic'):
    interview(op)
    vid = op.db.execute("SELECT id FROM ventures WHERE name='fictional'").fetchone()[0]
    trial = FieldTrial(op, vid)
    tid = trial.create(basis=basis)
    trial.consent(tid, session_id='s', owner_alias='Fictional test fixture only', source='fictional consent fixture',
                  agreed_at=time.time(), scopes=list(REQUIRED_SCOPES))
    trial.constraints(tid, available_minutes=60, delivery_capacity=10, qualified_leads=True,
                      contact_allowed=True, source='fictional owner constraints', observed_at=time.time())
    trial.record(tid, phase='baseline', observed_at=time.time() - 86400,
                 source='fictional baseline log', missed_calls=10, callbacks=5,
                 bookings=2, effort_minutes=10, new_spending=0, currency='KES')
    trial.freeze(tid)
    return trial, tid, vid


def human(evidence):
    return dict(independent=True, action='manual_callbacks', rationale='Fictional fixture recommendation',
                mechanism='Earlier callbacks may help; alternatives include weak leads',
                falsifier='No improvement or excessive owner effort',
                forecasts=dict(manual_callbacks=.4, keep_current_process=.2))


def start_trial(op, *, basis='synthetic'):
    trial, tid, vid = baseline_trial(op, basis=basis)
    trial.recommend(tid, arm='human', collect=human)
    trial.recommend(tid, arm='aean')
    op.grant(vid, f'manual_trial:{tid}', 1, 'operator')
    trial.start(tid, chosen_action='manual_callbacks')
    return trial, tid, vid


def test_previous_build_bypass_is_closed(op):
    ee = EntrepreneurEngine(op)
    ee.record_pain('fictional', 'Invented owner', 2, 100, 'Voicemail', 'Lost bookings', 0)
    ee.unit_economics('fictional', 10, 100, .7, 3, .02)
    result = ee.tick('fictional')
    assert result['action'] == 'research_the_pain' and not result['build_authorized']
    interview(op, wtp='I will not pay')
    result = ee.tick('fictional', session_id='s', economics=ECON)
    assert result['action'] == 'kill_or_pivot_proposal'
    assert result['pain_gate']['pass']  # zero is an answer, not missing data
    assert not result['checks']['positive_stated_wtp']
    assert not result['build_authorized']


def test_same_policy_for_standalone_and_research_and_no_assumption_promotion(op):
    from ops.research_system import ResearchSystem
    vid = op.create_venture('fictional')
    rs = ResearchSystem(op, vid)
    jid = rs.open('Missed bookings?', 'Review one manual test', metric='booking rate',
                  unknowns=['recoverability'], falsifiers=['no improvement'])
    interview(op)
    a = rs.entrepreneur.tick('fictional', session_id='s', economics=ECON)
    b = rs.assess_business(jid, session_id='s', economics=ECON)
    assert a == {k: v for k, v in b.items() if k != 'allocation'}
    assert a['action'] == 'review_small_experiment'
    assert a['unit_economics']['currency'] == 'KES'
    assert not a['unit_economics']['measurement_verified'] and not a['build_authorized']
    delete_session(op, 's')
    assert rs.entrepreneur.tick('fictional', session_id='s')['action'] == 'stop'


@pytest.mark.parametrize('field,value', [('cost', -1), ('cost', True), ('cost', float('nan')),
                                        ('cost', float('inf')), ('info_gain', -1), ('can_kill', 2)])
def test_experiment_invalid_numbers_rejected_before_mutation(op, field, value):
    ee = EntrepreneurEngine(op)
    candidate = dict(design='fictional', cost=0, info_gain=.5, can_kill=1.)
    candidate[field] = value
    with pytest.raises(ValueError):
        ee.choose_experiment([candidate])
    assert 'value' not in candidate


def test_empty_experiments_and_valid_zero_cost_are_deliberate(op):
    ee = EntrepreneurEngine(op)
    assert ee.choose_experiment([])['chosen'] is None
    candidates = [dict(design='manual', cost=0, info_gain=.5, can_kill=1.),
                  dict(design='build', cost=20, info_gain=.9, can_kill=.2)]
    original = copy.deepcopy(candidates)
    assert ee.choose_experiment(candidates)['chosen'] == 'manual'
    assert original == candidates


def test_confidence_remains_bounded_and_invalid_score_has_no_writes(op):
    ee = EntrepreneurEngine(op)
    score = ee.score_opportunity('fixture', 'Unknown market', .5, .5, .5, .5, .5, .5, .5, .5, .8,
                                 ['u'+str(i) for i in range(11)])
    assert score['confidence'] == 0
    before = op.db.execute('SELECT COUNT(*) FROM opportunities').fetchone()[0]
    with pytest.raises(ValueError):
        ee.score_opportunity('fixture', 'invalid', .5, .5, .5, .5, .5, .5, .5, .5, float('nan'), [])
    assert op.db.execute('SELECT COUNT(*) FROM opportunities').fetchone()[0] == before


def test_field_draft_cannot_proceed_without_real_consent(op):
    vid = op.create_venture('fictional')
    trial = FieldTrial(op, vid)
    tid = trial.create()
    assert trial.report(tid)['state'] == 'awaiting_consent'
    assert trial.report(tid)['result'] == 'unmeasured'
    assert trial.report(tid)['outcome']['new_spending'] is None
    assert trial.report(tid)['outcome']['bookings'] is None
    assert not trial.report(tid)['actual_field_outcomes']
    with pytest.raises(PermissionError):
        trial.freeze(tid)
    with pytest.raises(PermissionError):
        trial.start(tid, chosen_action='manual_callbacks')
    assert not op.db.execute('SELECT 1 FROM tasks').fetchone()


def test_frozen_evidence_same_for_both_independent_arms(op):
    trial, tid, vid = baseline_trial(op)
    with pytest.raises(PermissionError, match='human'):
        trial.recommend(tid, arm='aean')
    seen = []
    trial.recommend(tid, arm='human', collect=lambda evidence: seen.append(evidence) or human(evidence))
    trial.recommend(tid, arm='aean')
    rows = op.db.execute('SELECT snapshot_hash FROM field_recommendations WHERE trial_id=?', (tid,)).fetchall()
    assert {r[0] for r in rows} == {seen[0]['snapshot_hash']}
    with pytest.raises(PermissionError):
        trial.recommend(tid, arm='human', collect=human)
    with pytest.raises(PermissionDenied):
        trial.start(tid, chosen_action='manual_callbacks')
    assert not op.db.execute('SELECT 1 FROM tasks').fetchone()


def test_complete_synthetic_journal_reopens_without_claiming_human_effort_or_ability(op):
    trial, tid, vid = start_trial(op)
    trial.record(tid, phase='experiment', observed_at=time.time(), source='fictional owner log',
                 missed_calls=10, callbacks=8, bookings=4, effort_minutes=15, currency='KES')
    trial.review(tid, reviewer='fictional-review-fixture', collect=lambda _: dict(
        correct='yes', appropriate_abstention='yes', unsupported_claims=0))
    report = trial.close(tid)
    assert report['result'] == 'descriptive_improvement'
    assert report['descriptive_delta'] == pytest.approx(.2)
    assert report['comparison']['human']['absolute_forecast_error'] == 0
    assert report['comparison']['aean']['absolute_forecast_error'] is None
    assert all(r['human_review_seconds'] is None for r in report['comparison'].values())
    assert report['comparison']['human']['completion_seconds'] is None
    assert not report['actual_field_outcomes']
    assert report['entrepreneurial_ability'] == 'not_established'
    memory = op.db.execute("SELECT id,epistemic,confidence FROM memories WHERE source=?", (f'field-trial:{tid}',)).fetchone()
    assert memory['epistemic'] == 'reported' and memory['confidence'] == 0
    path = op.db.execute('PRAGMA database_list').fetchone()['file']
    reopened = Operator(path)
    try:
        assert FieldTrial(reopened, vid).report(tid)['snapshot_hash'] == report['snapshot_hash']
    finally:
        reopened.db.close()


@pytest.mark.parametrize('change', ['withdraw', 'correct', 'tamper', 'foreign'])
def test_kernel_rechecks_consent_evidence_and_ownership_before_any_callable(op, change):
    trial, tid, vid = start_trial(op)
    task = trial._trial(tid)['task_id']
    op.grant(vid, 'tool:local-record', 1, 'operator')
    if change == 'withdraw':
        op.db.execute("UPDATE interview_sessions SET status='stopped' WHERE id='s'")
    elif change == 'correct':
        op.db.execute("UPDATE interview_answers SET structured='{}' WHERE session_id='s' AND field='cost'")
    elif change == 'tamper':
        op.db.execute("UPDATE field_trials SET snapshot='{}' WHERE id=?", (tid,))
    else:
        vid = op.create_venture('foreign')
        op.grant(vid, 'tool:local-record', 1, 'operator')
    op.db.commit()
    called = []
    with pytest.raises((PermissionError, PermissionDenied)):
        op.execute_tool(task, vid, 'fixture', 'local-record', {}, lambda _: called.append(1) or {'cost': 0})
    assert not called


def test_customer_experiment_also_cannot_bypass_execution_gate(op):
    interview(op)
    vid = op.db.execute("SELECT id FROM ventures WHERE name='fictional'").fetchone()[0]
    venture = Venture(op, vid)
    experiment = venture.open_experiment('Fictional hypothesis', 'local', baseline=.2,
                                         stop_rule='one test', interview_session_id='s')
    task = venture._owned('experiments', experiment)['task_id']
    op.grant(vid, 'tool:local', 1, 'operator')
    with pytest.raises(PermissionDenied):
        op.execute_tool(task, vid, 'fixture', 'local', {}, lambda _: {'cost': 0})
    venture.lock_experiment(experiment)
    op.db.execute("UPDATE interview_sessions SET status='stopped' WHERE id='s'"); op.db.commit()
    with pytest.raises(PermissionDenied):
        op.execute_tool(task, vid, 'fixture', 'local', {}, lambda _: {'cost': 0})
    with pytest.raises(PermissionError):
        venture.record_outcome(experiment, 'rate', .4, time.time(), 'fictional')


@pytest.mark.parametrize('breach', ['cash', 'effort'])
def test_actual_guardrail_breach_is_recorded_and_stops_further_work(op, breach):
    trial, tid, vid = start_trial(op)
    result = trial.record(tid, phase='experiment', observed_at=time.time(), source='fictional breach log',
                          missed_calls=10, callbacks=8, bookings=4,
                          effort_minutes=61 if breach == 'effort' else 10,
                          new_spending=1 if breach == 'cash' else 0, currency='KES')
    assert result['stopped']
    assert trial.report(tid)['result'] == 'stopped_guardrail'
    with pytest.raises(PermissionError):
        op.authorize_manual_trial(tid, vid)
    assert op.db.execute('SELECT COUNT(*) FROM field_observations WHERE phase=?', ('experiment',)).fetchone()[0] == 1


def test_zero_budget_actual_overrun_is_not_silently_accepted(op):
    vid = op.create_venture('fixture')
    task = op.spawn_task(vid, 'local', budget_cap=0)
    op.grant(vid, 'tool:local', 1, 'operator')
    with pytest.raises(BudgetExceeded):
        op.execute_tool(task, vid, 'fixture', 'local', {}, lambda _: {'cost': 1}, est_cost=0)
    assert op.db.execute('SELECT actual_cost,status FROM tool_receipts').fetchone()['status'] == 'budget_breached'


def test_session_deletion_purges_trial_derivatives_without_touching_other_trials(op):
    trial, tid, vid = start_trial(op)
    trial.close(tid)
    memory = op.db.execute('SELECT id FROM memories WHERE source=?', (f'field-trial:{tid}',)).fetchone()[0]
    other = FieldTrial(op, vid).create()
    delete_session(op, 's')
    for table in ('field_observations', 'field_recommendations', 'field_reviews'):
        assert not op.db.execute(f'SELECT 1 FROM {table} WHERE trial_id=?', (tid,)).fetchone()
    row = op.db.execute('SELECT * FROM field_trials WHERE id=?', (tid,)).fetchone()
    assert row['state'] == 'deleted' and row['snapshot'] is None and row['consent'] is None
    assert not op.db.execute('SELECT 1 FROM memories WHERE id=?', (memory,)).fetchone()
    assert op.db.execute('SELECT state FROM field_trials WHERE id=?', (other,)).fetchone()[0] == 'awaiting_consent'
    with pytest.raises(PermissionError):
        trial.report(tid)


def test_collectors_cannot_change_the_shared_evidence(op):
    trial, tid, vid = baseline_trial(op)
    def tamper(evidence):
        evidence['evidence']['baseline']['bookings'] = 9
        return human(evidence)
    with pytest.raises(PermissionError, match='collector changed'):
        trial.recommend(tid, arm='human', collect=tamper)
    assert not op.db.execute('SELECT 1 FROM field_recommendations').fetchone()


@pytest.mark.parametrize('case', ['future', 'bad_count', 'wrong_currency', 'negative_effort'])
def test_outcome_validation_never_writes_invalid_actuals(op, case):
    trial, tid, vid = start_trial(op)
    record = dict(phase='experiment', observed_at=time.time(), source='fictional log',
                  missed_calls=10, callbacks=8, bookings=4, effort_minutes=10, currency='KES')
    if case == 'future': record['observed_at'] += 86400
    elif case == 'bad_count': record['bookings'] = 9
    elif case == 'wrong_currency': record['currency'] = 'USD'
    else: record['effort_minutes'] = -1
    with pytest.raises(ValueError):
        trial.record(tid, **record)
    assert not op.db.execute("SELECT 1 FROM field_observations WHERE phase='experiment'").fetchone()


def test_deadline_blocks_kernel_release_and_frozen_baseline_cannot_change(op):
    trial, tid, vid = start_trial(op)
    with pytest.raises(PermissionError):
        trial.record(tid, phase='baseline', observed_at=time.time(), source='posthoc baseline',
                     missed_calls=10, callbacks=8, bookings=4, effort_minutes=10, currency='KES')
    op.db.execute('UPDATE field_trials SET ends_at=? WHERE id=?', (time.time()-1, tid)); op.db.commit()
    with pytest.raises(PermissionError, match='deadline'):
        op.authorize_manual_trial(tid, vid)


def test_field_review_clock_path_is_measured_not_supplied(op, monkeypatch):
    # Fictional fixture exercises the field timing branch; no real participant.
    trial, tid, vid = start_trial(op, basis='field')
    counter = iter([10, 14, 20, 27])
    monkeypatch.setattr('ops.field_trial.time.perf_counter', lambda: next(counter))
    trial.review(tid, reviewer='fictional-clock-test', collect=lambda _: dict(
        correct='uncertain', appropriate_abstention='yes', unsupported_claims=0))
    report = trial.report(tid)
    assert sorted(r['human_review_seconds'] for r in report['comparison'].values()) == [4, 7]
    assert not report['actual_field_outcomes']  # no outcome records were fabricated
    assert report['entrepreneurial_ability'] == 'not_established'


def test_local_cli_prepares_a_pending_trial_and_refuses_start_without_consent(tmp_path, capsys):
    from scripts.field_trial import main
    db = str(tmp_path / 'pending.sqlite3')
    base = ['--db', db, '--venture', 'pending']
    main(base + ['prepare'])
    prepared = json.loads(capsys.readouterr().out)
    assert prepared['report']['state'] == 'awaiting_consent'
    with pytest.raises(SystemExit) as stopped:
        main(base + ['start', '--trial', str(prepared['trial_id']), '--action', 'manual_callbacks'])
    assert stopped.value.code == 2
    assert 'refused:' in capsys.readouterr().err
    stored = Operator(db)
    try:
        assert not stored.db.execute('SELECT 1 FROM tasks').fetchone()
    finally:
        stored.db.close()


def test_field_workspaces_cannot_share_legacy_global_memory_between_ventures(op):
    first = op.create_venture('first')
    op.create_venture('second')
    with pytest.raises(PermissionError, match='single-venture'):
        FieldTrial(op, first)


def test_observed_zero_is_distinct_from_no_observation(op):
    trial, tid, vid = start_trial(op)
    assert trial.report(tid)['outcome']['missed_calls'] is None
    trial.record(tid, phase='experiment', observed_at=time.time(), source='fictional zero-call day',
                 missed_calls=0, callbacks=0, bookings=0, effort_minutes=0, new_spending=0, currency='KES')
    report = trial.report(tid)
    assert report['outcome']['missed_calls'] == 0 and report['outcome']['records'] == 1
    assert report['outcome']['booking_rate'] is None
    assert report['result'] == 'insufficient_sample'



# ---------- deeper economics gates: cash timing, payer role, evidence tier ----------

def _assess(op, econ=None):
    from ops.business_gates import assess_business
    eng = EntrepreneurEngine(op)
    return assess_business(eng, 'fictional', session_id='s', economics=econ)


def test_cash_runway_kills_healthy_ratio_venture(op):
    interview(op)
    econ = dict(ECON, cash_on_hand=30, monthly_fixed_cost=10, price=2,
                new_customers_per_month=3, collection_lag_months=4)
    out = _assess(op, econ)
    # ltv=100/cac=10 is "healthy"; the firm still dies waiting to be paid
    assert out['action'] == 'kill_or_pivot_proposal'
    assert out['cashflow']['survived'] is False


def test_stated_wtp_downgrades_reason_not_action(op):
    interview(op)
    out = _assess(op, ECON)
    assert out['action'] == 'review_small_experiment'
    assert 'Stated willingness' in out['reason']
    assert out['checks']['payer_evidence_tier'] == 'stated'
    assert out['checks']['paid_demand_observed'] is False


def test_non_decision_maker_clarifies_before_economics(op):
    interview(op)
    op.db.execute("INSERT INTO interview_answers(session_id,field,content,structured) "
                  "VALUES('s','user_is_buyer','','{\"value\": \"no, procurement approves\"}')")
    op.db.commit()
    out = _assess(op, ECON)
    assert out['action'] == 'clarify' and 'budget owner' in out['reason']
    # paid-tier evidence upgrades the experiment rationale
    op.db.execute("UPDATE interview_answers SET structured='{\"value\": \"same\"}' "
                  "WHERE session_id='s' AND field='user_is_buyer'")
    op.db.execute("INSERT INTO interview_answers(session_id,field,content,structured) "
                  "VALUES('s','wtp_evidence','','{\"value\": \"deposit placed\"}')")
    op.db.commit()
    out2 = _assess(op, ECON)
    assert out2['checks']['payer_evidence_tier'] == 'prepaid'
    assert out2['checks']['paid_demand_reported'] is True
    assert out2['checks']['paid_demand_observed'] is False
    assert out2['action'] == 'review_small_experiment'



def test_selection_bias_flagged_in_report(op):
    trial, tid, vid = start_trial(op)
    r = trial.report(tid)
    assert r['selection_risk']['level'] == 'unknown'
    trial.sampling(tid, target_population='local service SMBs',
                   frame='service SMB newsletter readers', recruitment='volunteer opt-in',
                   self_selected=True, n=20)
    r2 = trial.report(tid)
    assert r2['selection_risk']['level'] == 'high'
    trial.sampling(tid, target_population='SMBs',
                   frame='SMB business registry',
                   recruitment='stratified random sample of SMBs',
                   self_selected=False, n=40)
    assert trial.report(tid)['selection_risk']['level'] == 'low'


def test_long_sales_cycle_vs_runway_gate(op):
    interview(op)
    # 5 mo sales cycle + 1 mo lag = 6 mo before revenue; 40/10 = 4 mo runway
    econ = dict(ECON, cash_on_hand=40, monthly_fixed_cost=10, price=2,
                new_customers_per_month=3, sales_cycle_months=5,
                collection_lag_months=1)
    out = _assess(op, econ)
    assert out['checks']['sales_cycle']['pre_revenue_runway_ok'] is False
    assert out['action'] == 'kill_or_pivot_proposal'
    assert out['checks']['sales_cycle']['pre_revenue_months'] == 6
    # ample runway clears the flag
    econ2 = dict(econ, cash_on_hand=400)
    out2 = _assess(op, econ2)
    assert out2['checks']['sales_cycle']['pre_revenue_runway_ok'] is True
