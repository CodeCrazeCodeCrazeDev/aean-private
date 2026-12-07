"""Public design dossiers and weakness -> falsifiable experiment proposals.

This workbench does not infer private weights, accept benchmark claims as
measurements, contact creators, or execute the experiments it records.
"""
import hashlib
import json
import math
import re
import time

from .research_sources import target_urls
from .web_research import _contract,ensure_schema

ASPECTS=('purpose','architecture','training','data','evaluation','deployment','limitations')
SCHEMA='''
CREATE TABLE IF NOT EXISTS research_targets(
 id INTEGER PRIMARY KEY,venture_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,
 kind TEXT NOT NULL,target TEXT NOT NULL,run_ids TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS design_claims(
 id INTEGER PRIMARY KEY,target_id INTEGER NOT NULL,aspect TEXT NOT NULL,
 epistemic_status TEXT NOT NULL,statement TEXT NOT NULL,citations TEXT NOT NULL,
 rationale TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS weakness_inversions(
 id INTEGER PRIMARY KEY,target_id INTEGER NOT NULL,proposal TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'proposed',created_at REAL NOT NULL);
'''


def _required(value,name,limit=4000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError(f'{name} must be nonempty text of at most {limit} characters')
    return value.strip()


class ResearchObserver:
    def __init__(self,engine):
        self.engine=engine;self.op=engine.op;self.vid=engine.vid
        ensure_schema(self.op);self.op.db.executescript(SCHEMA);self.op.db.commit()

    def _target(self,target_id,editable=False):
        row=self.op.db.execute('SELECT * FROM research_targets WHERE id=?',(target_id,)).fetchone()
        if row is None:raise ValueError('unknown research target')
        if row['venture_id']!=self.vid:raise PermissionError('target belongs to another venture')
        contract=_contract(self.engine,row['contract_id'])
        if editable and contract['status']!='open':raise PermissionError('research contract is not open')
        return row

    def create(self,contract_id,kind,target,run_ids):
        self.engine._authorize_write()
        c=_contract(self.engine,contract_id)
        if c['status']!='open':raise PermissionError('research contract is not open')
        target_urls(kind,target)  # validate the selected public target
        ids=list(dict.fromkeys(run_ids))
        if not ids:raise ValueError('at least one research run is required')
        for rid in ids:
            if not self.op.db.execute('SELECT 1 FROM web_runs WHERE id=? AND venture_id=? AND contract_id=?',(rid,self.vid,contract_id)).fetchone():
                raise PermissionError('run must belong to this venture and contract')
        with self.op.db:
            return self.op.db.execute('INSERT INTO research_targets(venture_id,contract_id,kind,target,run_ids,created_at) VALUES(?,?,?,?,?,?)',
                (self.vid,contract_id,kind,target,json.dumps(ids),time.time())).lastrowid

    def observe(self,contract_id,kind,target,*,urls=(),**options):
        """One bounded public read run, then a persistent reviewable dossier."""
        sources=list(dict.fromkeys(target_urls(kind,target)+list(urls)))
        brief=self.engine.research_web(contract_id,urls=sources,**options)
        tid=self.create(contract_id,kind,target,[brief['run_id']])
        return self.dossier(tid)

    def _citations(self,target,citations):
        if not isinstance(citations,list) or len(citations)>8:raise ValueError('citations must be a list of at most eight items')
        result=[]
        for citation in citations:
            if not isinstance(citation,dict):raise ValueError('citation must contain source_id and quote')
            source=self.op.db.execute('SELECT * FROM web_sources WHERE id=? AND venture_id=?',(citation.get('source_id'),self.vid)).fetchone()
            if source is None or source['run_id'] not in json.loads(target['run_ids']):raise PermissionError('citation is outside this target research')
            if source['status'] not in ('retrieved','cached'):raise ValueError('citation needs a retrieved, non-quarantined snapshot')
            report=self.op.db.execute('SELECT status FROM reports WHERE id=?',(source['report_id'],)).fetchone()
            if report is None or report['status']=='rejected':raise ValueError('source report is missing or rejected')
            text=source['text_content'];body=source['body']
            if not text or not body or hashlib.sha256(text.encode()).hexdigest()!=source['text_hash'] or hashlib.sha256(body).hexdigest()!=source['body_hash']:
                raise ValueError('source snapshot integrity check failed')
            if citation.get('text_hash') and citation['text_hash']!=source['text_hash']:
                raise ValueError('cited snapshot has changed')
            quote=_required(citation.get('quote'),'citation quote',500)
            if len(quote.split())>25:raise ValueError('keep citation quotations to at most 25 words')
            if quote not in text:raise ValueError('citation quote must occur verbatim in the stored source text')
            relation=citation.get('relation','supports')
            if relation not in ('supports','opposes','context'):raise ValueError('invalid citation relation')
            result.append(dict(source_id=source['id'],quote=quote,relation=relation,
                text_hash=source['text_hash'],url=source['final_url'],retrieved_at=source['retrieved_at']))
        return result

    def record_claim(self,target_id,aspect,status,statement,*,citations=(),rationale=''):
        self.engine._authorize_write()
        target=self._target(target_id,editable=True)
        if aspect not in ASPECTS:raise ValueError('invalid design aspect')
        if status not in ('reported','inferred','unknown'):raise ValueError('status must be reported, inferred or unknown')
        statement=_required(statement,'statement')
        refs=self._citations(target,list(citations))
        if status!='unknown' and not refs:raise ValueError('reported and inferred claims need source citations')
        if status=='inferred':rationale=_required(rationale,'inference rationale and alternatives')
        with self.op.db:
            return self.op.db.execute('INSERT INTO design_claims(target_id,aspect,epistemic_status,statement,citations,rationale,created_at) VALUES(?,?,?,?,?,?,?)',
                (target_id,aspect,status,statement,json.dumps(refs),rationale,time.time())).lastrowid

    def invert_weakness(self,target_id,*,weakness,citations,mechanism,intervention,benefit,
                        baseline,metric,success_rule,falsifier,evaluation_set,holdout_rule,
                        stop_rule,tradeoffs,budget_cap=0):
        """Record an untested idea. A limitation never establishes its own cure."""
        self.engine._authorize_write()
        target=self._target(target_id,editable=True)
        fields=dict(weakness=weakness,mechanism=mechanism,intervention=intervention,benefit=benefit,
            baseline=baseline,metric=metric,success_rule=success_rule,falsifier=falsifier,
            evaluation_set=evaluation_set,holdout_rule=holdout_rule,stop_rule=stop_rule,tradeoffs=tradeoffs)
        fields={k:_required(v,k) for k,v in fields.items()}
        if isinstance(budget_cap,bool) or not isinstance(budget_cap,(int,float)) or not math.isfinite(budget_cap) or budget_cap!=0:
            raise ValueError('this research phase has a zero new-spending limit')
        refs=self._citations(target,list(citations))
        if not any(c['relation']=='supports' for c in refs):raise ValueError('a reported weakness needs supporting source evidence')
        fields.update(citations=refs,budget_cap=0,weakness_status='reported_not_measured',
            mechanism_status='hypothesis',result=None,execution='requires_operator_review')
        with self.op.db:
            return self.op.db.execute('INSERT INTO weakness_inversions(target_id,proposal,created_at) VALUES(?,?,?)',
                (target_id,json.dumps(fields),time.time())).lastrowid

    def dossier(self,target_id):
        self.engine._authorize_read()
        target=self._target(target_id)
        briefs=[self.engine.web_brief(target['contract_id'],rid) for rid in json.loads(target['run_ids'])]
        sources=[s for b in briefs for s in b['sources']]
        configuration=[];candidates=[]
        for source in sources:
            if source['status'] not in ('retrieved','cached'):continue
            row=self.op.db.execute('SELECT * FROM web_sources WHERE id=?',(source['id'],)).fetchone()
            text=row['text_content'] or ''
            if hashlib.sha256(text.encode()).hexdigest()!=source['text_hash'] or not row['body'] or hashlib.sha256(row['body']).hexdigest()!=source['body_hash']:
                source['snapshot_integrity']='failed';continue
            source['snapshot_integrity']='intact'
            if source['metadata'].get('coverage') in ('configuration','metadata_only'):
                try:
                    data=json.loads(text)
                    if source['metadata']['coverage']=='metadata_only':data=data.get('config',{})
                    keys=('architectures','model_type','hidden_size','intermediate_size','num_hidden_layers',
                        'num_attention_heads','num_key_value_heads','max_position_embeddings','vocab_size','torch_dtype')
                    values={k:data[k] for k in keys if k in data}
                    if values:configuration.append(dict(source_id=source['id'],text_hash=source['text_hash'],
                        epistemic_status='reported',version=source['metadata'].get('version'),values=values))
                except (ValueError,TypeError,AttributeError):pass
            # A section label is a discovery hint, never a measured failure.
            match=re.search(r'(?i)(?:#{1,4} limitations\s+)(.{30,1000}?)(?: #{1,4} |$)',text)
            if match:
                quote=' '.join(match.group(1).split()[:16])
                candidates.append(dict(source_id=source['id'],quote=quote,text_hash=source['text_hash'],
                    status='review_candidate_not_measured',next_step='Confirm relevance, then supply a baseline, falsifier and evaluation plan.'))
        claims=[]
        for row in self.op.db.execute('SELECT * FROM design_claims WHERE target_id=? ORDER BY id',(target_id,)):
            claim=dict(row);claim['citations']=json.loads(claim['citations'])
            # Revalidate current source status + hashes; stale claims stay visible
            # but cannot silently remain usable after quarantine or tampering.
            try:self._citations(target,claim['citations']);claim['evidence_state']='snapshot_intact' if claim['citations'] else 'no_evidence'
            except (ValueError,PermissionError):claim['evidence_state']='needs_review'
            claims.append(claim)
        inversions=[]
        for row in self.op.db.execute('SELECT * FROM weakness_inversions WHERE target_id=? ORDER BY id',(target_id,)):
            proposal=json.loads(row['proposal']);state='snapshot_intact'
            try:self._citations(target,proposal['citations'])
            except (ValueError,PermissionError):state='needs_review'
            inversions.append(dict(id=row['id'],status=row['status'],evidence_state=state,**proposal))
        return dict(target_id=target_id,contract_id=target['contract_id'],kind=target['kind'],target=target['target'],
            run_ids=json.loads(target['run_ids']),sources=sources,claims=claims,weakness_inversions=inversions,
            reported_configuration=configuration,weakness_candidates=candidates,
            design_map={aspect:[c for c in claims if c['aspect']==aspect] or [dict(epistemic_status='unknown',statement='No reviewed evidence recorded yet.')]
                        for aspect in ASPECTS},
            conclusion='Public evidence dossier; no independent replication or successful improvement established.',
            limits=['Frontier is an operator-selected target label, not a measured ranking.',
                    'Reported architecture and benchmarks remain source claims; inferred mechanisms remain hypotheses.',
                    'Undisclosed weights, training data and private design details remain unknown.',
                    'Model cards, abstracts and repository text have explicit coverage limits.',
                    'No weights downloaded, code executed, paid inference, training or messages sent.'])


def markdown_dossier(dossier):
    # Serialize analytical fields as JSON so source-derived markup cannot become
    # executable content. This is a portable review artifact, not an LLM prompt.
    text='# AEAN public design and weakness inversion\n\n'+dossier['conclusion']+'\n\n'
    data={k:v for k,v in dossier.items() if k!='sources'}
    text+='```json\n'+json.dumps(data,indent=2,ensure_ascii=False).replace('`','\\u0060')+'\n```\n\n'
    for s in dossier['sources']:
        text+=f"- Source {s['id']}: <{s['final_url'] or s['requested_url']}> ({s['status']})\n"
    return text
