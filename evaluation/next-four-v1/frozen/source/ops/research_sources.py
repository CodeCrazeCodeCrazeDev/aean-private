"""Read-only scientific/model discovery. No weights, inference or repository execution."""
import base64
import json
import re
from urllib.parse import parse_qs, quote, urlencode, urlsplit
import xml.etree.ElementTree as ET

from .public_web import WebError

PROVIDERS=('wikipedia','crossref','bing-rss','github','arxiv','huggingface')
PART=r'(?!\.{1,2}(?:/|$))[A-Za-z0-9_.-]+'
ARXIV_ID=r'(?:\d{4}\.\d{4,5}|[a-zA-Z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?'
ATOM='{http://www.w3.org/2005/Atom}'


def api_kind(url):
    """Only documented public GET routes receive an API exception."""
    p=urlsplit(url);host=p.hostname;path=p.path
    if (host,path) in {('en.wikipedia.org','/w/api.php'),('api.crossref.org','/works')}:
        return 'discovery'
    if host=='api.github.com':
        if path=='/search/repositories':return 'discovery'
        if re.fullmatch('/repos/'+PART+'/'+PART+'/readme',path):return 'github_readme'
    if host=='export.arxiv.org' and path=='/api/query':
        return 'arxiv_abstract' if 'id_list' in parse_qs(p.query) else 'discovery'
    if host=='huggingface.co':
        if path=='/api/models':return 'discovery'
        if re.fullmatch('/api/models/'+PART+'/'+PART,path):return 'model_metadata'
    return None


def source_domain(url):
    kind=api_kind(url)
    if kind=='github_readme':return 'github.com'
    if kind=='arxiv_abstract':return 'arxiv.org'
    return urlsplit(url).hostname


def atom_entries(body):
    if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():raise WebError('XML entity definitions refused')
    try:root=ET.fromstring(body)
    except ET.ParseError:raise WebError('invalid arXiv Atom response')
    entries=root.findall(ATOM+'entry')
    if any('/api/errors' in e.findtext(ATOM+'id','') for e in entries):raise WebError('arXiv API returned an error')
    return entries


def search_specialist(client,provider,query,limit):
    if provider=='arxiv':
        url='https://export.arxiv.org/api/query?'+urlencode(dict(search_query='all:'+query,start=0,max_results=limit))
        response=client.get(url,api=True)
        if response.status!=200:raise WebError(f'arXiv search returned HTTP {response.status}')
        hits=[]
        for entry in atom_entries(response.body)[:limit]:
            ident=entry.findtext(ATOM+'id','').split('/abs/')[-1]
            if not re.fullmatch(ARXIV_ID,ident):continue
            hits.append(dict(title=entry.findtext(ATOM+'title',''),
                url='https://export.arxiv.org/api/query?'+urlencode({'id_list':ident}),
                snippet='Abstract only; '+entry.findtext(ATOM+'summary','')))
        return hits
    if provider=='github':
        url='https://api.github.com/search/repositories?'+urlencode(dict(q=query,per_page=limit))
    elif provider=='huggingface':
        url='https://huggingface.co/api/models?'+urlencode(dict(search=query,limit=limit))
    else:raise ValueError('unknown specialist provider')
    response=client.get(url,api=True)
    if response.status!=200:raise WebError(f'{provider} search returned HTTP {response.status}')
    try:
        data=json.loads(response.body)
        if provider=='github':
            if not isinstance(data,dict) or not isinstance(data.get('items'),list):raise ValueError()
            records=data['items']
        else:
            if not isinstance(data,list):raise ValueError()
            records=data
        hits=[]
        for item in records[:limit]:
            ident=item.get('full_name' if provider=='github' else 'id','')
            if not isinstance(ident,str) or not re.fullmatch(PART+'/'+PART,ident):continue
            if provider=='github':
                if item.get('private'):continue
                url='https://api.github.com/repos/'+ident+'/readme'
                snippet='Repository lead; README is not a replication. '+str(item.get('description') or '')
            else:
                url='https://huggingface.co/api/models/'+ident
                snippet='Model metadata lead; benchmarks and suitability remain unverified.'
            hits.append(dict(title=ident,url=url,snippet=snippet))
        return hits
    except (ValueError,TypeError,AttributeError):raise WebError(f'{provider} search returned invalid JSON structure')


def specialist_document(response):
    """Return decoded source text + provenance, or None for ordinary pages."""
    kind=api_kind(response.url)
    if kind not in ('github_readme','arxiv_abstract','model_metadata'):return None
    try:
        if kind=='arxiv_abstract':
            entries=atom_entries(response.body)
            if len(entries)!=1:raise WebError('one arXiv abstract was expected')
            entry=entries[0];ident=entry.findtext(ATOM+'id','').split('/abs/')[-1]
            if not re.fullmatch(ARXIV_ID,ident):raise WebError('invalid arXiv identifier')
            title=entry.findtext(ATOM+'title','')
            text=title+'\n'+entry.findtext(ATOM+'summary','')
            return dict(text=text,title=title,published_at=entry.findtext(ATOM+'published'),
                metadata=dict(kind=kind,coverage='abstract_only',version=ident,
                    citation_url='https://arxiv.org/abs/'+ident,license='unknown',
                    authors=[a.findtext(ATOM+'name','') for a in entry.findall(ATOM+'author')]))
        data=json.loads(response.body)
        if not isinstance(data,dict):raise ValueError()
        if kind=='github_readme':
            if data.get('encoding')!='base64' or data.get('type')!='file':raise WebError('expected a base64 README file')
            text=base64.b64decode(''.join(data['content'].split()),validate=True).decode('utf-8',errors='replace')
            return dict(text=text,title=data.get('name','README'),published_at=None,
                metadata=dict(kind=kind,coverage='readme_only',version=data.get('sha') or 'unknown',
                    version_type='git_blob_sha',citation_url=response.url,license='unknown'))
        if data.get('private'):raise WebError('private model metadata refused')
        card=data.get('cardData') or {}
        if not isinstance(card,dict):card={}
        return dict(text=json.dumps(data,ensure_ascii=False),title=data.get('id','Model metadata'),published_at=data.get('createdAt'),
            metadata=dict(kind=kind,coverage='metadata_only',version=data.get('sha') or 'unknown',
                citation_url='https://huggingface.co/'+response.url.split('/api/models/')[-1],
                license=card.get('license') or 'unknown',gated=data.get('gated',False)))
    except (ValueError,TypeError,KeyError,AttributeError):raise WebError('invalid specialist source document')


def target_urls(kind,target):
    """An operator-selected target, never a claim that it leads a leaderboard."""
    if kind=='repository':
        if not re.fullmatch(PART+'/'+PART,target):raise ValueError('repository target must be owner/repo')
        return ['https://api.github.com/repos/'+target+'/readme']
    if kind=='model':
        if not re.fullmatch(PART+'/'+PART,target):raise ValueError('model target must be organization/model')
        # Text files only. No model weights, custom Python, inference or execution.
        return ['https://huggingface.co/api/models/'+target,
                'https://huggingface.co/'+target+'/resolve/main/README.md',
                'https://huggingface.co/'+target+'/resolve/main/config.json']
    if kind=='paper':
        if not re.fullmatch(ARXIV_ID,target):raise ValueError('paper target must be an arXiv identifier')
        return ['https://export.arxiv.org/api/query?'+urlencode({'id_list':target})]
    if kind in ('creator','frontier-model'):
        from .public_web import canonical_url
        return [canonical_url(target)]
    raise ValueError('unknown observation target kind')
