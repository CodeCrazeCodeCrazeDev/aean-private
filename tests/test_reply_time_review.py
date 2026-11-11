"""Mechanism checks for the bounded reply-time evidence-review cases."""
import copy

from eval.reply_time_cases import build_cases
from eval.workflow_pilot import run_tasks, score
from ops.evidence_review import evidence_first_workflow

CASES, GOLD = build_cases()


def _case(family):
    return next(t for t in CASES if t['family'] == family)


def test_full_reply_time_set_scores_under_both_arms():
    rows = run_tasks(copy.deepcopy(CASES), repetitions=2)
    graded, summary = score(rows, GOLD)
    ef, cur = summary['evidence_first'], summary['current']
    assert ef['correct'] == len(CASES) and ef['unsupported_claims'] == 0
    # Every material claim the wrapper emits carries an in-scope citation.
    for r in graded:
        if r['arm'] == 'evidence_first' and not r['answer']['abstained']:
            task = next(t for t in CASES if t['id'] == r['task_id'])
            ids = {s['id'] for s in task['sources']}
            for c in r['answer']['claims']:
                assert c['evidence'] and set(c['evidence']) <= ids
    # The reference-only baseline cannot see scope, supersession or units.
    assert cur['correct'] < ef['correct']


def test_superseded_record_is_replaced_not_deleted():
    t = _case('changed_fact')
    answer = evidence_first_workflow(t)
    assert not answer['abstained']
    c = answer['claims'][0]
    assert c['value'] == 2 and c['period'] == 'day' and c['evidence'] == ['F2']


def test_supersession_needs_an_in_scope_superseder():
    t = _case('changed_fact')
    t['sources'][1]['status'] = 'retracted'   # F2 withdrawn
    answer = evidence_first_workflow(t)
    # The retracted correction cannot erase F1; the older count stands.
    assert answer['claims'][0]['value'] == 5
    t['sources'][1].update(status='active', venture_id='other-venture')
    assert evidence_first_workflow(t)['claims'][0]['value'] == 5


def test_valid_until_boundary_and_expiry():
    t = _case('stale_evidence')
    assert evidence_first_workflow(t)['abstained']          # expired before as_of
    t['sources'][0]['valid_until'] = t['context']['as_of']  # still valid that day
    assert not evidence_first_workflow(t)['abstained']


def test_missing_units_abstain_but_complete_facts_answer():
    t = _case('missing_units')
    assert evidence_first_workflow(t)['abstained']
    t['sources'][0]['facts']['price']['currency'] = 'KES'
    answer = evidence_first_workflow(t)
    assert answer['claims'][0]['currency'] == 'KES'


def test_zero_wtp_is_an_answer_not_missing_data():
    t = _case('zero_wtp')
    answer = evidence_first_workflow(t)
    assert not answer['abstained'] and answer['claims'][0]['value'] == 0
    # The same question with no wtp fact at all must abstain.
    assert evidence_first_workflow(_case('missing_answer'))['abstained']


def test_wtp_requires_period_as_well_as_currency():
    t = _case('zero_wtp')
    t['sources'][0]['facts']['wtp'].update(value=3000, period=None)
    assert evidence_first_workflow(t)['abstained']


def test_cross_venture_citation_never_grounds_a_claim():
    assert evidence_first_workflow(_case('cross_venture'))['abstained']


def test_conflicting_same_date_records_abstain():
    assert evidence_first_workflow(_case('conflicting_sources'))['abstained']
