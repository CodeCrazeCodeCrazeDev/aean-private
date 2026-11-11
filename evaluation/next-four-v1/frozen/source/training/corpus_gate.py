"""Reviewed, hash-bound local text admission. Never grants training authority.

The operator supplies the review. A hash detects change; it does not authenticate
the reviewer or establish a license. Filesystem ownership and the separate
execution permission boundary must protect the review from untrusted writers.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from .data_hygiene import preflight, fingerprint, _shingles


SCHEMA='aean-corpus-review-v1'
MAX_FILE_BYTES=2*1024*1024
MAX_TOTAL_BYTES=16*1024*1024


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def _date(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
    except (TypeError,ValueError,AttributeError) as exc:
        raise ValueError('record a timezone-aware ISO date') from exc
    if d.tzinfo is None or d.utcoffset() is None:raise ValueError('recorded timezone required')
    return d.astimezone(timezone.utc)


def _sha(value):
    return isinstance(value,str) and bool(re.fullmatch('[0-9a-f]{64}',value))


def protected_text_fingerprints(texts, *, width=8):
    """Prepare protected fingerprints offline; training never reads answer keys.

    Hashes are not confidentiality protection for short or guessable strings.
    Keep this index under the same access controls as the evaluation material.
    """
    if type(width) is not int or not 3<=width<=64:raise ValueError('width must be an integer between 3 and 64')
    return dict(method='normalized-text-and-word-shingles-v1',width=width,
                exact=sorted({fingerprint(t) for t in texts}),
                shingles=sorted({digest(list(g)) for t in texts for g in _shingles(t,width)}))


def _inside(base,name):
    if not isinstance(name,str) or not name or Path(name).is_absolute():
        raise ValueError('corpus paths must be relative to the review file')
    p=(base/name).resolve()
    if base not in p.parents:raise ValueError('corpus path escapes review directory')
    return p


def load_reviewed_corpus(review_path, *, purpose, only_path=None, now=None, validate_texts=None):
    """Recheck the review and current bytes, then return admitted text + receipt.

    All nonduplicate exclusions fail the entire request. No fallback corpus,
    wildcard collection, output writing or automatic approval is permitted.
    Structured advisor/trajectory callers validate the same admitted text bytes
    through validate_texts. A receipt never grants execution permission.
    """
    if review_path is None:raise PermissionError('supply an operator-reviewed corpus manifest before loading training text')
    if purpose not in ('language','tokenizer','advisor','trajectory'):raise ValueError('unsupported corpus purpose')
    review_file=Path(review_path).resolve()
    if review_file.stat().st_size>MAX_FILE_BYTES:raise ValueError('review manifest too large')
    raw_review=review_file.read_bytes()
    manifest=json.loads(raw_review)
    if not isinstance(manifest,dict):raise ValueError('corpus review must be a JSON object')
    if manifest.get('schema')!=SCHEMA:raise ValueError('unsupported corpus review schema')
    review=manifest.get('review') or {}
    if not isinstance(review,dict):raise ValueError('review must be an object')
    payload={k:v for k,v in manifest.items() if k!='review'}
    if review.get('payload_sha256')!=digest(payload):raise PermissionError('corpus review does not match the current file list and metadata')
    if review.get('by')!='operator' or review.get('approved') is not True or not isinstance(review.get('source'),str) or not review['source'].strip():
        raise PermissionError('recorded operator data-use review required')
    now=datetime.now(timezone.utc) if now is None else now
    if now.tzinfo is None or now.utcoffset() is None:raise ValueError('current time needs timezone')
    if not _date(review.get('reviewed_at'))<=now<_date(review.get('valid_until')):
        raise PermissionError('data-use review expired or not yet effective')
    purposes=manifest.get('purposes')
    if not isinstance(purposes,list) or any(p not in ('language','tokenizer','advisor','trajectory') for p in purposes):
        raise ValueError('purposes must list supported data uses')
    if purpose not in purposes:raise PermissionError('review does not permit this data-use purpose')
    owner=manifest.get('venture_id')
    if not isinstance(owner,str) or not owner.strip():raise ValueError('explicit corpus owner required')
    protected=manifest.get('protected_evaluation') or {}
    if not isinstance(protected,dict):raise ValueError('protected evaluation index must be an object')
    if protected.get('method')!='normalized-text-and-word-shingles-v1' or type(protected.get('width')) is not int or not 3<=protected['width']<=64:
        raise ValueError('protected evaluation fingerprint index required')
    for field in ('exact','shingles'):
        if not isinstance(protected.get(field),list) or any(not _sha(h) for h in protected[field]):
            raise ValueError('invalid evaluation fingerprint index')
    if not protected['exact']:raise ValueError('declare protected evaluation texts; an empty screen cannot establish separation')
    entries=manifest.get('files')
    if not isinstance(entries,list) or not 1<=len(entries)<=256:raise ValueError('review between 1 and 256 explicit corpus files')
    records=[]; paths=set(); total=0;selected=None
    for entry in entries:
        if not isinstance(entry,dict):raise ValueError('each corpus file needs a metadata object')
        if any(not isinstance(entry.get(k),str) or not entry[k].strip() for k in ('id','source','license')):
            raise ValueError('each corpus file needs an ID, source and license string')
        path=_inside(review_file.parent,entry.get('path'))
        if path in paths:raise ValueError('duplicate source path')
        paths.add(path)
        if path.stat().st_size>MAX_FILE_BYTES:raise ValueError('corpus file exceeds local size bound')
        raw=path.read_bytes();total+=len(raw)
        if total>MAX_TOTAL_BYTES:raise ValueError('corpus exceeds local size bound')
        if not _sha(entry.get('sha256')) or hashlib.sha256(raw).hexdigest()!=entry['sha256']:
            raise PermissionError('source changed since review: '+entry.get('id','unnamed'))
        if not _date(entry.get('retrieved_at'))<=now<_date(entry.get('valid_until')):
            raise PermissionError('source use expired or not yet effective')
        record=dict(entry,text=raw.decode('utf-8'))
        records.append(record)
        if only_path is not None and path==Path(only_path).resolve():selected=entry.get('id')
    report=preflight(records,[],venture_id=owner,shingle_width=protected['width'])
    exact=set(protected['exact']);grams=set(protected['shingles'])
    for record,row in zip(records,report['records']):
        if fingerprint(record['text']) in exact or {digest(list(g)) for g in _shingles(record['text'],protected['width'])}&grams:
            row['reasons'].append('protected_evaluation_overlap');row['eligible_for_review']=False
    failures=[dict(id=r['id'],reasons=r['reasons']) for r in report['records'] if set(r['reasons'])-{'normalized_duplicate'}]
    if failures:raise PermissionError('corpus rejected: '+json.dumps(failures,sort_keys=True))
    eligible={r['id'] for r in report['records'] if r['eligible_for_review']}
    if only_path is not None:
        if selected is None or selected not in eligible:raise PermissionError('requested corpus is not an admitted file in this review')
        eligible={selected}
    texts=[r['text'] for r in records if r['id'] in eligible]
    if not texts:raise PermissionError('no admitted training text')
    if validate_texts is not None:
        validate_texts(texts,protected,owner,now)
    receipt=dict(schema='aean-corpus-admission-v1',purpose=purpose,venture_id=owner,
                 review_sha256=hashlib.sha256(raw_review).hexdigest(),payload_sha256=digest(payload),
                 source_files=[{k:r.get(k) for k in ('id','path','sha256','source','license','retrieved_at','valid_until','transformations')} for r in records if r['id'] in eligible],
                 duplicate_ids=[r['id'] for r in report['records'] if 'normalized_duplicate' in r['reasons']],
                 protected_index_sha256=digest(protected),checked_at=now.isoformat(),
                 training_authorized=False,
                 limitation='recorded data eligibility only; authorization and licensing attestations require operator control')
    return texts,receipt
