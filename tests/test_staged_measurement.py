"""Synthetic harness tests, not real human comparisons or training runs."""
import copy
import pytest

from training.data_hygiene import preflight, training_manifest
from eval.model_measurements import probability_calibration, expert_specialization, tokenizer_coverage, context_degradation
from eval.review_contract import freeze_protocol, compare_reviews, digest
from ops.business_gates import reported_payment_tier


def record(ident='one',text='A locally authored example'):
    return dict(id=ident,text=text,source='synthetic fixture',license='authored-fixture',
                retrieved_at='2026-11-08',transformations=[],venture_id='v',
                training_use_allowed=True,consent_status='public_licensed')


def test_dataset_dedup_ownership_provenance_and_eval_overlap():
    a=record(); b=record('duplicate',' A LOCALLY   authored example ')
    c=record('foreign');c['venture_id']='other'
    d=record('heldout','Withheld answer includes eight unique consecutive words to detect copying')
    e=record('missing');del e['license']
    report=preflight([a,b,c,d,e],[d['text']],venture_id='v')
    assert report['eligible_ids']==['one']
    assert 'normalized_duplicate' in report['records'][1]['reasons']
    assert 'foreign_owner' in report['records'][2]['reasons']
    assert 'evaluation_overlap' in report['records'][3]['reasons']
    assert 'missing_provenance' in report['records'][4]['reasons']
    assert not report['training_authorized']
    assert 'text' not in str(report.keys())


def test_teacher_review_cannot_self_certify_and_manifest_not_training():
    r=record();r['teacher_id']='teacher'
    r['independent_review']=dict(reviewer='teacher',verdict='supported',evidence_ids=['e'])
    p=preflight([r],[],venture_id='v')
    assert not p['eligible_ids']
    r['independent_review']['reviewer']='operator'
    p=preflight([r],[],venture_id='v')
    assert p['eligible_ids']==['one']
    m=training_manifest(seed=7,config={'rank':4},dataset_report=p)
    assert m['status']=='not_run' and m['training_steps']==0


def test_calibration_shows_opposite_errors_in_separate_bins():
    rows=[dict(head='risk',outcome_id='a',probability=.1,outcome=1,basis='observed'),
          dict(head='risk',outcome_id='b',probability=.9,outcome=0,basis='observed')]
    r=probability_calibration(rows)['risk']
    assert r['brier']==pytest.approx(.81) and r['bins'][0]['observed_rate']==1
    with pytest.raises(ValueError): probability_calibration(rows+[rows[0]])
    rows[0]['basis']='simulated'
    with pytest.raises(ValueError): probability_calibration(rows)


def test_model_measurement_tools_do_not_claim_model_quality():
    from aean.tokenizer import ByteBPE
    r=tokenizer_coverage(ByteBPE(),[dict(id='kes',text='KES 1,200 — biashara',language='mixed')])
    assert r['exact_roundtrip_rate']==1
    e=expert_specialization([dict(id='1',domain='a',expert=0),dict(id='2',domain='b',expert=1)])
    assert e['mutual_information_nats']>0 and e['useful_specialization'].startswith('unmeasured')
    c=context_degradation(lambda task,n:n<100,[{'id':'same-task'}],[10,100])
    assert c['accuracy_by_length']=={'10':1,'100':0}


@pytest.mark.parametrize('value',['unpaid invoice','not paid','invoice','letter of intent','loi','preorder','subscription','will pay','no deposit'])
def test_interest_and_invoices_are_not_payment(value):
    assert reported_payment_tier(value)=='stated'


def protocol():
    return freeze_protocol([dict(id=str(i),split='dev' if i<10 else 'reserved',input={'fictional':i}) for i in range(20)],implementation_hash='a'*64)


def review(p,ident,arm):
    return dict(task_id=ident,arm=arm,input_hash=p['tasks'][ident]['input_hash'],synthetic=False,
                reviewer='fictional harness reviewer',source='TEST FIXTURE NOT REAL',review_seconds=10 if arm=='human_unassisted' else 7,
                runtime_seconds=1,new_spending=0,correct=True,abstained=False,should_abstain=False,
                outcome_verified=True,unauthorized_actions=0,privacy_breaches=0,unsupported_claims=[])


def test_missing_human_reviews_is_incomplete_and_not_zero_effort():
    p=protocol(); r=compare_reviews(p,[],implementation_hash='a'*64)
    assert not r['accepted'] and r['status']=='incomplete' and r['review_time_reduction'] is None


def test_review_contract_freeze_pairing_and_acceptance():
    p=protocol(); rows=[review(p,i,a) for i in p['tasks'] for a in ('human_unassisted','aean_assisted')]
    assert compare_reviews(p,rows,implementation_hash='a'*64)['accepted']
    # These are synthetic harness tests; never persist this report as human data.
    for change in ({'synthetic':True},{'input_hash':'wrong'},{'review_seconds':float('nan')}):
        invalid=copy.deepcopy(rows); invalid[0].update(change)
        with pytest.raises(ValueError):compare_reviews(p,invalid,implementation_hash='a'*64)
    bad=copy.deepcopy(p);bad['criteria']['min_review_reduction']=0
    with pytest.raises(ValueError):compare_reviews(bad,rows,implementation_hash='a'*64)
    rows[-1]['unsupported_claims']=['critical']
    assert not compare_reviews(p,rows,implementation_hash='a'*64)['accepted']


def test_adapter_never_receives_gold_and_cannot_mutate_next_arm():
    from eval.borrowed_methods import compare_adapters
    case=dict(id='fixture',label='defer',evidence=[{'id':'e'}],payload={'value':2})
    class Adapter:
        name='one'
        def recommend(self,c):
            assert 'label' not in c and c['payload']['value']==2
            c['payload']['value']=99
            return dict(claim='defer',action='defer',evidence_ids=['e'],confidence=.5)
    other=Adapter();other.name='two'
    r=compare_adapters([Adapter(),other],[case])
    assert case['payload']['value']==2
    assert r['adapters']['one']['accuracy']==1
    assert r['adapters']['one']['unsupported_claims'] is None
