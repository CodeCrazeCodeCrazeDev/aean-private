"""Small offline measurements; callers supply real outputs, never assumed skill."""
from collections import Counter, defaultdict
import math
import time


def tokenizer_coverage(tokenizer, samples):
    rows=[]
    for sample in samples:
        text=sample['text']; start=time.perf_counter()
        ids=tokenizer.encode(text); decoded=tokenizer.decode(ids)
        rows.append(dict(id=sample['id'],language=sample.get('language','unknown'),
                         tokens=len(ids),utf8_bytes=len(text.encode('utf-8')),
                         exact_roundtrip=decoded==text,seconds=time.perf_counter()-start))
    return dict(rows=rows,exact_roundtrip_rate=sum(r['exact_roundtrip'] for r in rows)/len(rows) if rows else None,
                limitation='encoding coverage is not language understanding')


def probability_calibration(rows, *, bins=5):
    """Per-head reliability bins and Brier score; duplicate outcomes are rejected."""
    if type(bins) is not int or bins<1:raise ValueError('positive integer bins required')
    ids=set(); grouped=defaultdict(list)
    for r in rows:
        ident=(r['head'],r['outcome_id'])
        if ident in ids:raise ValueError('one prediction per head and outcome')
        ids.add(ident); p=r['probability']; y=r['outcome']
        if type(p) not in (int,float) or not math.isfinite(p) or not 0<=p<=1 or type(y) not in (int,bool) or y not in (0,1):
            raise ValueError('finite probability and binary observed outcome required')
        if r.get('basis')!='observed':raise ValueError('simulated outcomes must use a separate simulation report')
        grouped[r['head']].append(r)
    report={}
    for head,data in grouped.items():
        buckets=[]
        for i in range(bins):
            b=[r for r in data if min(int(r['probability']*bins),bins-1)==i]
            buckets.append(dict(lower=i/bins,upper=(i+1)/bins,n=len(b),
                mean_probability=sum(r['probability'] for r in b)/len(b) if b else None,
                observed_rate=sum(r['outcome'] for r in b)/len(b) if b else None))
        report[head]=dict(n=len(data),brier=sum((r['probability']-r['outcome'])**2 for r in data)/len(data),bins=buckets)
    return report


def expert_specialization(rows):
    """Routing/domain association, not proof that experts improve answers.

    Use untouched, domain-labelled records for each checkpoint. This diagnostic
    must be paired with ablation quality measurements before claiming usefulness.
    """
    counts=Counter(); domains=Counter(); experts=Counter(); ids=set()
    for r in rows:
        if r['id'] in ids:raise ValueError('duplicate routing record')
        ids.add(r['id']); d,e=r['domain'],r['expert']
        counts[d,e]+=1; domains[d]+=1; experts[e]+=1
    n=len(rows)
    mi=sum((c/n)*math.log((c*n)/(domains[d]*experts[e])) for (d,e),c in counts.items()) if n else None
    return dict(n=n,mutual_information_nats=mi,expert_counts=dict(experts),domain_counts=dict(domains),
                useful_specialization='unmeasured; needs matched quality ablation')


def context_degradation(evaluate_fn, cases, lengths):
    """Evaluate the same tasks at each context length; never train or tune here.

    evaluate_fn(case, length) must construct the declared context and return a
    boolean correctness result. The caller owns independent answer checking.
    """
    if any(type(n) is not int or n<=0 for n in lengths):raise ValueError('positive context lengths required')
    if len(set(c['id'] for c in cases))!=len(cases):raise ValueError('duplicate task')
    rows=[]
    for length in lengths:
        for case in cases:
            start=time.perf_counter(); result=evaluate_fn(case,length)
            if type(result) is not bool:raise ValueError('independent boolean correctness result required')
            rows.append(dict(task_id=case['id'],context_length=length,correct=result,seconds=time.perf_counter()-start))
    return dict(rows=rows,accuracy_by_length={str(n):sum(r['correct'] for r in rows if r['context_length']==n)/len(cases) if cases else None for n in lengths})
