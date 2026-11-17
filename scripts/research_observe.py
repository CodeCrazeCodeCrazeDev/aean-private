"""Observe a public repository, paper, model or creator; record a design dossier."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='data/public-research.db')
    p.add_argument('--venture',default='reply-time')
    p.add_argument('--actor',default='operator',
                   help='tenant principal performing the observation')
    p.add_argument('--contract-id',type=int)
    p.add_argument('--question')
    p.add_argument('--kind',choices=['repository','paper','model','creator','frontier-model'])
    p.add_argument('--target',help='owner/repo, org/model, arXiv ID, or public creator/frontier-model URL')
    p.add_argument('--target-id',type=int,help='reopen a stored dossier without network access')
    p.add_argument('--url',action='append',default=[],help='additional public evidence URL')
    p.add_argument('--provider',action='append',choices=['github','arxiv','crossref','huggingface','wikipedia','bing-rss'],default=[])
    p.add_argument('--query',action='append')
    p.add_argument('--refresh',action='store_true')
    p.add_argument('--spec',type=Path,help='JSON object containing claims and weakness_inversions to record for review')
    p.add_argument('--max-requests',type=int,default=20)
    p.add_argument('--max-sources',type=int,default=6)
    p.add_argument('--max-seconds',type=float,default=90)
    p.add_argument('--output',default='data/research-output')
    a=p.parse_args()
    if a.target_id is None and (not a.kind or not a.target):p.error('provide --kind and --target, or --target-id')
    if a.target_id is not None and any([a.kind,a.target,a.url,a.provider,a.query,a.question,a.contract_id,a.refresh]):
        p.error('--target-id reopens an existing dossier; do not supply network or contract arguments')
    if a.question and a.contract_id:p.error('use --question or --contract-id')
    path=Path(a.db)
    if a.target_id is not None and not path.exists():p.error('database does not exist')
    spec={}
    if a.spec:
        try:
            spec=json.loads(a.spec.read_text(encoding='utf-8-sig'))
            if not isinstance(spec,dict) or set(spec)-{'claims','weakness_inversions'}:raise ValueError('expected claims and/or weakness_inversions')
            if any(not isinstance(v,list) or any(not isinstance(item,dict) for item in v) for v in spec.values()):raise ValueError('spec entries must be lists of objects')
        except (OSError,ValueError) as exc:p.error(str(exc))
    from ops.kernel import Operator
    from ops.domain_schema import venture_id
    from ops.research import ResearchEngine
    from ops.public_web import WebPolicy,WebError
    from ops.research_observer import markdown_dossier
    path.parent.mkdir(parents=True,exist_ok=True);op=Operator(str(path))
    try:
        vid=venture_id(op,a.venture);r=ResearchEngine(
            op,vid,principal_id=a.actor);observer=r.observer()
        if a.target_id is None:
            policy=WebPolicy(max_sources=a.max_sources,max_requests=a.max_requests,max_seconds=a.max_seconds)
            cid=a.contract_id or r.open_contract(a.question or f'What public evidence explains {a.target}, and what limitations are testable?',
                'Select one independently testable improvement hypothesis',
                falsifiers='Public claims may fail independent evaluation; mechanisms may be wrong',
                stop_rule='Bounded public reads; zero new spending; experiments require operator review')
            op.grant(vid,'tool:public_web',1,'operator')
            dossier=observer.observe(cid,a.kind,a.target,urls=a.url,queries=a.query,providers=a.provider,policy=policy,refresh=a.refresh)
            tid=dossier['target_id']
        else:
            tid=a.target_id;observer.dossier(tid)  # ownership before any mutation
        for claim in spec.get('claims',[]):observer.record_claim(tid,**claim)
        for proposal in spec.get('weakness_inversions',[]):observer.invert_weakness(tid,**proposal)
        dossier=observer.dossier(tid);out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
        stem=out/('dossier-'+str(tid))
        stem.with_suffix('.json').write_text(json.dumps(dossier,indent=2,ensure_ascii=False),encoding='utf-8')
        stem.with_suffix('.md').write_text(markdown_dossier(dossier),encoding='utf-8')
        print(json.dumps(dict(target_id=tid,contract_id=dossier['contract_id'],run_ids=dossier['run_ids'],
            sources=[dict(id=s['id'],status=s['status'],metadata=s['metadata']) for s in dossier['sources']],
            claims=len(dossier['claims']),weakness_inversions=len(dossier['weakness_inversions']),output=str(stem.with_suffix('.md'))),indent=2))
        return 0 if any(s['report_id'] for s in dossier['sources']) else 2
    except (ValueError,PermissionError,WebError,TypeError) as exc:p.exit(2,'Observation not completed: '+str(exc)+'\n')
    finally:op.db.close()


if __name__=='__main__':raise SystemExit(main())
