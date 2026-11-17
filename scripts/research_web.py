"""Research public sources with dated snapshots and a cited, unverified brief."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',default='data/public-research.db')
    parser.add_argument('--venture',default='reply-time')
    parser.add_argument('--actor',default='operator',
                        help='tenant principal performing the research')
    parser.add_argument('--question')
    parser.add_argument('--decision',default='Decide the next evidence-gathering step')
    parser.add_argument('--falsifiers',default='Look for limitations and evidence opposing the proposed explanation')
    parser.add_argument('--contract-id',type=int)
    parser.add_argument('--query',action='append',help='repeat for up to three explicit search queries')
    parser.add_argument('--url',action='append',default=[],help='public source URL; repeatable')
    parser.add_argument('--provider',action='append',choices=['wikipedia','crossref','bing-rss','github','arxiv','huggingface'])
    parser.add_argument('--allow-domain',action='append',default=[])
    parser.add_argument('--max-sources',type=int,default=4)
    parser.add_argument('--max-requests',type=int,default=20)
    parser.add_argument('--max-seconds',type=float,default=90.)
    parser.add_argument('--timeout',type=float,default=10.)
    parser.add_argument('--max-bytes',type=int,default=512000)
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--output',default='data/research-output')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--show-run',type=int,help='inspect an existing run without network access; requires --contract-id')
    mode.add_argument('--inspect-source',type=int,help='inspect cached source integrity without network access')
    args=parser.parse_args()
    if args.show_run is not None and args.contract_id is None:parser.error('--show-run requires --contract-id')
    if args.inspect_source is None and args.contract_id is None and not args.question:parser.error('provide --question or --contract-id')
    if args.contract_id is not None and args.question:parser.error('use --question for a new contract or --contract-id to reuse one')
    from ops.kernel import Operator
    from ops.research import ResearchEngine
    from ops.domain_schema import venture_id
    from ops.public_web import WebPolicy,WebError
    from ops.web_research import markdown_brief
    path=Path(args.db)
    if (args.show_run is not None or args.inspect_source is not None) and not path.exists():parser.error('database does not exist')
    path.parent.mkdir(parents=True,exist_ok=True)
    op=Operator(str(path))
    try:
        vid=venture_id(op,args.venture)
        engine=ResearchEngine(op,vid,principal_id=args.actor)
        if args.inspect_source is not None:
            if not op.db.execute("SELECT 1 FROM sqlite_master WHERE name='web_sources'").fetchone():raise ValueError('no web snapshots in this database')
            row=op.db.execute('SELECT * FROM web_sources WHERE id=? AND venture_id=?',(args.inspect_source,vid)).fetchone()
            if row is None:raise ValueError('source does not belong to this venture or does not exist')
            data={key:row[key] for key in ('id','requested_url','final_url','title','status','published_at','retrieved_at','excerpt','body_hash','text_hash','report_id','error')}
            data['text_sha256_matches']=hashlib.sha256(row['text_content'].encode()).hexdigest()==row['text_hash'] if row['text_content'] else None
            data['body_sha256_matches']=hashlib.sha256(row['body']).hexdigest()==row['body_hash'] if row['body'] else None
            print(json.dumps(data,indent=2,ensure_ascii=False));return 0
        if args.show_run is not None:
            brief=engine.web_brief(args.contract_id,args.show_run)
            if brief is None:raise ValueError('run does not belong to this contract or does not exist')
            print(json.dumps(brief,indent=2,ensure_ascii=False));return 0
        policy=WebPolicy(max_sources=args.max_sources,max_requests=args.max_requests,max_seconds=args.max_seconds,
                         timeout=args.timeout,max_bytes=args.max_bytes,allowed_domains=tuple(args.allow_domain))
        cid=args.contract_id or engine.open_contract(args.question,args.decision,falsifiers=args.falsifiers,
                allowed_sources=json.dumps(args.allow_domain),stop_rule=f'At most {policy.max_sources} sources, {policy.max_requests} HTTP requests or {policy.max_seconds} seconds; no paid services')
        # Invoking this command authorizes only public read access for this venture.
        op.grant(vid,'tool:public_web',1,'operator')
        providers=args.provider if args.provider is not None else [] if args.url else ['wikipedia','crossref']
        brief=engine.research_web(cid,queries=args.query,urls=args.url,providers=providers,policy=policy,refresh=args.refresh)
        directory=Path(args.output);directory.mkdir(parents=True,exist_ok=True)
        stem='research-'+str(brief['run_id'])
        (directory/(stem+'.json')).write_text(json.dumps(brief,indent=2,ensure_ascii=False),encoding='utf-8')
        (directory/(stem+'.md')).write_text(markdown_brief(brief),encoding='utf-8')
        print(json.dumps(dict(contract_id=cid,run_id=brief['run_id'],status=brief['status'],requests_used=brief['requests_used'],
              discovered_links=brief['discovered_links'],sources=[dict(id=s['id'],url=s['final_url'] or s['requested_url'],status=s['status'],report_status=s['report_status']) for s in brief['sources']],
              brief=str(directory/(stem+'.md')),database=str(path)),indent=2))
        return 0 if any(s['report_id'] for s in brief['sources']) else 2
    except (ValueError,PermissionError,WebError) as exc:
        parser.exit(2,'Research not completed: '+str(exc)+'\n')
    finally:op.db.close()


if __name__=='__main__':raise SystemExit(main())
