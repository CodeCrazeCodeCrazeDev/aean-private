"""Integrity checks and descriptive metrics for actual paired review logs.

Extends reporting without changing the frozen v1 decision criteria or opening
reserved task inputs. It is an audit of recorded times, not human authentication.
"""
from datetime import datetime
import statistics

from .review_contract import compare_reviews


def _time(value):
    try:t=datetime.fromisoformat(value.replace('Z','+00:00'))
    except (ValueError,TypeError,AttributeError) as exc:raise ValueError('record timezone-aware start/end times') from exc
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError('recorded timezone required')
    return t


def audit_reviews(protocol,records,*,implementation_hash):
    base=compare_reviews(protocol,records,implementation_hash=implementation_hash)
    pairs={}; issues=[]
    for r in records:
        key=(r['task_id'],r['arm']); pairs[key]=r
        try:
            start,end=_time(r.get('started_at')),_time(r.get('ended_at'))
            if end<start or r['review_seconds']>(end-start).total_seconds()+.001:
                issues.append(dict(task_id=r['task_id'],arm=r['arm'],reason='active review time exceeds recorded interval'))
        except ValueError as exc:
            issues.append(dict(task_id=r['task_id'],arm=r['arm'],reason=str(exc)))
        if r['correct'] and r['abstained']!=r['should_abstain']:
            issues.append(dict(task_id=r['task_id'],arm=r['arm'],reason='correctness contradicts abstention label'))
    for ident in protocol['tasks']:
        h=pairs.get((ident,'human_unassisted'));a=pairs.get((ident,'aean_assisted'))
        if h and a and h['reviewer']==a['reviewer']:
            try:
                if _time(h.get('ended_at'))>_time(a.get('started_at')):
                    issues.append(dict(task_id=ident,reason='same reviewer saw assistance before completing unassisted review'))
            except ValueError:pass # already reported above
    def summarize(rows):
        n=len(rows)
        return dict(n=n,correctness=sum(r['correct'] for r in rows)/n if n else None,
                    unsupported_claims={severity:sum(r['unsupported_claims'].count(severity) for r in rows) for severity in ('minor','material','critical')},
                    appropriate_abstentions=sum(r['abstained'] and r['should_abstain'] for r in rows),
                    unnecessary_abstentions=sum(r['abstained'] and not r['should_abstain'] for r in rows),
                    missed_abstentions=sum(not r['abstained'] and r['should_abstain'] for r in rows),
                    actual_review_seconds=sum(r['review_seconds'] for r in rows) if n else None,
                    median_runtime_seconds=statistics.median(r['runtime_seconds'] for r in rows) if n else None,
                    new_spending=sum(r['new_spending'] for r in rows) if n else None)
    by_split={split:{arm:summarize([r for r in records if r['arm']==arm and protocol['tasks'][r['task_id']]['split']==split])
                     for arm in ('human_unassisted','aean_assisted')} for split in ('dev','reserved')}
    return dict(schema='aean-review-measurement-audit-v1',frozen_v1_result=base,
                measurement_issues=issues,measurement_integrity='invalid' if issues else 'incomplete' if base['missing'] else 'consistent',
                ready_for_acceptance=base['accepted'] and not issues,by_split=by_split,
                note='timestamps and identity are recorded attestations, not independently authenticated human presence')
