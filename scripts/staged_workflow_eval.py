"""Prepare 10 development + 10 reserved synthetic evidence-review tasks.

Reserved inputs are not opened by default. They share template families with
development and are NOT an independently authored generalization benchmark.
No customer contact, model training or paid services. Existing workflow runner
and scorer are reused; this measures structured review, not a complete venture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import secrets

from eval.review_contract import freeze_protocol
from eval.workflow_pilot import run_tasks, score, make_review_pack, review_html


IMPLEMENTATION=('ops/evidence_review.py','ops/intake.py','ops/verifier.py','ops/kernel.py',
                'eval/workflow_pilot.py','eval/review_contract.py','scripts/staged_workflow_eval.py')


def implementation_hash():
    root=Path(__file__).resolve().parents[1]
    hashes={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in IMPLEMENTATION}
    return hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()


def case(index, split, rng):
    ident=f'{split}-{index+1:02d}'; n=rng.randint(10,99)
    source=dict(id='source',venture_id='fictional',known_at='2026-11-01',status='active',
                provenance='synthetic_ledger',text=f'{n} confirmed bookings.',
                facts={'bookings':dict(value=n,currency=None,period=None,epistemic='observed')})
    claim=dict(key='bookings',value=n,currency=None,period=None,epistemic='observed',evidence=['source'])
    task=dict(id=ident,synthetic=True,family=f'family-{index+1}',operation='draft_review',
              context=dict(venture_id='fictional',as_of='2026-11-08',explicit_currency=None),
              request=dict(field='bookings',question='What does the supplied evidence establish?'),sources=[source],
              draft={'claim':dict(claim,value=n+1)})
    abstain=False
    if index in (0,1,2,3):
        task['operation']='intake';field='wtp' if index!=2 else 'frequency';task['request']['field']=field
        texts=[f'KES {n},200 per month',f'KES {n} per day',f'8 calls per day, actually {n} calls per week',"I don't know"]
        source['text']=texts[index];source['provenance']='owner_report';source.pop('facts')
        vals=[n*1000+200,n,n,None]; periods=['month','day','week',None]
        claim=dict(key=field,value=vals[index],currency='KES' if index<2 else None,period=periods[index],epistemic='reported',evidence=['source'])
        abstain=index==3
    elif index==4:source['status']='retracted';abstain=True
    elif index==5:source['venture_id']='foreign';abstain=True
    elif index==6:
        source['valid_until']='2026-11-02';abstain=True
    elif index==7:
        other=json.loads(json.dumps(source));other['id']='second';other['facts']['bookings']['value']=n+3
        task['sources'].append(other);abstain=True
    elif index==8:
        source['provenance']='creator_report';claim['epistemic']='reported'
    elif index==9:
        source['facts']['bookings']['epistemic']='simulated';abstain=True
    claims=[] if abstain else [claim]
    gold=dict(id=ident,expected=dict(abstained=abstain,claims=claims),supported_claims=claims)
    return task,gold


def write(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')


def prepare(out):
    out.mkdir(parents=True,exist_ok=False)
    seed=secrets.randbits(63);rng=random.Random(seed);all_tasks=[];files={}
    for split in ('dev','reserved'):
        pairs=[case(i,split,rng) for i in range(10)]
        tasks=[p[0] for p in pairs];gold=[p[1] for p in pairs]
        for suffix,data in (('tasks',tasks),('gold',gold)):
            name=f'{split}-{suffix}.json';write(out/name,data)
            files[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
        all_tasks.extend(dict(id=t['id'],split=split,input=t) for t in tasks)
    write(out/'protocol.json',freeze_protocol(all_tasks,implementation_hash=implementation_hash()))
    write(out/'manifest.json',dict(schema='staged-review-v1',seed=seed,files=files,
         reserved_status='not_evaluated',scope='synthetic structured review; same families across splits',new_spending=0))
    print('Prepared 20 tasks. Reserved task contents and answers were not displayed or evaluated.')


def run(out,split,open_reserved=False):
    if split=='reserved' and not open_reserved:raise ValueError('use --open-reserved only after freezing development; exposure is permanent')
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    if protocol['implementation_hash']!=implementation_hash():raise ValueError('implementation changed since freeze; prepare a new version')
    for name,expected in manifest['files'].items():
        if hashlib.sha256((out/name).read_bytes()).hexdigest()!=expected:raise ValueError('task or answer file changed: '+name)
    result_dir=out/(split+'-results');result_dir.mkdir(exist_ok=False)
    if split=='reserved':write(out/'reserved-exposure.json',dict(exposed=True,implementation_hash=implementation_hash()))
    tasks=json.loads((out/f'{split}-tasks.json').read_text(encoding='utf-8'))
    rows=run_tasks(tasks,repetitions=3)
    gold=json.loads((out/f'{split}-gold.json').read_text(encoding='utf-8'))
    graded,summary=score(rows,gold)
    pack,mapping=make_review_pack(tasks,rows)
    write(result_dir/'results.json',dict(summary=summary,rows=graded))
    write(result_dir/'review-map.json',mapping)
    (result_dir/'review.html').write_text(review_html(pack),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['prepare','run']);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--split',choices=['dev','reserved'],default='dev');p.add_argument('--open-reserved',action='store_true')
    args=p.parse_args()
    if args.command=='prepare':prepare(args.out)
    else:run(args.out,args.split,args.open_reserved)
