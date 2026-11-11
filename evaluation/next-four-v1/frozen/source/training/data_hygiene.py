"""Offline dataset preflight, not authority to train or proof of lawful use.

No downloads, training, or raw private text in reports. Caller-supplied source
and reviewer records must be checked by the operator before any later training.
"""
import hashlib
import json
import re
import unicodedata


def canonical(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def fingerprint(text):
    return hashlib.sha256(canonical(text).encode('utf-8')).hexdigest()


def _shingles(text, width):
    words=re.findall(r'\w+',canonical(text))
    return {tuple(words[i:i+width]) for i in range(max(0,len(words)-width+1))}


def preflight(records, evaluation_texts, *, venture_id, shingle_width=8):
    """Partition records by explicit metadata, exact duplicates and eval overlap.

    This conservative screen detects normalized copies and contiguous phrase
    overlap, not all paraphrases. It fails closed on missing provenance and use
    permission. It does not mutate, delete or admit records into a trainer.
    """
    if isinstance(shingle_width,bool) or not isinstance(shingle_width,int) or shingle_width<3:
        raise ValueError('shingle_width must be an integer >= 3')
    eval_hashes={fingerprint(t) for t in evaluation_texts}
    eval_grams=set().union(*(_shingles(t,shingle_width) for t in evaluation_texts)) if evaluation_texts else set()
    seen={}; ids=set(); rows=[]
    for r in records:
        ident=r.get('id')
        if not isinstance(ident,str) or not ident or ident in ids:
            raise ValueError('unique nonempty dataset record IDs required')
        ids.add(ident); reasons=[]; text=r.get('text')
        if not isinstance(text,str) or not text.strip():
            reasons.append('missing_text'); text=''
        digest=fingerprint(text)
        required=('source','license','retrieved_at','transformations')
        if any(k not in r for k in required) or any(not r.get(k) for k in ('source','license','retrieved_at')):
            reasons.append('missing_provenance')
        if not isinstance(r.get('transformations'),list):reasons.append('invalid_transformations')
        if r.get('venture_id')!=venture_id:reasons.append('foreign_owner')
        if r.get('training_use_allowed') is not True:reasons.append('training_use_not_recorded')
        if r.get('consent_status') not in ('active','public_licensed'):reasons.append('consent_not_current')
        if r.get('status','active')!='active':reasons.append('source_not_active')
        if digest in eval_hashes or _shingles(text,shingle_width) & eval_grams:
            reasons.append('evaluation_overlap')
        if r.get('teacher_id'):
            review=r.get('independent_review') or {}
            if (review.get('reviewer') in (None,'',r['teacher_id']) or
                review.get('verdict')!='supported' or not review.get('evidence_ids')):
                reasons.append('teacher_output_not_independently_reviewed')
        duplicate=seen.get(digest)
        if duplicate:reasons.append('normalized_duplicate')
        # Quarantined records must not suppress later eligible copies.
        if not reasons:seen[digest]=ident
        rows.append(dict(id=ident,sha256=digest,eligible_for_review=not reasons,
                         duplicate_of=duplicate,reasons=reasons))
    return dict(schema='aean-data-preflight-v1',venture_id=venture_id,records=rows,
                eligible_ids=[r['id'] for r in rows if r['eligible_for_review']],
                evaluation_fingerprints=sorted(eval_hashes),shingle_width=shingle_width,
                training_authorized=False,new_spending=0,
                limitation='metadata and lexical screening only; no paraphrase guarantee')


def training_manifest(*, seed, config, dataset_report, parent_checkpoint_sha256=None):
    """Reproducible proposal metadata. Does not claim a completed training run."""
    if isinstance(seed,bool) or not isinstance(seed,int):raise ValueError('integer seed required')
    raw=json.dumps(config,sort_keys=True,allow_nan=False)
    return dict(schema='aean-training-proposal-v1',status='not_run',seed=seed,config=config,
                config_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                dataset_sha256=hashlib.sha256(json.dumps(dataset_report,sort_keys=True,allow_nan=False).encode()).hexdigest(),
                parent_checkpoint_sha256=parent_checkpoint_sha256,training_steps=0,new_spending=0)
