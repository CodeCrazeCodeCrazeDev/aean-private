"""Exercise the manual trial journal with fictional fixtures, never field data."""
import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from ops.customer import run_interview
from ops.field_trial import FieldTrial, REQUIRED_SCOPES
from ops.kernel import Operator


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True)
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / 'synthetic-journal.sqlite3'
    if path.exists():
        parser.error('synthetic journal already exists; choose a new output directory')
    op = Operator(str(path))
    try:
        answers = dict(who='FICTIONAL demo repair shop', frequency='10 calls per week',
                       cost='KES 1200', current='Voicemail', inadequacy='Bookings may be lost before callbacks',
                       wtp='KES 100 per month', objection='Existing phone and owner time only')
        # Never present fictional interview text as a conversation with a real owner.
        with redirect_stdout(io.StringIO()):
            run_interview(lambda k, q: 'yes' if k.endswith('_confirm') or k == 'review' else answers.get(k, 'skip'),
                          op=op, venture='synthetic-demo', session_id='fictional-only', default_currency='KES',
                          review=True, contact_consent=True, principal_id='operator')
        vid = op.db.execute("SELECT id FROM ventures WHERE name='synthetic-demo'").fetchone()[0]
        trial = FieldTrial(op, vid)
        tid = trial.create(basis='synthetic')
        trial.consent(tid, session_id='fictional-only', owner_alias='FICTIONAL fixture',
                      source='Fictional consent for software demonstration only',
                      agreed_at=time.time(), scopes=list(REQUIRED_SCOPES))
        trial.constraints(tid,available_minutes=60,delivery_capacity=10,qualified_leads=True,
                          contact_allowed=True,source='FICTIONAL constraints',observed_at=time.time())
        trial.record(tid, phase='baseline', observed_at=time.time() - 86400, source='FICTIONAL baseline batch',
                     missed_calls=10, callbacks=5, bookings=2, effort_minutes=10, currency='KES')
        trial.freeze(tid)
        trial.recommend(tid, arm='human', collect=lambda evidence: dict(
            independent=True, action='manual_callbacks', rationale='FICTIONAL comparison fixture',
            mechanism='Earlier calls may help; lead quality is an alternative explanation',
            falsifier='No improvement or effort/cash guardrail breach',
            forecasts={'manual_callbacks': .4, 'keep_current_process': .2}))
        trial.recommend(tid, arm='aean')
        op.grant(vid, f'manual_trial:{tid}', 1, 'operator')
        trial.start(tid, chosen_action='manual_callbacks')
        trial.record(tid, phase='experiment', observed_at=time.time(), source='FICTIONAL outcome batch',
                     missed_calls=10, callbacks=8, bookings=4, effort_minutes=15, currency='KES')
        trial.review(tid, reviewer='AUTOMATED-FICTIONAL-FIXTURE', collect=lambda item: dict(
            correct='yes', appropriate_abstention='yes', unsupported_claims=0,
            note='Fictional test response, not a real human review'))
        report = trial.close(tid)
        report['demonstration_only'] = True
        report['human_reviewer_participated'] = False
        report['real_owner_participated'] = False
        (out / 'synthetic-demo.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        print('Synthetic journal exercised; no owner, customer outcome or human review was measured.')
        print(out / 'synthetic-demo.json')
    finally:
        op.db.close()


if __name__ == '__main__':
    main()
