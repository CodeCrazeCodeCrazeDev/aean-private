"""Synthetic regressions for stages 1–2; no claim of language fluency."""
from datetime import datetime, timezone, timedelta

import pytest

from ops.intake import parse_answer, monthly_amount, weekly_frequency
from ops.fact_extractor import extract_facts
from ops.input_understanding import (resolve_relative_date, match_entities,
                                    parse_markdown_table, language_profile)
from ops.knowledge_ops import supports_claim, propagate_correction, propagate_deletion


@pytest.mark.parametrize('text,value,period,currency', [
    ('KES 1,200.50 per day',1200.50,'day','KES'),
    ('USD 10 per month, actually KES 200 per week',200,'week','KES'),
    ('KES 20 per week; correction: 25 per day',25,'day','KES'),
    ('KES 1200 per year',1200,'year','KES'),
])
def test_money_keeps_complete_quantity(text,value,period,currency):
    field = parse_answer('wtp',text,default_currency=None)
    assert (field['value'],field['period'],field['currency']) == (value,period,currency)
    assert field['raw'] == text


@pytest.mark.parametrize('text,period,value',[
    ('8 calls per day, actually 2 calls per week','week',2),
    ('4 calls per week; correction: 3 per month','month',3),
    ('52 calls per year','year',52),
])
def test_frequency_correction_replaces_period(text,period,value):
    f=parse_answer('frequency',text)
    assert (f['value'],f['period']) == (value,period)


@pytest.mark.parametrize('text',['KES 1,20','KES 12,34','KES 1.2.3'])
def test_malformed_amount_not_accepted(text):
    assert parse_answer('wtp',text)['status'] not in ('answered','zero')


def test_unknown_zero_refusal_and_conversion():
    assert parse_answer('frequency',"I don't know, perhaps zero")['value'] is None
    assert parse_answer('wtp','rather not answer')['status']=='refused'
    assert parse_answer('wtp','zero')['value']==0
    assert monthly_amount({'value':12,'period':'day'})==365
    assert weekly_frequency({'value':52,'period':'year'})==1
    assert monthly_amount({'value':12,'period':None}) is None
    assert weekly_frequency({'value':12,'period':'fortnight'}) is None
    assert parse_answer('wtp','KES 10 per week or per month')['status']=='ambiguous'


def test_fact_decimals_short_zero_currency_and_dates():
    fs=extract_facts('KES 1,200.50 per week. None. 0 calls.', 'owner', 0, 's', 0)
    assert len(fs)==3 and fs[0]['extracted_at']==0
    money=next(q for q in fs[0]['quantities'] if q['kind']=='currency')
    assert (money['value'],money['currency'],money['period'])==(1200.5,'KES','week')
    assert fs[1]['observed_zero'] and fs[2]['observed_zero']
    assert all(f['basis']=='reported_by_source' for f in fs)


@pytest.mark.parametrize('text',[
    'We have no shows every week.', 'Nonetheless we have five calls.',
    "I don't know whether there were no calls.", 'Our no-show rate is unknown.',
])
def test_not_a_reported_zero(text):
    assert not extract_facts(text,'owner',1)[0]['observed_zero']


def test_repeated_observation_is_not_same_record():
    a=extract_facts('8 calls per week.','owner',1,'a')[0]
    b=extract_facts('8 calls per week.','owner',2,'a')[0]
    replay=extract_facts('8 calls per week.','owner',1,'a')[0]
    assert a['content_hash']==b['content_hash'] and a['fact_id']!=b['fact_id']
    assert a['fact_id']==replay['fact_id']


def test_dates_require_recorded_timezone_and_iso_week():
    with pytest.raises(ValueError): resolve_relative_date('yesterday',datetime(2026,11,8))
    nairobi=timezone(timedelta(hours=3))
    recorded=datetime(2026,11,8,22,tzinfo=timezone.utc)
    assert resolve_relative_date('yesterday',recorded,nairobi)['resolved']=='2026-11-08'
    assert resolve_relative_date('this Friday',datetime(2026,11,8,tzinfo=nairobi),nairobi)['resolved']=='2026-11-06'


def test_entities_do_not_merge_ambiguous_or_partial_names():
    reg={'Acme-Shop':{'id':'one'}, 'ACME SHOP':{'id':'two'}, 'Joann':{'id':'three'}}
    collision, substring=match_entities(['acme shop','ann'],reg)
    assert collision['ambiguous'] and collision['match'] is None
    assert substring['match'] is None and substring['candidates']==[]
    assert match_entities(['École'],{'École':{'id':'four'}})[0]['match']['id']=='four'


def test_table_structure_footnotes_and_unsafe_rows():
    t=parse_markdown_table('| Name | Cost |\n|---|---|\n| A\\|B | KES 20[^a] |\n\n[^a]: Per week\n\n| Other |\n|---|\n| row |')
    assert t['rows']==[{'Name':'A|B','Cost':'KES 20[^a]'}]
    assert t['footnote_definitions']=={'a':'Per week'} and t['footnotes']==['a']
    assert not parse_markdown_table('| X | X |\n|---|---|\n|1|2|')['usable']
    assert not parse_markdown_table('| X | Y |\n|---|---|\n|1|')['usable']


@pytest.mark.parametrize('text,expected',[
    ('I miss calls per week','english'),('biashara yangu na wateja sana','kiswahili'),
    ('My biashara misses calls kwa wiki','mixed'),('这是一个业务','unknown'),('', 'unknown'),
])
def test_small_language_fixture_set(text,expected):
    assert language_profile(text)['language']==expected


@pytest.mark.parametrize('passage,claim',[
    ('8 owners paid KES 20 per week','80 owners paid KES 20 per week'),
    ('Owners paid KES 20 per day','Owners paid KES 20 per month'),
    ('Owners may pay KES 20','Owners pay KES 20'),
    ('Alice paid Bob','Bob paid Alice'),
    ('Eight owners said callbacks helped','Callbacks cause increased revenue'),
])
def test_word_overlap_is_never_semantic_verification(passage,claim):
    r=supports_claim(passage,claim)
    assert not r['supports'] and r['verification_status']=='unverified'


def test_attribution_is_not_truth():
    r=supports_claim('Owners miss calls.','owners miss calls')
    assert r['supports'] and r['verdict']=='attributed_statement'
    assert r['verification_status']=='unverified'


def test_transitive_correction_and_deletion_with_cycle():
    deps={'a':['e','c'],'b':['a'],'c':['b'],'other':['f']}
    assert propagate_correction(deps,'e')==['a','b','c']
    facts=[{'fact_id':'a','source_id':'already_deleted'}, {'fact_id':'b','evidence_ids':['a']},
           {'fact_id':'c','depends_on':['b']}, {'fact_id':'other'}]
    r=propagate_deletion(facts,['already_deleted'])
    assert r['purge']==['a','already_deleted','b','c'] and r['kept']==['other']
