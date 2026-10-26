"""Fictional sources exercise specialist acquisition and public design review."""
import base64
import hashlib
import json
from urllib.parse import parse_qs,urlsplit

import pytest

from ops.kernel import Operator
from ops.research import ResearchEngine
from ops.public_web import PublicWebClient,WebPolicy,Response,WebError
from ops.web_research import search_public,extract_page
from ops.research_sources import target_urls,api_kind


README='Fictional model uses a decoder architecture. It struggles with long documents. No experimental result is established.'
ATOM=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2401.12345v2</id><title>Fictional study</title><summary>This fictional abstract reports a limitation, without providing full paper text or independent replication.</summary><published>2024-01-01T00:00:00Z</published><author><name>Fixture author</name></author></entry></feed>'''


def client(*,domains=(),bad=None):
    now=[0.];calls=[]
    def transport(url,*args):
        calls.append(url);p=urlsplit(url)
        if bad:return Response(url,200,{'content-type':'application/json'},bad)
        if p.path=='/robots.txt':return Response(url,200,{'content-type':'text/plain'},b'User-agent: *\nAllow: /')
        if p.hostname=='export.arxiv.org':return Response(url,200,{'content-type':'application/atom+xml'},ATOM)
        if p.path=='/search/repositories':data={'items':[{'full_name':'fixture/model','private':False,'description':'Unverified repository'}]}
        elif p.path.endswith('/readme'):data={'name':'README.md','type':'file','sha':'fixture-blob-sha','encoding':'base64','content':base64.b64encode(README.encode()).decode()}
        elif p.path=='/api/models':data=[{'id':'fixture/model'}]
        elif p.path.startswith('/api/models/'):data={'id':'fixture/model','sha':'fixture-revision','cardData':{'license':'apache-2.0'},'private':False}
        elif p.path.endswith('/README.md'):return Response(url,200,{'content-type':'text/plain','x-repo-commit':'fixture-revision'},README.encode())
        elif p.path.endswith('/config.json'):data={'architectures':['FixtureDecoder'],'num_hidden_layers':4}
        else:return Response(url,200,{'content-type':'text/plain'},README.encode())
        return Response(url,200,{'content-type':'application/json'},json.dumps(data).encode())
    c=PublicWebClient(WebPolicy(min_interval=0,max_sources=6,allowed_domains=domains),transport=transport,
        resolver=lambda *a:['93.184.216.34'],clock=lambda:now[0],sleeper=lambda t:now.__setitem__(0,now[0]+t))
    return c,calls,now


def setup(tmp_path=None):
    op=Operator(str(tmp_path/'observe.db') if tmp_path else ':memory:');vid=op.create_venture('fixture')
    r=ResearchEngine(op,vid);cid=r.open_contract('Study fictional model','Choose a measurement',falsifiers='no improvement')
    op.grant(vid,'tool:public_web',1,'operator')
    c,calls,now=client();o=r.observer();d=o.observe(cid,'model','fixture/model',queries=[],providers=[],policy=c.policy,client=c)
    return op,vid,r,cid,o,d


@pytest.mark.parametrize('provider',['github','arxiv','huggingface'])
def test_search_then_fetch_typed_source(provider):
    c,calls,now=client();hits=search_public(c,provider,'fixture',2)
    assert len(hits)==1
    page=extract_page(c.get(hits[0]['url'],api=True))
    expected={'github':'readme_only','arxiv':'abstract_only','huggingface':'metadata_only'}
    assert page['metadata']['coverage']==expected[provider] and page['metadata']['version']
    if provider=='github':assert page['text']==README and now[0]>=6.1
    if provider=='arxiv':assert page['published_at']=='2024-01-01T00:00:00Z' and now[0]>=3.1
    if provider=='huggingface':assert page['metadata']['license']=='apache-2.0'


@pytest.mark.parametrize('provider',['github','arxiv','huggingface'])
def test_invalid_provider_response_refused(provider):
    c,_,_=client(bad=b'{"invalid":"payload"}')
    with pytest.raises(WebError):search_public(c,provider,'x',1)


@pytest.mark.parametrize('url',['https://api.github.com/search/code?q=x','https://api.github.com/user',
    'https://huggingface.co/api/whoami','https://huggingface.co/api/models/a/b/inference',
    'https://api.github.com/repos/a/b/contents/secret.py'])
def test_no_api_exception_for_other_routes(url):
    assert api_kind(url) is None
    c,calls,_=client()
    with pytest.raises(WebError):c.get(url,api=True)
    assert not calls


def test_read_apis_respect_source_domains_but_discovery_is_separate():
    c,calls,_=client(domains=('example.org',))
    search_public(c,'github','x',1)
    with pytest.raises(WebError):c.get('https://api.github.com/repos/fixture/model/readme',api=True)
    assert len(calls)==1
    c,_,_=client(domains=('github.com',))
    assert c.get('https://api.github.com/repos/fixture/model/readme',api=True).status==200


def test_observe_model_persists_typed_sources_and_reopens(tmp_path):
    op,vid,r,cid,o,d=setup(tmp_path)
    assert {s['metadata']['coverage'] for s in d['sources']}=={'metadata_only','model_card','configuration'}
    assert all(s['report_status']=='draft' for s in d['sources'])
    assert all(v[0]['epistemic_status']=='unknown' for v in d['design_map'].values())
    tid=d['target_id'];op.db.close()
    op=Operator(str(tmp_path/'observe.db'));d=ResearchEngine(op,vid).observer().dossier(tid)
    assert len(d['sources'])==3 and d['weakness_inversions']==[]


def citation(d):
    s=next(s for s in d['sources'] if s['metadata']['coverage']=='model_card')
    return dict(source_id=s['id'],quote='It struggles with long documents.')


def proposal(d):
    return dict(weakness='Long-document errors are reported in the fictional card',citations=[citation(d)],
        mechanism='Relevant context may be truncated; alternative: retrieval quality is poor',
        intervention='Compare chunked retrieval to the current document workflow',benefit='More supported document answers',
        baseline='Current workflow on exactly the same inputs; numeric result not yet measured',
        metric='Supported answer fraction; latency and unsupported claims as guardrails',
        success_rule='At least 10 percentage points higher support with no unsupported-answer increase',
        falsifier='No support gain or worse unsupported-answer rate',evaluation_set='20 manually authored document questions',
        holdout_rule='Lock ten unseen questions before tuning; never tune on holdout',
        stop_rule='Stop after one manual paired comparison or any new spending',tradeoffs='Retrieval errors and extra latency')


def test_claims_and_inversions_are_cited_unproven_and_do_not_execute():
    op,vid,r,cid,o,d=setup();tid=d['target_id']
    o.record_claim(tid,'architecture','reported','The source reports a decoder',citations=[dict(source_id=citation(d)['source_id'],quote='Fictional model uses a decoder architecture.')])
    o.record_claim(tid,'architecture','inferred','Chunking may address context loss',citations=[citation(d)],rationale='Could also be a retrieval issue; compare both explanations')
    before=op.db.execute('SELECT COUNT(*) FROM tool_receipts').fetchone()[0]
    o.invert_weakness(tid,**proposal(d));out=o.dossier(tid)
    assert out['weakness_inversions'][0]['status']=='proposed' and out['weakness_inversions'][0]['result'] is None
    assert out['claims'][1]['epistemic_status']=='inferred'
    assert op.db.execute('SELECT COUNT(*) FROM tool_receipts').fetchone()[0]==before
    assert all(s['report_status']=='draft' for s in out['sources'])
    o.record_claim(tid,'data','unknown','Training example inventory is unknown')
    assert o.dossier(tid)['claims'][-1]['evidence_state']=='no_evidence'


@pytest.mark.parametrize('change',[{'budget_cap':-1},{'budget_cap':1},{'budget_cap':float('nan')},{'baseline':''},{'falsifier':''},{'holdout_rule':''},{'citations':[]}])
def test_inversion_requires_evidence_and_complete_zero_cost_test_design(change):
    op,vid,r,cid,o,d=setup();p=proposal(d);p.update(change)
    with pytest.raises(ValueError):o.invert_weakness(d['target_id'],**p)
    assert o.dossier(d['target_id'])['weakness_inversions']==[]


def test_quarantine_tampering_fabrication_and_changed_snapshots_invalidate_claims():
    op,vid,r,cid,o,d=setup();tid=d['target_id'];ref=citation(d)
    with pytest.raises(ValueError):o.record_claim(tid,'limitations','reported','Bad quote',citations=[dict(source_id=ref['source_id'],quote='A made up quote')])
    with pytest.raises(ValueError):o.record_claim(tid,'architecture','inferred','No rationale',citations=[ref])
    o.record_claim(tid,'limitations','reported','Card reports a limitation',citations=[ref]);o.invert_weakness(tid,**proposal(d))
    op.db.execute("UPDATE web_sources SET status='quarantined' WHERE id=?",(ref['source_id'],));op.db.commit()
    assert o.dossier(tid)['claims'][0]['evidence_state']=='needs_review'
    with pytest.raises(ValueError):o.invert_weakness(tid,**proposal(d))
    op.db.execute("UPDATE web_sources SET status='retrieved',text_content='changed snapshot' WHERE id=?",(ref['source_id'],));op.db.commit()
    assert o.dossier(tid)['weakness_inversions'][0]['evidence_state']=='needs_review'


def test_target_run_citation_and_venture_ownership():
    op,vid,r,cid,o,d=setup();other=op.create_venture('other');foreign=ResearchEngine(op,other).observer()
    with pytest.raises(PermissionError):foreign.dossier(d['target_id'])
    with pytest.raises(PermissionError):foreign.record_claim(d['target_id'],'purpose','unknown','Unknown')
    cid2=r.open_contract('Other question','Other decision')
    with pytest.raises(PermissionError):o.create(cid2,'model','fixture/model',d['run_ids'])
    c,_,_=client();b=r.research_web(cid,queries=[],urls=['https://other.example/'],providers=[],policy=c.policy,client=c)
    with pytest.raises(PermissionError):o.record_claim(d['target_id'],'purpose','reported','Other source',citations=[dict(source_id=b['sources'][0]['id'],quote='Fictional model')])
    op.db.execute("UPDATE research_contracts SET status='closed' WHERE id=?",(cid,));op.db.commit()
    assert o.dossier(d['target_id'])
    with pytest.raises(PermissionError):o.invert_weakness(d['target_id'],**proposal(d))


def test_target_plans_only_public_text_sources():
    assert target_urls('repository','fixture/model')==['https://api.github.com/repos/fixture/model/readme']
    assert len(target_urls('model','fixture/model'))==3
    assert 'id_list=' in target_urls('paper','2401.12345v2')[0]
    for kind in ('creator','frontier-model'):assert target_urls(kind,'https://public.example/report')==['https://public.example/report']
    for value in ('../secret','a/b/c','a/b?token=x'):
        with pytest.raises(ValueError):target_urls('model',value)


def test_huggingface_redirect_retains_document_type_and_commit():
    revision='a'*40
    url='https://huggingface.co/api/resolve-cache/models/fixture/model/'+revision+'/README.md?download=true'
    page=extract_page(Response(url,200,{'content-type':'text/plain'},README.encode()))
    assert page['metadata']['kind']=='model_card' and page['metadata']['version']==revision


def test_configuration_is_source_reported_and_rejected_reports_invalidate_citations():
    op,vid,r,cid,o,d=setup()
    assert any(x['values'].get('num_hidden_layers')==4 for x in d['reported_configuration'])
    assert all(x['epistemic_status']=='reported' for x in d['reported_configuration'])
    ref=citation(d);o.record_claim(d['target_id'],'limitations','reported','Reported limit',citations=[ref])
    op.db.execute("UPDATE reports SET status='rejected' WHERE id=(SELECT report_id FROM web_sources WHERE id=?)",(ref['source_id'],));op.db.commit()
    assert o.dossier(d['target_id'])['claims'][0]['evidence_state']=='needs_review'


def test_markdown_limitations_produce_review_candidates_not_validated_inversions():
    op,vid,r,cid,o,d=setup();sid=citation(d)['source_id']
    text='A fictional card. ## Limitations The model may produce unsupported answers on unfamiliar topics. ## Training Unknown.'
    body=text.encode()
    op.db.execute('UPDATE web_sources SET text_content=?,body=?,body_hash=?,text_hash=? WHERE id=?',
        (text,body,hashlib.sha256(body).hexdigest(),hashlib.sha256(body).hexdigest(),sid));op.db.commit()
    out=o.dossier(d['target_id'])
    assert out['weakness_candidates'][0]['quote'] in text
    assert out['weakness_candidates'][0]['status']=='review_candidate_not_measured'
    assert out['weakness_inversions']==[]


def test_additive_migration_preserves_legacy_sources():
    op=Operator(':memory:');r=ResearchEngine(op,op.create_venture('fixture'))
    from ops.web_research import ensure_schema
    ensure_schema(op)
    op.db.execute('ALTER TABLE web_sources DROP COLUMN metadata_json');op.db.commit()
    r.observer()
    assert 'metadata_json' in {row['name'] for row in op.db.execute('PRAGMA table_info(web_sources)')}
