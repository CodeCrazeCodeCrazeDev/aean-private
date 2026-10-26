"""Venture-isolated coordination of AEAN's research and venture components.

Public reads create draft evidence. Planning, simulations and local Hive task
records never grant spending, messaging, training or deployment authority.
Legacy components with global tables run only in a dedicated workspace DB.
"""
from dataclasses import replace
import hashlib
import json
import math
import time

from .public_web import WebPolicy

SCHEMA='''
CREATE TABLE IF NOT EXISTS research_workspace(id INTEGER PRIMARY KEY CHECK(id=1),venture_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS research_jobs(
 id INTEGER PRIMARY KEY,venture_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,
 spec TEXT NOT NULL,refs TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS research_component_links(
 id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL,kind TEXT NOT NULL,ref_id INTEGER NOT NULL,
 detail TEXT NOT NULL,UNIQUE(job_id,kind,ref_id));
CREATE TABLE IF NOT EXISTS research_system_events(
 id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL,created_at REAL NOT NULL);
'''


def _text(value,name):
    if not isinstance(value,str) or not value.strip() or len(value)>4000:raise ValueError(f'{name} requires nonempty text (at most 4000 characters)')
    return value.strip()


class ResearchSystem:
    def __init__(self,op,venture_id):
        self.op=op;self.vid=venture_id
        self._isolate()
        existing=op.db.execute("SELECT 1 FROM sqlite_master WHERE name='research_workspace'").fetchone()
        if not existing:
            # Do not assign ownership retroactively to unscoped legacy content.
            tables={r['name'] for r in op.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ('reports','artifacts','tasks','memories','observations','phenomena','research_questions',
                          'goals','objectives','pain_records','simulations','hive_tasks','capability_perf'):
                if table in tables and op.db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone():
                    raise PermissionError('Use a fresh dedicated research workspace; legacy records require explicit scoped import')
        op.db.executescript(SCHEMA)
        row=op.db.execute('SELECT venture_id FROM research_workspace WHERE id=1').fetchone()
        if row and row['venture_id']!=venture_id:raise PermissionError('workspace belongs to another venture')
        op.db.execute('INSERT OR IGNORE INTO research_workspace VALUES(1,?)',(venture_id,));op.db.commit()
        from .perception import PerceptionFabric
        from .memory import MemorySystem
        from .hypotheses import HypothesisEngine
        from .discovery import DiscoveryEngine
        from .entrepreneur import EntrepreneurEngine
        from .simulate import SimulationEngine
        from .goals import GoalEngine
        from .selfmodel import SelfModel
        from .adversary import AdversarialFabric
        from .executive import ExecutiveCore
        from .self_improve import SelfImproveLoop
        from .hive import Hive
        from .research import ResearchEngine
        self.perception=PerceptionFabric(op);self.memory=MemorySystem(op)
        self.hypotheses=HypothesisEngine(op);self.discovery=DiscoveryEngine(op)
        self.entrepreneur=EntrepreneurEngine(op);self.simulation=SimulationEngine(op)
        self.goals=GoalEngine(op);self.self_model=SelfModel(op)
        self.executive=ExecutiveCore(op,venture_id);self.adversary=AdversarialFabric(op)
        self.improvement=SelfImproveLoop(op,venture_id);self.hive=Hive(op,venture_id)
        self.research=ResearchEngine(op,venture_id)
        self.name=op.db.execute('SELECT name FROM ventures WHERE id=?',(venture_id,)).fetchone()['name']

    def _isolate(self):
        ventures=self.op.db.execute('SELECT id FROM ventures').fetchall()
        if len(ventures)!=1 or ventures[0]['id']!=self.vid:
            raise PermissionError('ResearchSystem requires exactly one matching venture in a dedicated database')

    def _job(self,jid,editable=False):
        self._isolate()
        row=self.op.db.execute('SELECT * FROM research_jobs WHERE id=? AND venture_id=?',(jid,self.vid)).fetchone()
        if row is None:raise PermissionError('unknown or foreign research job')
        contract=self.op.db.execute('SELECT * FROM research_contracts WHERE id=? AND venture_id=?',(row['contract_id'],self.vid)).fetchone()
        if contract is None:raise PermissionError('job contract is not owned by this workspace')
        if editable and (row['status']=='closed' or contract['status']!='open'):raise PermissionError('research job is closed')
        return dict(row)|dict(spec=json.loads(row['spec']),refs=json.loads(row['refs']))

    def _event(self,jid,kind,detail):
        with self.op.db:self.op.db.execute('INSERT INTO research_system_events(job_id,kind,detail,created_at) VALUES(?,?,?,?)',(jid,kind,json.dumps(detail),time.time()))

    def _link(self,jid,kind,ref,detail=None):
        with self.op.db:self.op.db.execute('INSERT OR IGNORE INTO research_component_links(job_id,kind,ref_id,detail) VALUES(?,?,?,?)',(jid,kind,ref,json.dumps(detail or {})))

    def _done(self,job,stage,result):
        tid=job['refs']['dag'][stage]
        self.hive.complete_task(tid,json.dumps(result),cost=0.)

    def open(self,question,decision,*,metric,unknowns,falsifiers,max_cycles=2,max_requests=20,max_seconds=120.):
        self._isolate()
        for value,name in ((question,'question'),(decision,'decision'),(metric,'metric')):_text(value,name)
        for values,name in ((unknowns,'unknowns'),(falsifiers,'falsifiers')):
            if not isinstance(values,list) or not 1<=len(values)<=10:raise ValueError(f'{name} requires 1..10 items')
            for value in values:_text(value,name)
        if isinstance(max_cycles,bool) or not isinstance(max_cycles,int) or not 1<=max_cycles<=3:raise ValueError('max_cycles must be 1..3')
        policy=WebPolicy(max_requests=max_requests,max_seconds=max_seconds)
        cid=self.research.open_contract(question,decision,falsifiers=json.dumps(falsifiers),
            stop_rule=f'{max_cycles} acquisition cycles / {max_requests} HTTP requests / {max_seconds} acquisition seconds; zero new spending')
        gid=self.goals.propose(question,cost=0,success_metric=metric,source=f'contract:{cid}',external=True)
        oid=self.executive.compile_goal(question,outcome=decision,metrics=[metric],budget=0,authority_level=0,
            constraints=['zero new spending','public read only','independent evidence review before consequential claims'],
            non_goals=['contact people','download weights','execute retrieved code','deploy or train automatically'])
        qid=self.discovery.decompose(question,unknowns=unknowns,critical_unc=unknowns)
        pid=self.hypotheses.record_phenomenon(question,source=f'contract:{cid}',context='Research question, not an observed business outcome')
        h0=self.hypotheses.unknown(pid)
        dag={}
        for stage,deps in (('acquire',[]),('index',['acquire']),('hypothesize',[]),('challenge',['index','hypothesize']),('decide',['challenge'])):
            dag[stage]=self.hive.add_task(f'contract:{cid}:{stage}',depends_on=[dag[d] for d in deps])
        refs=dict(goal=gid,objective=oid,question=qid,phenomenon=pid,h0=h0,dag=dag)
        spec=dict(question=question,decision=decision,metric=metric,unknowns=unknowns,falsifiers=falsifiers,
            max_cycles=max_cycles,max_requests=policy.max_requests,max_seconds=policy.max_seconds,new_spending_cap=0)
        with self.op.db:
            jid=self.op.db.execute("INSERT INTO research_jobs(venture_id,contract_id,spec,refs,status,created_at) VALUES(?,?,?,?,'planned',?)",(self.vid,cid,json.dumps(spec),json.dumps(refs),time.time())).lastrowid
        self._done(self._job(jid),'hypothesize',{'h0':h0,'interpretation':'Unknown remains a valid explanation; add competing falsifiable hypotheses.'})
        self._event(jid,'opened',dict(contract_id=cid,refs=refs,limits=spec))
        return jid

    def propose(self,jid,claim,*,mechanism,predictions,falsifiers,alternatives,hclass='mechanistic'):
        job=self._job(jid,True)
        for v,n in ((claim,'claim'),(mechanism,'mechanism')):_text(v,n)
        for seq in (predictions,falsifiers,alternatives):
            if not isinstance(seq,list) or not seq:raise ValueError('predictions, falsifiers and alternatives must be nonempty lists')
            for v in seq:_text(v,'hypothesis item')
        hid=self.hypotheses.propose(job['refs']['phenomenon'],claim,mechanism=mechanism,predictions=predictions,
            falsifiers=falsifiers,alternatives=alternatives,hclass=hclass,contract_id=job['contract_id'])
        rid=self.research.add_hypothesis(job['contract_id'],claim)
        self.research.generate_attacks(rid)
        self._link(jid,'hypothesis',hid,dict(research_hypothesis=rid))
        self._event(jid,'hypothesis_proposed',dict(hypothesis_id=hid,research_hypothesis=rid,status='untested'))
        return hid

    def acquire(self,jid,*,queries=None,urls=(),providers=('github','arxiv','huggingface'),policy=None,client=None):
        job=self._job(jid,True);s=job['spec']
        runs=self.op.db.execute('SELECT * FROM web_runs WHERE contract_id=?',(job['contract_id'],)).fetchall() if self.op.db.execute("SELECT 1 FROM sqlite_master WHERE name='web_runs'").fetchone() else []
        requests=sum(r['requests_used'] for r in runs)
        seconds=sum(max(0,(r['completed_at'] or time.time())-r['started_at']) for r in runs)
        if len(runs)>=s['max_cycles'] or requests>=s['max_requests'] or seconds>=s['max_seconds']:
            raise PermissionError('job acquisition limit exhausted; review the existing evidence or open a new contract')
        chosen=policy or WebPolicy(max_requests=s['max_requests']-requests,max_seconds=max(.1,s['max_seconds']-seconds))
        if chosen.max_requests>s['max_requests']-requests or chosen.max_seconds>s['max_seconds']-seconds:
            raise PermissionError('acquisition policy exceeds the remaining job limits')
        self.op.require(self.vid,'tool:public_web',1,'research-system')
        with self.op.db:self.op.db.execute("UPDATE research_jobs SET status='researching' WHERE id=?",(jid,))
        self._event(jid,'acquisition_started',dict(requests_remaining=s['max_requests']-requests))
        try:
            brief=self.research.research_web(job['contract_id'],queries=queries,urls=urls,providers=providers,policy=chosen,client=client)
            self._done(job,'acquire',dict(run_id=brief['run_id'],status=brief['status']))
            indexed=self._index(job,brief)
            self._done(job,'index',indexed)
            self.perception.observe('research-system',f'job:{jid}:retrieved_source_count',float(indexed['accepted']),provenance='local acquisition telemetry, not source truth')
            self.self_model.record_performance(f'job:{jid}:retrieval_integrity',indexed['accepted']>0,context='Operational retrieval only; not factual accuracy')
            with self.op.db:self.op.db.execute("UPDATE research_jobs SET status='awaiting_review' WHERE id=?",(jid,))
            self._event(jid,'acquisition_completed',dict(run_id=brief['run_id'],indexed=indexed,requests_used=brief['requests_used']))
            return brief
        except Exception as exc:
            with self.op.db:self.op.db.execute("UPDATE research_jobs SET status='acquisition_failed' WHERE id=?",(jid,))
            self._event(jid,'acquisition_failed',{'error':type(exc).__name__})
            raise

    def _source_ok(self,row):
        return bool(row and row['status'] in ('retrieved','cached') and row['report_status']!='rejected' and row['body'] and row['text_content']
            and hashlib.sha256(row['body']).hexdigest()==row['body_hash'] and hashlib.sha256(row['text_content'].encode()).hexdigest()==row['text_hash'])

    def _index(self,job,brief):
        count=0
        for card in brief['sources']:
            row=self.op.db.execute('SELECT s.*,r.status report_status FROM web_sources s LEFT JOIN reports r ON r.id=s.report_id WHERE s.id=? AND s.venture_id=?',(card['id'],self.vid)).fetchone()
            if not self._source_ok(row):continue
            count+=1
            if self.op.db.execute("SELECT 1 FROM research_component_links WHERE job_id=? AND kind='source' AND ref_id=?",(job['id'],row['id'])).fetchone():continue
            self._link(job['id'],'source',row['id'])
            memory=self.memory.admit('Unverified source: '+row['excerpt'],epistemic='reported',confidence=0,
                source=row['final_url'],provenance=f"web-source:{row['id']}:{row['text_hash']}",novelty=1,importance=1,usefulness=1,
                valid_until=row['retrieved_at']+86400,access_class='public')
            if memory.get('stored'):self._link(job['id'],'source_memory',row['id'],{'memory_id':memory['id']})
            kind=json.loads(row['metadata_json'] or '{}').get('kind')
            stype='code' if kind=='github_readme' else 'preprint' if kind=='arxiv_abstract' else 'documentation'
            sid=self.discovery.add_source(row['final_url'],stype,quality=0,note='Source retrieved; relevance, truth and independence unassessed')
            self._link(job['id'],'discovery_source',sid,{'web_source':row['id']})
        return dict(accepted=count,basis='retrieval integrity only')

    def link_report(self,jid,hid,report_id,direction):
        job=self._job(jid,True)
        link=self.op.db.execute("SELECT detail FROM research_component_links WHERE job_id=? AND kind='hypothesis' AND ref_id=?",(jid,hid)).fetchone()
        report=self.op.db.execute('SELECT venture_id,task_id FROM reports WHERE id=?',(report_id,)).fetchone()
        if not link or not report or report['venture_id']!=self.vid:raise PermissionError('foreign hypothesis or report')
        run=self.op.db.execute('SELECT contract_id FROM web_runs WHERE task_id=?',(report['task_id'],)).fetchone()
        if not run or run['contract_id']!=job['contract_id']:raise PermissionError('report is outside this research contract')
        self.research.link_evidence(json.loads(link['detail'])['research_hypothesis'],report_id,direction)
        self._event(jid,'evidence_linked',dict(hypothesis=hid,report=report_id,direction=direction,note='Draft links do not update belief or establish support.'))

    def audit(self,jid):
        job=self._job(jid,True)
        findings=self.adversary.sweep()
        critique=self.executive.adversarial_review(dict(assumptions=job['spec']['unknowns'],predictions=job['spec']['falsifiers'],cost=0,budget=0))
        self._done(job,'challenge',dict(findings=findings,critique=critique))
        self._event(jid,'challenged',dict(findings=findings,critique=critique))
        return dict(findings=findings,critique=critique,independent_review=False,scope='Deterministic local checks; independent review remains required')

    def simulate(self,jid,*,seed=7,runs=2,horizon=4):
        job=self._job(jid,True)
        if any(isinstance(x,bool) or not isinstance(x,int) for x in (seed,runs,horizon)) or not 1<=runs<=4 or not 1<=horizon<=12:raise ValueError('simulation bounds: integer seed, runs 1..4, horizon 1..12')
        from eval.baselines import rules_policy
        policies={'rules':rules_policy,'wait':lambda env:(0,[0.,0.,0.,0.])}
        result={sc:self.simulation.compare(policies,seed=seed,runs=runs,horizon=horizon,scenario=sc) for sc in ('base','stress_cash')}
        payload=dict(basis='synthetic',not_customer_evidence=True,seed=seed,runs=runs,horizon=horizon,results=result)
        self._event(jid,'simulated',payload)
        return payload

    def assess_business(self,jid,*,session_id=None,economics=None):
        job=self._job(jid,True);pain={'pass':False,'reason':'No confirmed, consented owner interview linked'}
        if session_id:
            tables={r['name'] for r in self.op.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            session=self.op.db.execute('SELECT * FROM interview_sessions WHERE id=? AND venture_id=?',(session_id,self.vid)).fetchone() if 'interview_sessions' in tables else None
            if not session or session['status']!='confirmed' or not session['eligible']:raise PermissionError('interview must be confirmed, eligible, and owned by this workspace')
            pain=self.entrepreneur.pain_gate(self.name,session['pain_id'])
        unit=None
        if economics is not None:
            if not pain['pass']:raise PermissionError('owner evidence is required before business economics')
            if set(economics)!={'cac','ltv','margin','payback_months','churn','currency'}:raise ValueError('economics requires CAC, LTV, margin, payback_months, churn, currency')
            if economics['currency'] not in ('KES','USD','EUR','GBP'):raise ValueError('state one currency; no automatic FX conversion')
            for k,v in economics.items():
                if k!='currency' and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)):raise ValueError('financial values must be finite numbers')
            unit=self.entrepreneur.unit_economics(self.name,**{k:v for k,v in economics.items() if k!='currency'})
            unit.update(currency=economics['currency'],basis='operator_supplied_assumptions',measurement_verified=False)
        action='interview_consenting_owners' if not pain['pass'] else 'measure_unit_economics' if unit is None else 'kill_or_pivot_proposal' if unit['verdict']!='healthy' else 'review_small_experiment'
        result=dict(pain_gate=pain,unit_economics=unit,action=action,build_authorized=False,new_spending=0,
            allocation=self.entrepreneur.allocate([],0),note='Research and assumptions do not establish demand or measured economics; final actions remain operator decisions.')
        self._event(jid,'business_assessed',result)
        return result

    def solution(self,jid,solution):
        job=self._job(jid,True);sid=self.entrepreneur.propose_solution(job['spec']['question'],_text(solution,'solution'))
        self._link(jid,'solution',sid);self._event(jid,'solution_proposed',{'solution_id':sid,'status':'proposed'})
        return sid

    def kill_or_pivot(self,jid,sid,*,reason,new_solution=None):
        job=self._job(jid,True);_text(reason,'reason')
        if not self.op.db.execute("SELECT 1 FROM research_component_links WHERE job_id=? AND kind='solution' AND ref_id=?",(jid,sid)).fetchone():raise PermissionError('solution is outside this job')
        if new_solution is not None:_text(new_solution,'new solution')
        result=self.entrepreneur.kill(sid,reason)
        if new_solution is not None:
            ref=self.entrepreneur.pivot(job['spec']['question'],new_solution);self._link(jid,'solution',ref);result['pivot_id']=ref
        self._event(jid,'solution_decision',result)
        return result

    def prepare_improvement(self,jid,*,capability,baseline,target,mechanism,falsifier):
        job=self._job(jid,True)
        for v,n in ((capability,'capability'),(mechanism,'mechanism'),(falsifier,'falsifier')):_text(v,n)
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in (baseline,target)) or target<=baseline:raise ValueError('require 0 <= baseline < target <= 1')
        name=f'job:{jid}:{capability}'
        gap=self.improvement.record_capability(name,baseline,target);self.improvement.diagnose(gap,mechanism)
        candidate=self.improvement.propose(gap,mechanism,cost=0,risk=.1,expected_gain=target-baseline,falsifiers=falsifier)
        evaluation=self.improvement.lock_eval_contract(candidate,name,primary_metric=capability,baseline=baseline,min_delta=target-baseline,
            min_samples=20,regression_set=['unsupported_claims','answerable_coverage'],budget=0)
        result=dict(candidate_id=candidate,eval_contract=evaluation,status='contracted_not_evaluated',baseline_status='operator_supplied',holdout_required=True,promotion_authorized=False)
        self._link(jid,'improvement',candidate);self._event(jid,'improvement_proposed',result)
        return result

    def brief(self,jid):
        job=self._job(jid);sources=[]
        for link in self.op.db.execute("SELECT * FROM research_component_links WHERE job_id=? AND kind='source_memory'",(jid,)):
            row=self.op.db.execute('SELECT s.*,r.status report_status FROM web_sources s LEFT JOIN reports r ON r.id=s.report_id WHERE s.id=?',(link['ref_id'],)).fetchone()
            usable=self._source_ok(row) and time.time()-row['retrieved_at']<86400
            if not usable:
                with self.op.db:self.op.db.execute("UPDATE memories SET epistemic='deprecated',confidence=0 WHERE id=?",(json.loads(link['detail'])['memory_id'],))
            sources.append(dict(source_id=link['ref_id'],usable=usable,report_status=row['report_status'] if row else 'missing'))
        return dict(job_id=jid,venture=self.name,status=job['status'],spec=job['spec'],refs=job['refs'],sources=sources,
            external_research=self.research.web_brief(job['contract_id']),
            hypotheses=self.hypotheses.explanation_set(job['refs']['phenomenon']),research_board=self.research.board(job['contract_id']),
            retrieval_capability=self.self_model.capability(f'job:{jid}:retrieval_integrity'),
            events=[dict(id=r['id'],kind=r['kind'],detail=json.loads(r['detail']),created_at=r['created_at']) for r in self.op.db.execute('SELECT * FROM research_system_events WHERE job_id=? ORDER BY id',(jid,))],
            authority=dict(public_get='kernel permission required',new_spending_cap=0,messaging=False,deploy=False,train=False),
            limitations=['Source claims stay draft until independently reviewed.','Priors, source quality and heuristic fusion are not calibrated truth probabilities.',
                'Local deterministic critiques and Hive task records are not independent agents or independent scientific replications.',
                'Synthetic simulation cannot satisfy customer pain or measured economics gates.','Legacy standalone modules require this isolated workspace for safe composition.'])

    def close(self,jid,reason):
        job=self._job(jid,True);_text(reason,'reason')
        with self.op.db:
            self.op.db.execute("UPDATE research_jobs SET status='closed' WHERE id=?",(jid,))
            self.op.db.execute("UPDATE research_contracts SET status='closed' WHERE id=?",(job['contract_id'],))
        self._event(jid,'closed',{'reason':reason})

    def reopen(self,jid,reason):
        job=self._job(jid);_text(reason,'reason')
        if job['status']!='closed':raise ValueError('only a closed job can be reopened')
        with self.op.db:
            self.op.db.execute("UPDATE research_jobs SET status='awaiting_review' WHERE id=?",(jid,))
            self.op.db.execute("UPDATE research_contracts SET status='open' WHERE id=?",(job['contract_id'],))
        self._event(jid,'reopened',{'reason':reason,'limits_reset':False})
