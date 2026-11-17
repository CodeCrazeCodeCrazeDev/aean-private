"""Synthetic, zero-spending evidence-to-execution workflow; no external action."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ops.kernel import Operator
from ops.memory import MemorySystem
from ops.goals import GoalEngine
from ops.research import ResearchEngine
from ops.selfmodel import SelfModel


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    db=args.out/'synthetic-chain.sqlite3'
    if db.exists():p.error('choose a new directory; existing evidence is never overwritten')
    op=Operator(str(db))
    try:
        vid=op.create_venture('FICTIONAL evidence-chain demo')
        memory=MemorySystem(op,vid,principal_id='operator');goals=GoalEngine(op);research=ResearchEngine(op,vid,principal_id='operator');selfmodel=SelfModel(op)
        op.register_agent('FICTIONAL-reviewer','verifier')
        cid=research.open_contract('FICTIONAL: is manual review feasible?','Review one local synthetic record')
        hid=research.add_hypothesis(cid,'FICTIONAL reported capacity permits one local test')
        aid=op.store_artifact(vid,'FICTIONAL-log',content='FICTIONAL owner reports 15 free minutes',excerpt='FICTIONAL owner reports 15 free minutes')
        rid=op.submit_report(vid,'FICTIONAL-author','FICTIONAL owner reports 15 free minutes','reported_by_source',confidence=0,
                             evidence=[aid],known_at=time.time())
        op.verify_report(rid,'FICTIONAL-reviewer','supported','Automated fixture judgment, not a real human review')
        research.link_evidence(hid,rid,'supports')
        source=memory.admit('FICTIONAL 15 available minutes',importance=1,novelty=1,epistemic='reported',
                            source='FICTIONAL-log',valid_until=time.time()+3600,access_class='private')['id']
        conclusion=memory.consolidate([source],'FICTIONAL local test may be feasible')
        gid=goals.propose('Verify a synthetic workflow',success_metric='one auditable local record')
        goals.approve(gid)
        goals.lock_contract(gid,vid,guardrails={'minutes':5},non_goals=['customer contact','spending'],
                            abandonment=['premise corrected'],deadline=time.time()+3600)
        goals.review_contract(gid,reviewer='FICTIONAL-reviewer',seconds=1,source='FICTIONAL review-time fixture')
        tid=op.spawn_task(vid,'local_synthetic_record',{'goal_id':gid},budget_cap=0)
        op.bind_task_evidence(tid,vid,memory_ids=[conclusion],report_ids=[rid],expires_at=time.time()+3600)
        op.grant(vid,'tool:local_synthetic_record',1,'operator',expires_at=time.time()+3600)
        calls=[]
        def local_record(_):
            calls.append('local record only')
            return {'cost':0,'result':'synthetic local record'}
        values={'minutes':1,'spend':0}
        result=op.execute_tool(tid,vid,'fixture-worker','local_synthetic_record',values,local_record,idempotency_key='demo-once')
        replay=op.execute_tool(tid,vid,'fixture-worker','local_synthetic_record',values,local_record,idempotency_key='demo-once')
        changed=memory.correct(source,'FICTIONAL correction: zero available minutes')
        blocked=False
        try:op.execute_tool(tid,vid,'fixture-worker','local_synthetic_record',values,local_record,idempotency_key='after-correction')
        except PermissionError:blocked=True
        selfmodel.record_performance('local_evidence_chain',blocked,basis='synthetic',source_id='FICTIONAL demo',cost=0)
        deletion=memory.delete(source)
        assert blocked and len(calls)==1 and result==replay
        output=dict(synthetic_only=True,real_customer_participated=False,actual_human_review_seconds=None,
            new_spending=0,external_actions=0,callable_runs=len(calls),idempotent_replay=result==replay,
            correction_blocked_execution=blocked,correction=changed,deletion=deletion,
            observed_capability=selfmodel.capability('local_evidence_chain',basis='observed'),
            basis_note='Even the reported source and verifier here are fictional fixtures; no real business finding exists.')
        (args.out/'result.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
        print(json.dumps(output,indent=2))
    finally:op.db.close()


if __name__=='__main__':main()
