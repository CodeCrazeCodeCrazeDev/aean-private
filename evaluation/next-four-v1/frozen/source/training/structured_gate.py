"""Admit reviewed advisor and trajectory snapshots, never raw unreviewed pairs.

Review records are operator attestations. They neither grant execution authority
nor establish source truth. Training consumes the bytes checked here, not a later
reread of a mutable source file.
"""
import json
import math
from collections import Counter

from .corpus_gate import load_reviewed_corpus,_date,digest
from .data_hygiene import fingerprint,_shingles


def _text(value,name):
    if not isinstance(value,str) or not value.strip():raise ValueError(name+' requires text')
    return value


def _number(value):
    return type(value) in (int,float) and math.isfinite(value)


def flat_state(value):
    if hasattr(value,'detach'):value=value.detach().cpu().tolist()
    while isinstance(value,list) and len(value)==1 and isinstance(value[0],list):value=value[0]
    if not isinstance(value,list) or len(value)!=19 or not all(_number(v) for v in value):
        raise ValueError('advisor state requires 19 finite numeric fields')
    return value


def _screen(text,protected):
    if fingerprint(text) in set(protected['exact']) or {digest(list(g)) for g in _shingles(text,protected['width'])}&set(protected['shingles']):
        raise PermissionError('structured record overlaps protected evaluation material')


def load_reviewed_records(manifest,*,purpose,only_path=None):
    if purpose not in ('advisor','trajectory'):raise ValueError('advisor or trajectory purpose required')
    accepted=[];duplicates=[];seen=set();ids=set()
    def validate(texts,protected,owner,now):
        for text in texts:
            for line in text.splitlines():
                if not line.strip():continue
                r=json.loads(line)
                if not isinstance(r,dict):raise ValueError('one record object per JSONL line required')
                ident=_text(r.get('id'),'record id')
                if ident in ids:raise ValueError('duplicate training record ID')
                ids.add(ident)
                if r.get('venture_id')!=owner:raise PermissionError('foreign training record')
                if r.get('status')!='active' or r.get('training_use_allowed') is not True or r.get('consent_status') not in ('active','public_licensed'):
                    raise PermissionError('record use not currently permitted')
                if not _date(r.get('observed_at'))<=now<_date(r.get('valid_until')):
                    raise PermissionError('record expired or not yet available')
                if r.get('basis') not in ('observed','reported','simulated'):
                    raise ValueError('explicit observed/reported/simulated basis required')
                _text(r.get('source'),'record source')
                if purpose=='advisor':
                    teacher=_text(r.get('teacher_id'),'teacher id');review=r.get('independent_review') or {}
                    if not isinstance(review,dict) or review.get('reviewer') in (None,'',teacher) or review.get('verdict')!='supported':
                        raise PermissionError('teacher output requires independent support review')
                    _text(review.get('reviewer'),'independent reviewer')
                    _text(review.get('source'),'independent review source')
                    if not isinstance(review.get('evidence_ids'),list) or not review['evidence_ids'] or not all(isinstance(x,str) and x for x in review['evidence_ids']):
                        raise PermissionError('review must identify checked evidence')
                    if not _date(review.get('reviewed_at'))<=now<_date(review.get('valid_until')):
                        raise PermissionError('teacher review expired or future dated')
                    report=_text(r.get('report'),'advisor report');_screen(report,protected)
                    body=dict(state=flat_state(r.get('state')),report=report)
                else:
                    episode=r.get('episode')
                    if not isinstance(episode,dict) or not isinstance(episode.get('steps'),list) or len(episode['steps'])<2:
                        raise ValueError('trajectory requires at least two observed steps')
                    for step in episode['steps']:
                        if not isinstance(step,dict) or not isinstance(step.get('obs'),dict):raise ValueError('step observations required')
                        if type(step.get('action')) is not int or not 0<=step['action']<=10:raise ValueError('invalid trajectory action')
                        if not isinstance(step.get('params'),list) or len(step['params'])!=4 or not all(_number(v) for v in step['params']):raise ValueError('four finite action parameters required')
                        if not _number(step.get('reward')):raise ValueError('finite reward required; missing is not zero')
                        if any(step['obs'].get(k) is not None and not _number(step['obs'][k]) for k in ('cash','revenue','burn','share')):
                            raise ValueError('cash, revenue, burn and share must be scalar numbers or unknown')
                        for value in step['obs'].values():
                            if value is None:continue
                            values=value if isinstance(value,list) else [value]
                            if not all(_number(v) for v in values):raise ValueError('nonfinite or untyped observation')
                    if episode.get('meta',{}).get('source')=='sec-edgar' and (
                        episode.get('outcome',{}).get('died') is not None or any(not s.get('known_at') or not s.get('facts') or 'action_basis' not in s for s in episode['steps'])):
                        raise ValueError('legacy SEC trajectory lacks as-of provenance')
                    _screen(json.dumps(episode,sort_keys=True,ensure_ascii=False),protected)
                    body=episode
                key=digest(body)
                if key in seen:duplicates.append(ident);continue
                seen.add(key);accepted.append(dict(r,content=body,content_sha256=key))
        if not accepted:raise PermissionError('no reviewed structured records')
    _,receipt=load_reviewed_corpus(manifest,purpose=purpose,only_path=only_path,validate_texts=validate)
    receipt.update(record_ids=[r['id'] for r in accepted],record_sha256=[r['content_sha256'] for r in accepted],
                   duplicate_record_ids=duplicates,basis_counts=dict(Counter(r['basis'] for r in accepted)))
    return accepted,receipt


def recheck_review(manifest,*,purpose,receipt,only_path=None):
    _,current=load_reviewed_records(manifest,purpose=purpose,only_path=only_path)
    for key in ('review_sha256','payload_sha256','record_sha256','record_ids'):
        if current[key]!=receipt[key]:raise PermissionError('training review changed during the run; discard the incomplete candidate')
