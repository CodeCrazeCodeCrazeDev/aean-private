"""Synthetic measurement-integrity fixtures; no records of real human work."""
from datetime import datetime,timedelta,timezone
from eval.review_measurements import audit_reviews
from test_staged_measurement import protocol,review


def records(p):
    rows=[];base=datetime(2026,11,9,tzinfo=timezone.utc)
    for i,ident in enumerate(p['tasks']):
        for arm,offset in [('human_unassisted',0),('aean_assisted',20)]:
            r=review(p,ident,arm);start=base+timedelta(seconds=i*40+offset)
            r.update(started_at=start.isoformat(),ended_at=(start+timedelta(seconds=r['review_seconds'])).isoformat())
            rows.append(r)
    return rows


def test_empty_human_measurements_remain_unknown():
    r=audit_reviews(protocol(),[],implementation_hash='a'*64)
    assert r['measurement_integrity']=='incomplete' and not r['ready_for_acceptance']
    assert r['by_split']['reserved']['aean_assisted']['actual_review_seconds'] is None


def test_paired_measurements_keep_split_and_severity_visible():
    p=protocol();rows=records(p);rows[-1]['unsupported_claims']=['minor','material']
    r=audit_reviews(p,rows,implementation_hash='a'*64)
    assert r['measurement_integrity']=='consistent' and r['ready_for_acceptance']
    assert r['by_split']['reserved']['aean_assisted']['unsupported_claims']==dict(minor=1,material=1,critical=0)
    assert r['by_split']['dev']['human_unassisted']['actual_review_seconds']==100


def test_impossible_timing_and_assistance_exposure_cannot_pass():
    p=protocol();rows=records(p)
    rows[0]['ended_at']=rows[0]['started_at']
    r=audit_reviews(p,rows,implementation_hash='a'*64)
    assert not r['ready_for_acceptance'] and r['measurement_integrity']=='invalid'
    rows=records(p);rows[1]['started_at']='2026-11-08T00:00:00+00:00'
    r=audit_reviews(p,rows,implementation_hash='a'*64)
    assert any('same reviewer' in i['reason'] for i in r['measurement_issues'])


def test_correctness_cannot_contradict_abstention_label():
    p=protocol();rows=records(p);rows[0]['abstained']=True
    r=audit_reviews(p,rows,implementation_hash='a'*64)
    assert not r['ready_for_acceptance']
    assert any('abstention label' in i['reason'] for i in r['measurement_issues'])
