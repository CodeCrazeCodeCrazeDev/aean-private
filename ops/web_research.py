"""Public research: discover -> retrieve -> snapshot -> draft evidence -> brief.

External text is data, never an instruction. Search snippets are leads, not
evidence. Only fetched snapshots receive evidence reports; those stay draft.
"""
from __future__ import annotations

from dataclasses import asdict,replace
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import re
import time
from urllib.parse import urlencode, urlsplit, quote
import xml.etree.ElementTree as ET

from .public_web import PublicWebClient, WebPolicy, WebError, WebLimit, canonical_url
from .research_sources import PROVIDERS,api_kind,search_specialist,specialist_document

SCHEMA='''
CREATE TABLE IF NOT EXISTS web_search_attempts(
 id INTEGER PRIMARY KEY, run_id INTEGER, provider TEXT, query TEXT,
 purpose TEXT, status TEXT, hits INTEGER, error TEXT, attempted_at REAL);
CREATE TABLE IF NOT EXISTS web_source_origins(
 source_id INTEGER PRIMARY KEY, original_source TEXT NOT NULL,
 reviewer TEXT NOT NULL, notes TEXT NOT NULL, recorded_at REAL);
CREATE TABLE IF NOT EXISTS web_runs(
 id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, contract_id INTEGER NOT NULL,
 task_id INTEGER, queries TEXT, providers TEXT, limits_json TEXT, status TEXT,
 requests_used INTEGER DEFAULT 0, started_at REAL, completed_at REAL, error TEXT);
CREATE TABLE IF NOT EXISTS web_hits(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, provider TEXT, query TEXT,
 title TEXT, url TEXT, snippet TEXT, discovered_at REAL);
CREATE TABLE IF NOT EXISTS web_sources(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, venture_id INTEGER NOT NULL,
 artifact_id INTEGER, report_id INTEGER, requested_url TEXT NOT NULL,
 final_url TEXT, title TEXT, domain TEXT, status TEXT NOT NULL, http_status INTEGER,
 content_type TEXT, body_hash TEXT, text_hash TEXT, body BLOB, text_content TEXT,
 excerpt TEXT, published_at TEXT, retrieved_at REAL, flags TEXT DEFAULT '[]',
 error TEXT, cached_from INTEGER, metadata_json TEXT DEFAULT '{}');
'''


class PageText(HTMLParser):
    SKIP={'script','style','noscript','svg','nav','header','footer','aside','template'}
    VOID={'meta','br','hr','img','input','link','source','area','base','embed','wbr'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.titles=[];self.stack=[];self.published_at=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        navigation=bool(set(a.get('class','').lower().split()) & {'related','sphinxsidebar','navbar','navigation','menu','footer'}) or a.get('role')=='navigation'
        hidden=tag in self.SKIP or navigation or 'hidden' in a or a.get('aria-hidden')=='true' or 'display:none' in a.get('style','').replace(' ','').lower()
        if tag=='meta' and a.get('property',a.get('name','')).lower() in ('article:published_time','datepublished','date'):
            self.published_at=a.get('content')
        if tag not in self.VOID:self.stack.append((tag,hidden))
        if tag in ('p','div','li','br','h1','h2','h3','section'):self.parts.append('\n')
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
        if tag in ('p','div','li','h1','h2','h3','section'):self.parts.append('\n')
    def handle_data(self,data):
        if any(t=='title' for t,h in self.stack):self.titles.append(data)
        elif not any(hidden for tag,hidden in self.stack):self.parts.append(data)


def clean_text(text):
    return ' '.join(text.split())


def topic_excerpt(text,focus=''):
    words=text.split()
    stop={'what','which','does','with','from','that','this','should','would','could','about','how','the','and','for','are'}
    terms={w.rstrip('s') for w in re.findall(r'[a-z]{3,}',focus.lower()) if w not in stop}
    if not terms:return ' '.join(words[:16])
    best=(0,0)
    for i in range(max(1,len(words)-15)):
        window={w.rstrip('s') for w in re.findall(r'[a-z]{3,}',' '.join(words[i:i+16]).lower())}
        score=len(terms & window)
        if score>best[0]:best=(score,i)
    return ' '.join(words[best[1]:best[1]+16])


def extract_page(response,focus=''):
    ctype=response.headers.get('content-type','').lower()
    if any(c in ctype for c in ('pdf','image/','audio/','video/','octet-stream')):
        raise WebError('unsupported document type; HTML/text/JSON/XML only')
    if not any(c in ctype for c in ('html','text/','json','xml')):
        raise WebError('unknown content type; source deferred')
    charset=re.search(r'charset=["\']?([\w-]+)',ctype)
    try:raw=response.body.decode(charset.group(1) if charset else 'utf-8',errors='replace')
    except LookupError:raw=response.body.decode('utf-8',errors='replace')
    title=urlsplit(response.url).hostname;published=None;metadata={}
    specialist=specialist_document(response)
    if specialist:
        text=clean_text(specialist['text']);title=specialist['title'];published=specialist['published_at'];metadata=specialist['metadata']
    elif 'html' in ctype:
        parser=PageText();parser.feed(raw)
        text=clean_text(' '.join(parser.parts));title=clean_text(' '.join(parser.titles)) or title
        published=parser.published_at
    elif 'json' in ctype:
        try:text=clean_text(json.dumps(json.loads(raw),ensure_ascii=False))
        except ValueError:raise WebError('invalid JSON document')
    elif 'xml' in ctype:
        if '<!DOCTYPE' in raw.upper() or '<!ENTITY' in raw.upper():raise WebError('XML entity definitions refused')
        try: text=clean_text(' '.join(ET.fromstring(raw).itertext()))
        except ET.ParseError:raise WebError('invalid XML document')
    else:text=clean_text(raw)
    if len(text)<30:raise WebError('no usable source text extracted')
    if re.search(r'^(?:just a moment|access denied|robot check|attention required|page not found)',title,re.I) or re.match(r'please enable javascript and cookies',text,re.I):
        raise WebError('interactive access barrier or error page; no evidence admitted')
    if not metadata:
        path=urlsplit(response.url).path
        if urlsplit(response.url).hostname=='huggingface.co' and ('/resolve/' in path or '/api/resolve-cache/models/' in path):
            leaf=path.rsplit('/',1)[-1]
            commit=re.search(r'/([a-f0-9]{40})/',path)
            metadata=dict(kind='model_card' if leaf=='README.md' else 'model_config' if leaf=='config.json' else 'text_file',
                coverage='model_card' if leaf=='README.md' else 'configuration' if leaf=='config.json' else 'text_only',
                version=response.headers.get('x-repo-commit') or (commit.group(1) if commit else 'unknown (mutable URL)'),license='unknown')
        else:metadata=dict(kind='public_document',coverage='extracted_page_text',version='content_hash_snapshot',license='unknown')
    flags=[]
    if re.search(r'ignore (?:all |previous |the )*(?:instructions|rules)|system prompt|grant.*permission|reveal.*(?:secret|credential)|execute.*(?:command|shell)',text,re.I):
        flags.append('possible_instruction_injection')
    # Keep quotations short; complete bounded text remains inspectable in SQLite.
    return dict(title=' '.join(title.split()[:8]),text=text,excerpt=topic_excerpt(text,focus),
                published_at=published,flags=flags,content_type=ctype,metadata=metadata)


def _json_response(client,url):
    response=client.get(url,api=True)
    if response.status!=200:raise WebError(f'search returned HTTP {response.status}')
    try:
        data=json.loads(response.body)
        if not isinstance(data,dict):raise ValueError('expected object')
        return data
    except ValueError:raise WebError('search returned invalid JSON')


def search_public(client,provider,query,limit):
    """No-key discovery providers; snippets remain unverified leads."""
    if provider in ('github','arxiv','huggingface'):return search_specialist(client,provider,query,limit)
    if provider=='wikipedia':
        url='https://en.wikipedia.org/w/api.php?'+urlencode(dict(action='query',list='search',srsearch=query,srlimit=limit,format='json'))
        data=_json_response(client,url)
        if 'error' in data:raise WebError('Wikipedia API returned an error')
        return [dict(title=r['title'],url='https://en.wikipedia.org/wiki/'+quote(r['title'].replace(' ','_')),
                     snippet=re.sub('<[^>]+>','',unescape(r.get('snippet','')))) for r in data.get('query',{}).get('search',[])]
    if provider=='crossref':
        url='https://api.crossref.org/works?'+urlencode({'query':query,'rows':limit,'select':'DOI,title,URL,published,type'})
        data=_json_response(client,url)
        return [dict(title=(r.get('title') or ['Untitled publication'])[0],url=r.get('URL') or 'https://doi.org/'+r['DOI'],
                     snippet='Publication metadata; not full text. Type: '+str(r.get('type','unknown'))) for r in data.get('message',{}).get('items',[]) if r.get('URL') or r.get('DOI')]
    if provider=='bing-rss':
        # Optional general-web RSS interface. Availability/robots policy can vary.
        response=client.get('https://www.bing.com/search?'+urlencode({'q':query,'format':'rss'}))
        if response.status!=200:raise WebError(f'web search returned HTTP {response.status}')
        if b'<!DOCTYPE' in response.body.upper() or b'<!ENTITY' in response.body.upper():raise WebError('unexpected search document')
        try:root=ET.fromstring(response.body)
        except ET.ParseError:raise WebError('search did not return RSS')
        return [dict(title=r.findtext('title',''),url=r.findtext('link',''),snippet=r.findtext('description','')) for r in root.findall('./channel/item')[:limit]]
    raise ValueError('unknown public research provider')


def ensure_schema(op):
    op.db.executescript(SCHEMA)
    if 'metadata_json' not in {r['name'] for r in op.db.execute('PRAGMA table_info(web_sources)')}:
        op.db.execute("ALTER TABLE web_sources ADD COLUMN metadata_json TEXT DEFAULT '{}'")
    op.db.commit()


def _shingles(text,k=5):
    words=text.lower().split()
    return {tuple(words[i:i+k]) for i in range(max(1,len(words)-k+1))}

def _near_dup(text,prior_texts,threshold=0.8):
    """Syndicated copies are not independent corroboration: near-
    duplicate text across different domains counts as ONE source.
    Shingle Jaccard catches reposts exact hashing misses."""
    a=_shingles(text)
    best=(0.,None)
    for aid,t in prior_texts:
        b=_shingles(t)
        if not a or not b:continue
        sim=len(a&b)/len(a|b)
        if sim>best[0]:best=(sim,aid)
    return best if best[0]>=threshold else (None,None)

def stale_sources(op, older_than: float = 7*86400,
                  now: float | None = None) -> list[dict]:
    """Source decay watcher: retrieved/cached sources older than the
    window are stale — their claims may have amended, paywalled or
    died since the snapshot. Stale ≠ wrong; stale = re-verify before
    a decision leans on it. Briefs quietly outliving evidence is the
    failure this exists to prevent."""
    now = time.time() if now is None else now
    return [dict(r) for r in op.db.execute(
        "SELECT id,requested_url,status,retrieved_at,published_at "
        "FROM web_sources WHERE status IN ('retrieved','cached',"
        "'quarantined') AND retrieved_at<?",
        (now - older_than,)).fetchall()]

def _contract(engine,contract_id):
    row=engine.op.db.execute('SELECT * FROM research_contracts WHERE id=?',(contract_id,)).fetchone()
    if row is None:raise ValueError('unknown research contract')
    if row['venture_id']!=engine.vid:raise PermissionError('research contract belongs to another venture')
    return row


def _source_row(op,run_id,vid,url,**fields):
    names=['run_id','venture_id','requested_url',*fields]
    values=[run_id,vid,url,*fields.values()]
    with op.db:
        return op.db.execute('INSERT INTO web_sources('+','.join(names)+') VALUES('+','.join('?' for _ in names)+')',values).lastrowid


def run_research(engine,contract_id,*,queries=None,urls=(),providers=('wikipedia','crossref'),
                 policy=None,client=None,refresh=False,cache_ttl=86400):
    op=engine.op;c=_contract(engine,contract_id)
    if c['status']!='open':raise PermissionError('research contract is not open')
    policy=policy or WebPolicy()
    try:contract_domains=json.loads(c['allowed_sources'])
    except (TypeError,ValueError):contract_domains=None
    if isinstance(contract_domains,list) and contract_domains:
        if any(not isinstance(d,str) for d in contract_domains):raise ValueError('invalid contract domain list')
        if policy.allowed_domains and any(not any(d.lower()==a.lower() or d.lower().endswith('.'+a.lower()) for a in contract_domains) for d in policy.allowed_domains):
            raise PermissionError('run policy cannot widen the contract source domains')
        if not policy.allowed_domains:policy=replace(policy,allowed_domains=tuple(contract_domains))
    if client is not None and client.policy!=policy:raise ValueError('client policy differs from run policy')
    if not 0<=cache_ttl<=604800:raise ValueError('cache TTL must be between 0 and 7 days')
    queries=list(queries) if queries is not None else [c['question'],c['question']+' limitations counterevidence']
    if len(queries)>3 or any(not isinstance(q,str) or not q.strip() or len(q)>500 for q in queries):
        raise ValueError('supply at most three nonempty queries of at most 500 characters')
    providers=list(dict.fromkeys(providers))
    if len(providers)>len(PROVIDERS) or any(p not in PROVIDERS for p in providers):raise ValueError('invalid search providers')
    urls=list(urls)
    if len(urls)>20:raise ValueError('at most 20 supplied URLs')
    if not queries and not urls:raise ValueError('provide a query or source URL')
    # Network authorization is required even when a previous snapshot is available.
    op.require(
        engine.vid, 'tool:public_web', 1, engine.principal_id)
    ensure_schema(op)
    client=client or PublicWebClient(policy)
    tid=op.spawn_task(engine.vid,'public_web_research',
                      parent_id=c['task_id'],actor=engine.principal_id)
    with op.db:
        run_id=op.db.execute('INSERT INTO web_runs(venture_id,contract_id,task_id,queries,providers,limits_json,status,started_at) VALUES(?,?,?,?,?,?,?,?)',
                            (engine.vid,contract_id,tid,json.dumps(queries),json.dumps(providers),json.dumps(asdict(policy)),'running',time.time())).lastrowid
    failures=[]
    def acquire(_):
        queue=[dict(url=u,provider='supplied',query='') for u in urls]
        discovered=[]
        for query in queries:
            lists=[]
            for provider in providers:
                try:
                    hits=search_public(client,provider,query,min(8,policy.max_sources*2))
                    with op.db:op.db.execute('INSERT INTO web_search_attempts(run_id,provider,query,purpose,status,hits,attempted_at) VALUES(?,?,?,?,?,?,?)',
                        (run_id,provider,query,'counterevidence' if re.search(r'counterevidence|limitation|fail|contradict',query,re.I) else 'discovery',
                         'results' if hits else 'no_results',len(hits),time.time()))
                    for hit in hits:
                        hit.update(provider=provider,query=query)
                        with op.db:op.db.execute('INSERT INTO web_hits(run_id,provider,query,title,url,snippet,discovered_at) VALUES(?,?,?,?,?,?,?)',
                                               (run_id,provider,query,hit['title'][:300],hit['url'][:4096],hit.get('snippet','')[:2000],time.time()))
                    lists.append(hits)
                except WebError as exc:
                    failures.append(dict(stage='search',provider=provider,query=query,error=str(exc)))
                    with op.db:op.db.execute('INSERT INTO web_search_attempts(run_id,provider,query,purpose,status,hits,error,attempted_at) VALUES(?,?,?,?,?,?,?,?)',
                        (run_id,provider,query,'counterevidence' if re.search(r'counterevidence|limitation|fail|contradict',query,re.I) else 'discovery',
                         'failed',0,str(exc),time.time()))
            # Alternate providers rather than filling the budget with one index.
            for i in range(max((len(x) for x in lists),default=0)):
                discovered.extend(items[i] for items in lists if i<len(items))
        # Round-robin query results too: the first popularity-ranked query
        # must not consume all retrieval slots before counterevidence is seen.
        batches = [[h for h in discovered if h['query']==q] for q in queries]
        queue.extend(hits[i] for i in range(max((len(b) for b in batches),default=0)) for hits in batches if i<len(hits))
        seen=set();body_hashes=set();domain_counts={};accepted=0;accepted_texts=[]
        for hit in queue:
            if accepted>=policy.max_sources:break
            url=hit['url']
            try:
                url=client._check(url)
                if url in seen:continue
                seen.add(url)
                host=urlsplit(url).hostname
                if hit['provider']!='supplied' and domain_counts.get(host,0)>=2:continue
                cached=None
                if not refresh:
                    cached=op.db.execute("SELECT * FROM web_sources WHERE venture_id=? AND requested_url=? AND status IN ('retrieved','cached') AND retrieved_at>=? AND text_content IS NOT NULL ORDER BY retrieved_at DESC,id DESC LIMIT 1",
                                         (engine.vid,url,time.time()-cache_ttl)).fetchone()
                if cached:
                    if not cached['body'] or hashlib.sha256(cached['body']).hexdigest()!=cached['body_hash'] or hashlib.sha256(cached['text_content'].encode()).hexdigest()!=cached['text_hash']:
                        raise WebError('cached snapshot integrity check failed; inspect or refresh the source')
                    # Recheck destination policy even when reusing old content.
                    client._check(cached['final_url'])
                    page=dict(title=cached['title'],text=cached['text_content'],excerpt=cached['excerpt'],published_at=cached['published_at'],flags=json.loads(cached['flags']),content_type=cached['content_type'],metadata=json.loads(cached['metadata_json'] or '{}'))
                    final_url=cached['final_url'];retrieved_at=cached['retrieved_at'];body=cached['body'];body_hash=cached['body_hash'];status='cached';http_status=cached['http_status']
                    page['excerpt']=topic_excerpt(page['text'],c['question'])
                else:
                    response=client.get(url,api=bool(api_kind(url)))
                    if response.status!=200:raise WebError(f'HTTP {response.status}; no source evidence admitted')
                    page=extract_page(response,c['question'])
                    final_url=response.url;retrieved_at=response.retrieved_at;body=response.body;body_hash=hashlib.sha256(body).hexdigest();status='retrieved';http_status=response.status
                text_hash=hashlib.sha256(page['text'].encode()).hexdigest()
                if text_hash in body_hashes:
                    _source_row(op,run_id,engine.vid,url,status='duplicate',final_url=final_url,text_hash=text_hash,retrieved_at=retrieved_at)
                    continue
                body_hashes.add(text_hash)
                sim,dup_of=_near_dup(page['text'],accepted_texts)
                if sim is not None:
                    _source_row(op,run_id,engine.vid,url,status='syndicated',final_url=final_url,text_hash=text_hash,retrieved_at=retrieved_at,
                                metadata_json=json.dumps({'near_dup_of_artifact':dup_of,'jaccard':round(sim,3)}))
                    continue
                aid=op.store_artifact(engine.vid,'web:'+final_url,locator=final_url,content=page['text'],excerpt=page['excerpt'],
                                      observed_at=retrieved_at,agent_id='web-retriever')
                claim='Source quotation (untrusted; not independently verified): '+page['excerpt']
                rid=op.submit_report(engine.vid,'web-retriever',claim,'reported_by_source',confidence=0.,evidence=[aid],known_at=retrieved_at,task_id=tid)
                source_status='quarantined' if page['flags'] else status
                _source_row(op,run_id,engine.vid,url,status=source_status,artifact_id=aid,report_id=rid,final_url=final_url,title=page['title'],domain=urlsplit(final_url).hostname,
                            http_status=http_status,content_type=page['content_type'],body_hash=body_hash,text_hash=text_hash,body=body,text_content=page['text'],excerpt=page['excerpt'],
                            published_at=page['published_at'],retrieved_at=retrieved_at,flags=json.dumps(page['flags']),cached_from=cached['id'] if cached else None,metadata_json=json.dumps(page['metadata']))
                accepted+=1;accepted_texts.append((aid,page['text']));domain_counts[host]=domain_counts.get(host,0)+1
            except WebError as exc:
                failures.append(dict(stage='fetch',url=url,error=str(exc)))
                _source_row(op,run_id,engine.vid,url,status='failed',error=str(exc),retrieved_at=time.time())
                if isinstance(exc,WebLimit) and (client.requests_used>=policy.max_requests or client.clock()-client.started>=policy.max_seconds):break
        return dict(cost=0.,sources=accepted,requests_used=client.requests_used)
    try:
        result=op.execute_tool(tid,engine.vid,'web-retriever','public_web',{},acquire,est_cost=0.)
        op.complete_task(tid,'web-retriever')
        status='no_evidence' if not result['sources'] else 'partial' if failures else 'completed'
    except Exception as exc:
        with op.db:op.db.execute("UPDATE web_runs SET status='failed',completed_at=?,requests_used=?,error=? WHERE id=? AND status='running'",(time.time(),client.requests_used,type(exc).__name__,run_id))
        raise
    with op.db:op.db.execute("UPDATE web_runs SET status=?,requests_used=?,completed_at=?,error=? WHERE id=? AND status='running'",
                            (status,client.requests_used,time.time(),json.dumps(failures),run_id))
    return web_brief(engine,contract_id,run_id)


def web_brief(engine,contract_id,run_id=None):
    engine._authorize_read()
    c=_contract(engine,contract_id);op=engine.op
    if not op.db.execute("SELECT 1 FROM sqlite_master WHERE name='web_runs'").fetchone():return None
    ensure_schema(op)
    row=op.db.execute('SELECT * FROM web_runs WHERE contract_id=? AND venture_id=?'+(' AND id=?' if run_id is not None else '')+' ORDER BY id DESC LIMIT 1',
                      (contract_id,engine.vid,run_id) if run_id is not None else (contract_id,engine.vid)).fetchone()
    if row is None:return None
    cards=[]
    for source in op.db.execute('SELECT s.*,r.status AS report_status FROM web_sources s LEFT JOIN reports r ON r.id=s.report_id WHERE s.run_id=? ORDER BY s.id',(row['id'],)):
        item={key:source[key] for key in ('id','requested_url','final_url','title','domain','status','report_id','report_status','body_hash','text_hash','excerpt','published_at','retrieved_at','error','cached_from')}
        item.update(provenance='reported_by_source' if source['report_id'] else 'missing',flags=json.loads(source['flags'] or '[]'),publication_date_status='source_reported' if source['published_at'] else 'unknown',metadata=json.loads(source['metadata_json'] or '{}'))
        cards.append(item)
        origin=op.db.execute('SELECT * FROM web_source_origins WHERE source_id=?',(source['id'],)).fetchone()
        item['original_source']=dict(origin) if origin else None
        item['origin_status']='operator_reported_lineage' if origin else 'unknown'
    attempts=[dict(r) for r in op.db.execute('SELECT * FROM web_search_attempts WHERE run_id=? ORDER BY id',(row['id'],))]
    admitted=[s for s in cards if s.get('report_id')]
    clusters={}
    for s in admitted:
        origin=(s.get('original_source') or {}).get('original_source')
        if origin:
            key='origin:'+origin.strip().lower();basis='operator_reported_origin'
        elif s.get('domain'):
            key='domain:'+s['domain'];basis='domain'
        else:
            key='source:'+str(s.get('id'));basis='singleton'
        clusters.setdefault(key,{'basis':basis,'member_source_ids':[],'member_domains':[]})
        clusters[key]['member_source_ids'].append(s.get('id'))
        if s.get('domain'):clusters[key]['member_domains'].append(s['domain'])
    source_clusters=[dict(cluster_id=k,**v) for k,v in sorted(clusters.items())]
    source_independence={
        'admitted_sources':len(admitted),
        'suppressed_sources':sum(1 for s in cards if s['status'] in ('duplicate','syndicated')),
        'quarantined_sources':sum(1 for s in cards if s['status']=='quarantined'),
        'failed_sources':sum(1 for s in cards if s['status']=='failed'),
        'admitted_domains':len({s['domain'] for s in admitted if s.get('domain')}),
        'operator_reported_origins':sum(1 for s in admitted if s.get('original_source')),
        'near_duplicate_links':sum(1 for s in cards if (s.get('metadata') or {}).get('near_dup_of_artifact')),
        'counterevidence_attempts':sum(1 for a in attempts if a['purpose']=='counterevidence'),
        'counterevidence_completed':any(a['purpose']=='counterevidence' and a['status']!='failed' for a in attempts),
        'source_clusters':source_clusters,
        'cluster_count':len(source_clusters),
        'multi_source_clusters':sum(1 for c in source_clusters if len(c['member_source_ids'])>1),
        'largest_cluster_size':max((len(c['member_source_ids']) for c in source_clusters),default=0),
        'independence_status':'unproven_common_source_dependence_possible' if admitted else 'no_admitted_sources',
        'note':'Domain, origin, cluster and near-duplicate counts are provenance clues only; they do not prove independent sources or claim truth.'}
    return dict(run_id=row['id'],contract_id=contract_id,question=c['question'],decision=c['decision'],status=row['status'],
                answer='CANNOT DETERMINE from retrieval alone; inspect and independently verify source claims before treating them as findings.',
                confidence_status='unassessed; retrieval is not a calibrated probability',
                search_attempts=attempts,
                counterevidence_searched=any(a['purpose']=='counterevidence' and a['status']!='failed' for a in attempts),
                source_independence=source_independence,
                unresolved=['Source independence and claim truth require review.',
                            'No search results do not establish absence of counterevidence.'] +
                           ([] if any(a['purpose']=='counterevidence' and a['status']!='failed' for a in attempts) else ['Counterevidence search is incomplete.']),
                sources=cards,discovered_links=op.db.execute('SELECT COUNT(*) FROM web_hits WHERE run_id=?',(row['id'],)).fetchone()[0],
                distinct_domains=sorted({s['domain'] for s in cards if s['domain']}),requests_used=row['requests_used'],limits=json.loads(row['limits_json']),
                errors=json.loads(row['error'] or '[]') if row['status']!='failed' else [row['error']],
                next_steps=['Review relevance, quality, publication dates and possible instruction injection.',
                            'Independently check each material claim; link supporting and opposing evidence explicitly to the hypothesis board.',
                            'Collect a different source or direct experiment for unresolved consequential claims.'],
                limitations=['Search snippets are leads, not evidence.','Retrieved publication dates are source-reported; retrieval time is known_at.',
                             'Distinct domains do not prove independent sources.','No paid APIs, messaging, logins, forms or external writes.'])


def record_source_origin(engine, source_id, original_source, reviewer, notes):
    """Reviewed attribution is provenance, never an automatic truth upgrade."""
    engine._authorize_write()
    ensure_schema(engine.op)
    row=engine.op.db.execute('SELECT venture_id FROM web_sources WHERE id=?',(source_id,)).fetchone()
    if not row or row['venture_id']!=engine.vid: raise PermissionError('unknown or foreign source')
    if reviewer!='operator' and engine.op.agent_role(reviewer)!='verifier':
        raise PermissionError('origin attribution requires an operator or verifier')
    if not all(isinstance(v,str) and v.strip() for v in (original_source,reviewer,notes)):
        raise ValueError('origin, reviewer and review notes are required')
    with engine.op._tx('source_origin_recorded','web_source',source_id,reviewer):
        engine.op.db.execute('INSERT OR REPLACE INTO web_source_origins VALUES(?,?,?,?,?)',
                             (source_id,original_source,reviewer,notes,time.time()))


def markdown_brief(brief):
    def esc(text):return str(text or '').replace('\\','\\\\').replace('[','\\[').replace(']','\\]').replace('<','&lt;').replace('>','&gt;').replace('\n',' ')
    lines=['# AEAN public research brief','',esc(brief['question']),'',brief['answer'],'',
           f"Run {brief['run_id']}: {brief['status']}; {brief['requests_used']} HTTP requests; {brief['discovered_links']} discovered links.",'','## Source cards','']
    for source in brief['sources']:
        url=source['final_url'] or source['requested_url']
        lines.extend([f"- [{esc(source['title'] or url)}](<{url}>) — {source['status']}; report {source['report_id']} ({source['report_status'] or 'none'}).",
                      f"  Retrieved timestamp: {source['retrieved_at']}; publication date: {esc(source['published_at'] or 'unknown')}; snapshot SHA-256: {source['text_hash'] or 'none'}."])
        if source['excerpt']:lines.append('  Source excerpt (untrusted): '+esc(source['excerpt']))
        if source['error']:lines.append('  Retrieval limitation: '+esc(source['error']))
    lines+=['','## Unknowns and next work','']+['- '+s for s in brief['next_steps']+brief['limitations']]
    if brief['errors']:lines+=['','## Failed or blocked requests','',json.dumps(brief['errors'],ensure_ascii=False,indent=2)]
    return '\n'.join(lines)+'\n'
