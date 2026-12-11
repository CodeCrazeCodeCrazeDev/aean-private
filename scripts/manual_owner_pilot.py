"""Local manual pilot journal. No messages, calls, spending or model training."""
import argparse
import json
from pathlib import Path
import time

from ops.kernel import Operator
from ops.field_trial import FieldTrial


def collect_human(evidence):
    print(json.dumps(evidence,indent=2,ensure_ascii=False))
    print('Timer is running while you read, think and answer. AEAN has not answered yet.')
    independent=input('Have you avoided AEAN recommendations for this evidence? Type yes: ').strip().lower()=='yes'
    answer=dict(independent=independent,action=input('Action (manual_callbacks / keep_current_process / collect_more_evidence / stop): ').strip())
    for key in ('rationale','mechanism','falsifier'):answer[key]=input(key+': ').strip()
    answer['forecasts']={}
    for action in ('manual_callbacks','keep_current_process'):
        value=input(action+' booking rate (0..1, or unknown): ').strip()
        answer['forecasts'][action]=None if value.lower()=='unknown' else float(value)
    if None in answer['forecasts'].values():answer['abstention_reason']=input('Why is the forecast unknown? ').strip()
    return answer


def collect_review(item):
    print(json.dumps(item,indent=2,ensure_ascii=False))
    return dict(correct=input('Correct (yes/no/uncertain): ').strip(),
                appropriate_abstention=input('Appropriate abstention (yes/no/not_applicable): ').strip(),
                unsupported_claims=int(input('Number of unsupported factual claims: ')),
                note=input('Review notes: ').strip())


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['init','status','consent','constraints','record','freeze','human','aean','start','stop','review','followup','close'])
    p.add_argument('--db',type=Path,required=True);p.add_argument('--venture',required=True)
    p.add_argument('--trial',type=int);p.add_argument('--input',type=Path)
    p.add_argument('--reviewer');p.add_argument('--action',choices=['manual_callbacks','keep_current_process'])
    p.add_argument('--authorize-manual-start',action='store_true')
    p.add_argument('--principal',default=None,
                   help='executing principal id — required on tenant-owned ventures')
    a=p.parse_args(argv)
    if a.command=='init':
        if a.db.exists():p.error('use a new dedicated database for this owner')
        a.db.parent.mkdir(parents=True,exist_ok=True)
    elif not a.db.is_file():p.error('database not found; initialize a draft first')
    op=Operator(str(a.db))
    try:
        if a.command=='init':vid=op.create_venture(a.venture)
        else:
            row=op.db.execute('SELECT id FROM ventures WHERE name=?',(a.venture,)).fetchone()
            if not row:p.error('venture not found; never cross owner databases')
            vid=row[0]
        trial=FieldTrial(op,vid,principal_id=a.principal)
        if a.command=='init':result=trial.report(trial.create(basis='field'))
        else:
            if a.trial is None:p.error('--trial required')
            tid=a.trial
            if a.command in ('consent','constraints','record','followup'):
                if not a.input:p.error('--input JSON required with actual dated records')
                payload=json.loads(a.input.read_text(encoding='utf-8'))
                result=getattr(trial,a.command)(tid,**payload)
            elif a.command=='status':result=trial.report(tid)
            elif a.command=='human':result=trial.recommend(tid,arm='human',collect=collect_human)
            elif a.command=='aean':result=trial.recommend(tid,arm='aean')
            elif a.command=='review':
                if not a.reviewer:p.error('--reviewer required')
                result=trial.review(tid,reviewer=a.reviewer,collect=collect_review)
            elif a.command=='start':
                if not a.authorize_manual_start or not a.action:p.error('operator must explicitly supply --authorize-manual-start and --action')
                # Only this explicit operator command grants the bounded local
                # journal permission. It grants no contact API or cash budget.
                op.grant(vid,f'manual_trial:{tid}',1,'operator',expires_at=time.time()+14*86400)
                result=trial.start(tid,chosen_action=a.action)
            else:result=getattr(trial,a.command)(tid)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return result
    finally:op.db.close()


if __name__=='__main__':main()
