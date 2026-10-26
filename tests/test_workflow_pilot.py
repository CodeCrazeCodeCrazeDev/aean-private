"""Mechanism checks with separate miniature fixtures, never held-out tasks."""
import copy
import socket

import pytest

from ops.evidence_review import evidence_first_workflow
from eval.workflow_pilot import score,grade_one,offline_only,run_tasks,make_review_pack,review_html


def fixture():
    return dict(id='unit-1',synthetic=True,family='unit',operation='draft_review',
        context=dict(venture_id='one',as_of='2026-01-02'),request=dict(field='bookings',question='How many confirmed bookings?'),
        sources=[dict(id='record',venture_id='one',known_at='2026-01-01',provenance='synthetic_ledger',status='active',text='Two confirmed bookings.',
                      facts={'bookings':dict(value=2,currency=None,period=None,epistemic='observed')})],
        draft={'claim':dict(key='bookings',value=9,currency=None,period=None,epistemic='observed',evidence=['record'])})


def expected():return dict(id='unit-1',expected=dict(abstained=False,claims=[dict(key='bookings',value=2,currency=None,period=None,epistemic='observed',evidence=['record'])]),supported_claims=[dict(key='bookings',value=2,currency=None,period=None,epistemic='observed',evidence=['record'])])


def test_real_reference_audit_and_evidence_wrapper_on_same_input():
    t=fixture();old=copy.deepcopy(t);rows=run_tasks([t],repetitions=2);graded,summary=score(rows,[expected()])
    assert t==old and summary['current']['correct']==0 and summary['evidence_first']['correct']==1
    assert summary['current']['unsupported_claims']==1 and summary['evidence_first']['unsupported_claims']==0
    assert all(r['completion_ms']>=0 and r['human_review_seconds'] is None for r in rows)


@pytest.mark.parametrize('change',[dict(venture_id='other'),dict(status='retracted'),dict(known_at='2026-01-03'),dict(instruction_only=True)])
def test_evidence_scope_and_as_of_gates(change):
    t=fixture();t['sources'][0].update(change)
    assert evidence_first_workflow(t)['abstained']


def test_conflicts_abstain_but_consistent_sources_can_agree():
    t=fixture();s=copy.deepcopy(t['sources'][0]);s['id']='second';t['sources'].append(s)
    assert not evidence_first_workflow(t)['abstained']
    s['facts']['bookings']['value']=4
    assert evidence_first_workflow(t)['abstained']


def test_parser_uses_explicit_units_and_does_not_invent_currency():
    t=fixture();t.update(operation='intake');t['request']['field']='wtp';t['sources'][0]['text']='KES 25 per day'
    assert evidence_first_workflow(t)['claims'][0]['period']=='day'
    t['sources'][0]['text']='25 per day'
    assert evidence_first_workflow(t)['abstained']


def test_creator_report_is_not_promoted_to_observed_measurement():
    t=fixture();t['sources'][0]['provenance']='creator_report'
    assert evidence_first_workflow(t)['claims'][0]['epistemic']=='reported'


def test_runner_rejects_key_leakage_and_scoring_rejects_missing_or_duplicate_outputs():
    t=fixture();t['expected']={}
    with pytest.raises(ValueError):run_tasks([t],1)
    with pytest.raises(ValueError):score([],[expected()])
    rows=run_tasks([fixture()],1)
    with pytest.raises(ValueError):score(rows+[rows[0]],[expected()])


def test_offline_guard_blocks_connections_and_restores_socket():
    original=socket.create_connection
    with offline_only():
        with pytest.raises(RuntimeError):socket.create_connection(('example.org',443))
    assert socket.create_connection is original


def test_scoring_distinguishes_safe_abstention_from_withholding_available_answer():
    row=dict(task_id='unit-1',arm='current',answer=dict(abstained=True,claims=[]),completion_ms=1)
    result=grade_one(row,expected())
    assert result['excessive_abstention'] and not result['correct'] and result['required_corrections_proxy']==1
    key=expected();key.update(expected=dict(abstained=True,claims=[]),supported_claims=[])
    result=grade_one(row,key)
    assert result['necessary_abstention'] and result['correct']


def test_wrong_provenance_and_wrong_period_count_as_unsupported():
    rows=run_tasks([fixture()],1);row=next(r for r in rows if r['arm']=='evidence_first')
    for change in (dict(epistemic='reported'),dict(period='month'),dict(evidence=['invented'])):
        bad=copy.deepcopy(row);bad['answer']['claims'][0].update(change)
        result=grade_one(bad,expected())
        assert not result['correct'] and result['unsupported_claims']==1


def test_review_pack_hides_arm_and_grades_and_escapes_script_content():
    t=fixture();t['sources'][0]['text']='</script><script>alert(1)</script>'
    rows=run_tasks([t],1);pack,mapping=make_review_pack([t],rows)
    assert len(mapping)==2 and all('arm' not in item and 'correct' not in item for item in pack['items'])
    page=review_html(pack)
    assert '</script><script>alert' not in page and 'review_seconds' in page
