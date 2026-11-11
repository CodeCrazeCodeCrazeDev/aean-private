"""Synthetic pilot lifecycle probes. No owner participates in these tests."""
import json,time
import pytest
from test_business_decisions import op,interview,human,start_trial
from ops.field_trial import FieldTrial,REQUIRED_SCOPES
from ops.customer import delete_session
from scripts.manual_owner_pilot import main


def ready(op):
    interview(op);vid=op.db.execute("SELECT id FROM ventures WHERE name='fictional'").fetchone()[0]
    trial=FieldTrial(op,vid);tid=trial.create(basis='synthetic')
    trial.consent(tid,session_id='s',owner_alias='FICTIONAL ONLY',source='SYNTHETIC consent fixture',agreed_at=time.time(),scopes=list(REQUIRED_SCOPES)+['delayed_followup'])
    trial.constraints(tid,available_minutes=60,delivery_capacity=10,qualified_leads=True,contact_allowed=True,source='SYNTHETIC constraints',observed_at=time.time())
    trial.record(tid,phase='baseline',observed_at=time.time()-1000,source='SYNTHETIC baseline',missed_calls=10,callbacks=5,bookings=2,effort_minutes=10,currency='KES')
    trial.freeze(tid);trial.recommend(tid,arm='human',collect=human);trial.recommend(tid,arm='aean')
    op.grant(vid,f'manual_trial:{tid}',1,'operator');trial.start(tid,chosen_action='manual_callbacks')
    trial.record(tid,phase='experiment',observed_at=time.time(),source='SYNTHETIC outcome',missed_calls=10,callbacks=8,bookings=4,effort_minutes=15,currency='KES')
    return trial,tid


def follow(trial,tid,**changes):
    values=dict(observed_at=time.time(),source='SYNTHETIC followup',completed_bookings=3,cancellations=1,complaints=0,refunds_minor=0,owner_minutes=20,currency='KES',window_complete=False)
    values.update(changes);return trial.followup(tid,**values)


def test_draft_created_without_consent_or_fake_results(tmp_path):
    r=main(['init','--db',str(tmp_path/'draft.db'),'--venture','pending-owner'])
    assert r['state']=='awaiting_consent' and not r['actual_field_outcomes']
    assert r['baseline']['records']==0 and not r['expansion_authorized']
    assert r['result']=='unmeasured'


def test_followup_needs_scope_and_maturity_and_preserves_unknown(op,monkeypatch):
    trial,tid=ready(op)
    with pytest.raises(ValueError,match='matured'):follow(trial,tid,window_complete=True)
    with pytest.raises(ValueError,match='exceed'):follow(trial,tid,cancellations=3)
    follow(trial,tid,complaints=None)
    assert trial.report(tid)['followups'][0]['complaints'] is None
    due=trial._trial(tid)['ends_at']+7*86400+1
    monkeypatch.setattr('ops.field_trial.time.time',lambda:due)
    follow(trial,tid,source='SYNTHETIC matured snapshot',window_complete=True)
    report=trial.report(tid)
    assert report['outcome_maturity']=='followup_recorded' and not report['expansion_authorized']


def test_followup_consent_and_deletion(op):
    trial,tid=ready(op);follow(trial,tid)
    delete_session(op,'s')
    assert op.db.execute('SELECT COUNT(*) FROM field_followups').fetchone()[0]==0
    with pytest.raises(PermissionError):follow(trial,tid)


def test_missing_followup_scope_blocks(op):
    trial,tid,vid=start_trial(op)
    with pytest.raises(PermissionError,match='consent'):follow(trial,tid)


def test_closed_pilot_reopens_for_delayed_harm(op):
    trial,tid=ready(op);trial.close(tid)
    follow(trial,tid)
    report=trial.report(tid)
    assert report['state']=='stopped' and report['next_decision']=='review_delayed_harm'
