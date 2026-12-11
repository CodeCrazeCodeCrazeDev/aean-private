"""Fictional commercial-cycle smoke run; no real customer or money involved."""
import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from ops.commercial import CommercialCycle, SCOPES
from ops.customer import run_interview
from ops.kernel import Operator


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True)
    args=parser.parse_args(argv)
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    path=out/'synthetic-commerce.sqlite3'
    if path.exists():parser.error('choose a new directory; an existing journal is never overwritten')
    op=Operator(str(path))
    try:
        answers=dict(who='FICTIONAL demonstration owner',frequency='10 calls per week',cost='KES 1200',
                     current='Voicemail',inadequacy='Bookings may be lost before callbacks',wtp='KES 1500 per month',
                     objection='Existing phone and owner time only')
        with redirect_stdout(io.StringIO()):
            run_interview(lambda k,q:'yes' if k.endswith('_confirm') or k=='review' else answers.get(k,'skip'),
                          op=op,venture='synthetic-commerce',session_id='fictional-only',default_currency='KES',
                          contact_consent=True,review=True,principal_id='operator')
        vid=op.db.execute("SELECT id FROM ventures WHERE name='synthetic-commerce'").fetchone()[0]
        cycle=CommercialCycle(op,vid,principal_id='operator')
        cid=cycle.create_case(session_id='fictional-only',currency='KES',consent_source='FICTIONAL consent fixture',
                              agreed_at=time.time(),scopes=list(SCOPES|{'followup'}),basis='synthetic',labor_rate_per_hour='600.00',
                              operating_constraints=dict(available_minutes=60,delivery_capacity=10,qualified_leads=True,
                                  contact_allowed=True,source='FICTIONAL constraints',observed_at=time.time()))
        op.register_agent('FICTIONAL-REVIEW-FIXTURE','verifier')
        def quote(price):
            oid=cycle.draft_offer(cid,scope='Fictional same-day callback service',acceptance_criteria='Customer checks the dated callback log',
                                  price=price,price_period='one_time',effort_minutes=30)['offer_id']
            op.grant(vid,f'manual_offer:{oid}',1,'operator');cycle.approve_offer(cid,oid)
            return oid
        def record(oid,kind,data,ref,source_kind):
            result=cycle.record(cid,oid,kind=kind,data=data,source_kind=source_kind,source_ref=ref,
                                 source_excerpt='FICTIONAL fixture, not a receipt or real customer acknowledgment',
                                 observed_at=time.time(),known_at=time.time())
            cycle.review(cid,result['event_id'],reviewer='FICTIONAL-REVIEW-FIXTURE',outcome='supported',notes='Automated synthetic fixture; no human reviewer participated')
        initial=quote('1500.00')
        record(initial,'decline',{'reason':'Fictional customer asks for a lower price'},'synthetic-decline','customer_report')
        revised=quote('1200.00')
        record(revised,'acceptance',{'accepted':True},'synthetic-acceptance','customer_report')
        record(revised,'payment',{'amount':'400.00','currency':'KES'},'synthetic-partial-receipt','payment_record')
        record(revised,'payment',{'amount':'800.00','currency':'KES'},'synthetic-final-receipt','payment_record')
        record(revised,'delivery',{'result':'accepted','criteria_met':True,'customer_acknowledged':True},'synthetic-delivery','customer_report')
        record(revised,'effort',{'minutes':30},'synthetic-work-log','work_log')
        record(revised,'expense',{'amount':'0.00','currency':'KES'},'synthetic-no-incremental-spend','work_log')
        report=cycle.close(cid,outcome='delivered_paid',lesson='FICTIONAL price revision and delivery; no real ability established')
        result=dict(demonstration_only=True,real_customer_participated=False,real_payment_collected=False,
                    human_reviewer_participated=False,commercial_report=report,capability_report=cycle.capability_report())
        (out/'synthetic-commercial-cycle.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('Synthetic commercial cycle complete. No real customer, payment, delivery or human review occurred.')
        print(out/'synthetic-commercial-cycle.json')
    finally:op.db.close()


if __name__=='__main__':main()
