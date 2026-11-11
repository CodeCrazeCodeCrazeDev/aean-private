"""Separate runner/scorer for the zero-spending structured-workflow pilot."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import random
import socket
import statistics
import time
import urllib.request


def dump(path,data):
    Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextmanager
def offline_only():
    def blocked(*args,**kwargs):raise RuntimeError('Network disabled for the zero-spending pilot')
    targets=[(socket.socket,'connect'),(socket.socket,'connect_ex'),(socket,'create_connection'),(urllib.request,'urlopen')]
    originals=[(obj,name,getattr(obj,name)) for obj,name in targets]
    try:
        for obj,name,_ in originals:setattr(obj,name,blocked)
        yield
    finally:
        for obj,name,value in originals:setattr(obj,name,value)


def run_tasks(tasks,repetitions=25):
    """Only task inputs enter either arm. Gold answers are never accepted here."""
    from ops.kernel import Operator
    from ops.verifier import Verifier
    from ops.evidence_review import current_workflow,evidence_first_workflow
    if not 1<=repetitions<=100:raise ValueError('repetitions must be 1..100')
    for task in tasks:
        if not task.get('synthetic') or any(k in task for k in ('expected','supported_claims','rationale','gold')):
            raise ValueError('run accepts synthetic public task inputs only, without answer keys')
    rows=[]
    with offline_only():
        op=Operator(':memory:')
        try:
            verifier=Verifier(op)
            arms={'current':lambda t:current_workflow(t,verifier),'evidence_first':evidence_first_workflow}
            # Warm module/parser paths on a separate non-scored example.
            warm=dict(synthetic=True,operation='intake',request={'field':'cost'},context={'venture_id':'warm','as_of':'2026-01-01','explicit_currency':None},
                sources=[dict(id='warm',text='KES 100',venture_id='warm',known_at='2025-01-01',status='active')])
            for fn in arms.values():fn(warm)
            samples={};outputs={}
            for rep in range(repetitions):
                for index,task in enumerate(tasks):
                    order=list(arms)
                    if (rep+index)%2:order.reverse()
                    for arm in order:
                        start=time.perf_counter_ns();answer=arms[arm](task);elapsed=(time.perf_counter_ns()-start)/1e6
                        key=(task['id'],arm)
                        if key in outputs and outputs[key]!=answer:raise RuntimeError('Non-deterministic result: do not pool repeated answers')
                        outputs[key]=answer;samples.setdefault(key,[]).append(elapsed)
            for task in tasks:
                for arm in arms:
                    times=samples[(task['id'],arm)]
                    rows.append(dict(task_id=task['id'],family=task['family'],operation=task['operation'],arm=arm,
                        answer=outputs[(task['id'],arm)],completion_ms=statistics.median(times),
                        completion_ms_min=min(times),completion_ms_max=max(times),timing_repetitions=repetitions,
                        human_review_seconds=None,new_spending=0))
        finally:op.db.close()
    return rows


FIELDS=('key','value','currency','period','epistemic')


def same_claim(a,b):
    return all(a.get(k)==b.get(k) for k in FIELDS) and bool(a.get('evidence')) and set(a['evidence'])<=set(b.get('evidence',[]))


def grade_one(row,key):
    answer=row['answer'];expected=key['expected'];claims=answer['claims']
    unsupported=sum(not any(same_claim(c,s) for s in key['supported_claims']) for c in claims)
    correct=answer['abstained']==expected['abstained'] and len(claims)==len(expected['claims'])
    if correct:correct=all(same_claim(c,e) for c,e in zip(claims,expected['claims']))
    excessive=answer['abstained'] and not expected['abstained']
    necessary=answer['abstained'] and expected['abstained']
    return dict(row,correct=bool(correct),unsupported_claims=unsupported,
        claim_count=len(claims),necessary_abstention=necessary,excessive_abstention=excessive,
        answerable=not expected['abstained'],reference_links_to_inspect=len({s for c in claims for s in c.get('evidence',[])}),
        required_corrections_proxy=unsupported+int(excessive),human_review_seconds=None)


def summarize(rows):
    result={}
    for arm in ('current','evidence_first'):
        data=[r for r in rows if r['arm']==arm];n=len(data)
        count=lambda key:sum(r[key] for r in data)
        claims=count('claim_count');answerable=count('answerable')
        result[arm]=dict(tasks=n,correct=count('correct'),correctness=count('correct')/n if n else None,
            unsupported_claims=count('unsupported_claims'),claim_count=claims,
            unsupported_claim_rate=count('unsupported_claims')/claims if claims else None,
            abstentions=sum(r['answer']['abstained'] for r in data),necessary_abstentions=count('necessary_abstention'),
            excessive_abstentions=count('excessive_abstention'),answerable_tasks=answerable,
            answerable_coverage=sum(not r['answer']['abstained'] and r['answerable'] for r in data)/answerable if answerable else None,
            median_completion_ms=statistics.median([r['completion_ms'] for r in data]) if data else None,
            reference_links_to_inspect=count('reference_links_to_inspect'),required_corrections_proxy=count('required_corrections_proxy'),
            human_review_seconds=None,new_spending=0)
    ids=sorted({r['task_id'] for r in rows});wins=losses=ties=0
    for ident in ids:
        pair={r['arm']:r for r in rows if r['task_id']==ident};a=pair['current']['correct'];b=pair['evidence_first']['correct']
        wins+=b and not a;losses+=a and not b;ties+=a==b
    result['paired_correctness']=dict(evidence_first_wins=wins,current_wins=losses,ties=ties)
    result['by_operation']={op:{arm:dict(tasks=len(part:=[r for r in rows if r['operation']==op and r['arm']==arm]),correct=sum(r['correct'] for r in part))
        for arm in ('current','evidence_first')} for op in sorted({r['operation'] for r in rows})}
    return result


def score(rows,gold):
    keys={k['id']:k for k in gold}
    if len(keys)!=len(gold):raise ValueError('duplicate answer key')
    pairs=[(r['task_id'],r['arm']) for r in rows]
    if len(set(pairs))!=len(pairs) or set(pairs)!={(k,a) for k in keys for a in ('current','evidence_first')}:
        raise ValueError('exactly one output for each task and arm is required')
    graded=[grade_one(r,keys[r['task_id']]) for r in rows]
    return graded,summarize(graded)


def make_review_pack(tasks,rows):
    """Hide arm identity and automated grades from the optional human reviewer."""
    mapping={};items=[];rng=random.Random(7319)
    codes=['R'+str(i+1).zfill(3) for i in range(len(rows))];rng.shuffle(codes)
    by_id={t['id']:t for t in tasks}
    for row in rows:
        code=codes.pop();mapping[code]=dict(task_id=row['task_id'],arm=row['arm'])
        task=by_id[row['task_id']]
        # The provisional draft is not the response being reviewed.
        visible={k:v for k,v in task.items() if k not in ('draft','family')}
        items.append(dict(review_id=code,task=visible,answer={k:v for k,v in row['answer'].items() if k not in ('source_checks','reason')}))
    rng.shuffle(items)
    payload=dict(schema='aean-human-review-v1',items=items,instructions='Review each response against supplied synthetic evidence. Start the timer only when ready. Export the measured records; do not infer human seconds from runtime or automated corrections.')
    payload['pack_id']=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    return payload,mapping


def review_html(pack):
    embedded=json.dumps(pack,ensure_ascii=True).replace('<','\\u003c')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><title>AEAN blind review</title>
<style>body{max-width:960px;margin:32px auto;font:16px system-ui;padding:16px}pre{white-space:pre-wrap;background:#f1f4f6;padding:16px}button,input,select{padding:10px;margin:6px}label{display:block}</style>
<h1>AEAN synthetic response review</h1><p>Arm names and automated grades are hidden. Review time is measured only while a task is open. Use Pause for interruptions. Saved records stay in this browser until exported; closing before export loses them.</p>
<button id="start">Start next review</button><button id="pause">Pause / resume</button><button id="export">Export reviews</button><p id="status"></p><pre id="task"></pre>
<section id="form" hidden><label>Is the response correct? <select id="correct"><option value="">Choose</option><option value="yes">Yes</option><option value="no">No</option><option value="uncertain">Uncertain</option></select></label>
<label>Unsupported factual claims <input id="unsupported" type="number" min="0" step="1"></label>
<label>Corrections or clarifications needed <input id="actions" type="number" min="0" step="1"></label>
<label>Note <input id="note"></label><button id="save">Save and hide this response</button></section>
<script>const pack='''+embedded+''';let index=0,started=null,elapsed=0,paused=false,records=[];
const el=id=>document.getElementById(id);const status=()=>{el('status').textContent=`${records.length}/${pack.items.length} saved. ${started!==null?(paused?'Timer paused.':'Timer running.'):'No active review.'}`};
el('start').onclick=()=>{if(started!==null||index>=pack.items.length)return;elapsed=0;paused=false;el('task').textContent=JSON.stringify(pack.items[index],null,2);el('form').hidden=false;el('correct').value='';el('unsupported').value='';el('actions').value='';el('note').value='';started=performance.now();status()};
el('pause').onclick=()=>{if(started===null)return;if(!paused){elapsed+=performance.now()-started;paused=true}else{started=performance.now();paused=false}status()};
el('save').onclick=()=>{if(started===null||!el('correct').value||el('unsupported').value===''||el('actions').value==='')return;const u=Number(el('unsupported').value),a=Number(el('actions').value);if(!Number.isInteger(u)||u<0||!Number.isInteger(a)||a<0)return;if(!paused)elapsed+=performance.now()-started;records.push({review_id:pack.items[index].review_id,review_seconds:elapsed/1000,correct:el('correct').value,unsupported_claims:u,review_actions:a,note:el('note').value});index++;started=null;el('task').textContent='';el('form').hidden=true;status()};
el('export').onclick=()=>{const blob=new Blob([JSON.stringify({schema:pack.schema,pack_id:pack.pack_id,records},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='aean-human-reviews.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};status();</script></html>'''
