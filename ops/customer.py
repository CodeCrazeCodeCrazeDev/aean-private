"""Session-scoped, consent-aware customer discovery; no external delivery."""
import hashlib
import json
import os
import tempfile
import time
import uuid

from .kernel import Operator
from .memory import MemorySystem
from .entrepreneur import EntrepreneurEngine
from .domain_schema import venture_id
from .controls import Controls
from .intake import (consent_command, extract_numbers, normalized, parse_answer,
                     scale01, weekly_frequency, monthly_amount)

QUESTIONS = [
    ('who', 'Tell me about your business — who are you and what do you do all day?'),
    ('frequency', 'How many customer calls do you miss per day, week or month?'),
    ('cost', 'What is the contribution per lost booking? State amount and currency, or skip if unknown.'),
    ('current', 'How do you handle missed calls today?'),
    ('inadequacy', 'Why does that not fix the problem? What breaks?'),
    ('wtp', 'What would you be willing to pay? State currency and period; zero is a valid answer.'),
    ('objection', 'What is your strongest objection or restriction?'),
]
SCHEMA = '''
CREATE TABLE IF NOT EXISTS interview_sessions(
 id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL, status TEXT NOT NULL,
 pain_id INTEGER, opportunity_id INTEGER, eligible INTEGER DEFAULT 0,
 created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS interview_answers(
 session_id TEXT NOT NULL, field TEXT NOT NULL, content TEXT NOT NULL,
 structured TEXT NOT NULL, memory_id INTEGER, PRIMARY KEY(session_id,field));
'''


class InterviewStopped(Exception):
    def __init__(self, purge=False): self.purge=purge


def _session(op, session_id):
    session=op.db.execute('SELECT * FROM interview_sessions WHERE id=?',(session_id,)).fetchone()
    if session is None: raise ValueError('unknown interview session')
    return dict(session)


def session_summary(op, session_id, *, principal_id=None):
    session=_session(op,session_id)
    op.require_tenant_read(session['venture_id'], principal_id, 'contact')
    return dict(session=session, fields={r['field']:json.loads(r['structured']) for r in op.db.execute(
        'SELECT * FROM interview_answers WHERE session_id=?',(session_id,))})


def delete_session(op, session_id, *, principal_id=None):
    """Logical deletion of this session and its derived intake records only.

    Does not claim to erase terminal history, exports, backups or OS storage.
    The tombstone contains IDs/timestamps/status, never answer content.
    """
    row=_session(op,session_id)
    decision=op.require_tenant_access(
        row['venture_id'],principal_id,'customer:session:delete',2)
    with op.db:
        from .field_trial import delete_session_trials
        delete_session_trials(op,session_id)
        from .commercial import delete_session_commercial
        delete_session_commercial(op,session_id)
        mids=[r[0] for r in op.db.execute('SELECT memory_id FROM interview_answers WHERE session_id=?',(session_id,)) if r[0] is not None]
        # Remove registered derived summaries as well as the original answers.
        descendants=set(mids)
        while True:
            more={r['src'] for r in op.db.execute("SELECT src,dst FROM memory_links WHERE rel IN ('generalizes','derived_from','depends_on')") if r['dst'] in descendants}
            more.update(r['dst'] for r in op.db.execute("SELECT src,dst FROM memory_links WHERE rel='resolved_by'") if r['src'] in descendants)
            if more <= descendants: break
            descendants.update(more)
        mids=list(descendants)
        for consolidation in op.db.execute('SELECT id,episode_ids,semantic_id FROM consolidations').fetchall():
            if consolidation['semantic_id'] in descendants or descendants.intersection(json.loads(consolidation['episode_ids'])):
                op.db.execute('DELETE FROM consolidations WHERE id=?',(consolidation['id'],))
        for mid in mids:
            op.db.execute('DELETE FROM memory_links WHERE src=? OR dst=?',(mid,mid))
            op.db.execute('DELETE FROM memories WHERE id=?',(mid,))
        op.db.execute('DELETE FROM interview_answers WHERE session_id=?',(session_id,))
        op.db.execute('DELETE FROM pain_records WHERE id=?',(row['pain_id'],))
        op.db.execute('DELETE FROM opportunities WHERE id=?',(row['opportunity_id'],))
        metadata={'venture_id':row['venture_id'],
                  'registered_stores':'interview answers, derived memories, field trials, commercial records'}
        if decision.get('org_id'): metadata['org_id']=decision['org_id']
        session_hash=hashlib.sha256(session_id.encode('utf-8')).hexdigest()
        with op._tx('customer_session_deleted','interview_session',session_hash,
                    principal_id or 'operator',**metadata):
            deleted=op.db.execute("UPDATE interview_sessions SET status='deleted',pain_id=NULL,opportunity_id=NULL,eligible=0,updated_at=? WHERE id=? AND status!='deleted'",(time.time(),session_id))
            if deleted.rowcount!=1:
                raise ValueError('session is already deleted')


def run_interview(get_answer, *, op=None, venture='reply-time', session_id=None,
                  default_currency='USD', review=False, contact_consent=False,
                  principal_id=None):
    """Programmatic callers retain per-answer confirmation; CLI enables final review.

    Pass an Operator and session ID to resume the same local venture. All answers
    remain reported claims. USD is an explicit configurable context, never an FX rate.

    contact_consent: the operator asserts the person agreed to be interviewed.
    Required to start a session — contacting someone without consent is a
    compliance violation, not a lead (same rule as revenue.lead). A resumed
    session was already consented at creation.
    """
    own = op is None
    op = op or Operator(os.path.join(tempfile.mkdtemp(),'interview.db'))
    vid=venture_id(op,venture)
    mem=MemorySystem(op, venture_id=vid); ee=EntrepreneurEngine(op, principal_id=principal_id); controls=Controls(op)
    op.db.execute('PRAGMA secure_delete=ON')
    op.db.executescript(SCHEMA)
    if 'eligible' not in {r['name'] for r in op.db.execute('PRAGMA table_info(interview_sessions)')}:
        op.db.execute('ALTER TABLE interview_sessions ADD COLUMN eligible INTEGER DEFAULT 0')
        op.db.commit()
    vid=venture_id(op,venture)
    session_id=session_id or uuid.uuid4().hex
    old=op.db.execute('SELECT * FROM interview_sessions WHERE id=?',(session_id,)).fetchone()
    if old and old['venture_id']!=vid: raise PermissionError('session belongs to another venture')
    if old and old['status']=='deleted': raise PermissionError('session has been deleted')
    if controls.is_paused(venture, principal_id=principal_id):
        raise PermissionError(f'venture {venture} is auto-paused by a failure '
                              'monitor — resolve it before contacting customers')
    if not old and not contact_consent:
        raise PermissionError('contact consent required — the operator must '
                              'assert the person agreed to be interviewed')
    controls.require('external_message',f'interview:{session_id}',approved=True)
    controls.customer_event(venture,'interview',
                            f'session {session_id} {"resumed" if old else "started"}',
                            actor=principal_id)
    if not old:
        with op.db:
            op.db.execute('INSERT INTO interview_sessions(id,venture_id,status,created_at,updated_at) VALUES(?,?,?,?,?)',
                          (session_id,vid,'draft',time.time(),time.time()))
    print('='*60)
    print('AEAN live customer interview — venture:',venture)
    print('Session:',session_id)
    print("Answers are stored locally as reported claims. Say 'stop' to pause;")
    print("say 'don't keep my answers' to delete this session's answers.")
    print('Unspecified money currency:',default_currency or 'requires clarification')
    print('You can correct values at confirmation. CLI also provides final review.')

    def ask(key,question):
        print('\nAEAN>',question)
        try: answer=get_answer(key,question)
        except (EOFError,KeyboardInterrupt): raise InterviewStopped()
        command=consent_command(answer)
        if command: raise InterviewStopped(purge=command=='delete')
        # Customer text is untrusted: scan before it can enter memory.
        # The answer is still stored verbatim as a reported claim —
        # quarantine semantics mean it can never be parsed into
        # instructions or beliefs, and a flag goes to the review queue.
        scan=controls.scan_untrusted(answer,f'customer:{session_id}')
        if not scan['safe']:
            controls.customer_event(
                venture,'injection_attempt',
                f'field={key} tier={scan["tier"]} score={scan["score"]}',
                requires_review=True, actor=principal_id)
            print(f'  [flagged: instruction-like content '
                  f'({scan["tier"]}) — stored as reported, queued for review]')
        return answer,scan

    def save(key,answer,field):
        previous=op.db.execute('SELECT memory_id FROM interview_answers WHERE session_id=? AND field=?',(session_id,key)).fetchone()
        # One transaction keeps the answer and its reported memory in sync.
        with op.db:
            drafted=op.db.execute("UPDATE interview_sessions SET status='draft',updated_at=? WHERE id=? AND status NOT IN ('deleted','confirmed')",(time.time(),session_id))
            if drafted.rowcount!=1:
                raise PermissionError('session is deleted or confirmed — answers cannot be re-drafted')
            if previous and previous['memory_id']:
                mid=previous['memory_id']
                op.db.execute('UPDATE memories SET content=? WHERE id=?',(f'customer said [{key}]: {answer}',mid))
            else:
                mid=op.db.execute("INSERT INTO memories(mclass,content,epistemic,confidence,source,provenance,importance,access_class,created_at) VALUES('episodic',?,'reported',0.5,'interview',?,0.7,'private',?)",
                                  (f'customer said [{key}]: {answer}','interview:'+session_id,time.time())).lastrowid
            op.db.execute('INSERT OR REPLACE INTO interview_answers(session_id,field,content,structured,memory_id) VALUES(?,?,?,?,?)',
                          (session_id,key,answer,json.dumps(field),mid))

    def collect(key,question):
        answer,scan=ask(key,question)
        field=parse_answer(key,answer,default_currency)
        for attempt in range(3):
            if field['status'] in ('ambiguous','invalid'):
                answer,scan=ask(key+'_retry',field.get('reason','Please clarify')+'. Restate the answer or say skip.')
                field=parse_answer(key,answer,default_currency,previous=field)
                continue
            if key in ('frequency','cost','wtp') and field.get('value') is not None and field['status']!='zero':
                print('  [parsed:',json.dumps(field,ensure_ascii=False),'— yes, no, or correct: ...]')
                confirmation,scan=ask(key+'_confirm','Is that quantity, currency and period correct?')
                low=normalized(confirmation)
                if low.startswith(('correct:','no:')):
                    answer=confirmation.split(':',1)[1].strip()
                    field=parse_answer(key,answer,default_currency,previous=field)
                    print('  [corrected:',json.dumps(field,ensure_ascii=False),']')
                    if field['status'] in ('answered','zero','refused','missing'):
                        break
                    continue
                if low in ('no','n') or low.startswith('no,'):
                    answer,scan=ask(key+'_retry','Restate the correct answer, including units/currency, or skip.')
                    field=parse_answer(key,answer,default_currency,previous=field)
                    continue
                if not (low in ('yes','y','ok','okay','correct') or low.startswith(('yes,','yes.','yes '))):
                    answer,scan=ask(key+'_retry','Please state the intended value explicitly, or skip.')
                    field=parse_answer(key,answer,default_currency,previous=field)
                    continue
                # A confirmation may explicitly correct WTP to zero.
                cf=parse_answer(key,confirmation,default_currency,previous=field)
                if cf['status']=='zero': answer=confirmation; field=cf
            break
        else:
            field=dict(field,status='ambiguous',value=None,reason='clarification limit reached')
        if not scan['safe']: field['injection_scan']=scan['tier']
        if field['status']=='zero': print('  [signal: explicit zero — answered, not missing]')
        if field['status']=='refused': print('  [signal: refusal — missing, not zero]')
        save(key,answer,field)

    try:
        existing=session_summary(op,session_id,principal_id=principal_id)['fields']
        if old and old['status']=='confirmed':
            result=dict(session_id=session_id,confirmed=True,
                        summary=session_summary(op,session_id,principal_id=principal_id))
            if own: op.db.close()
            return result
        for key,q in QUESTIONS:
            if key not in existing: collect(key,q)
        if review:
            for attempt in range(5):
                print('\nREVIEW — reported answers, not independently verified:')
                print(json.dumps(session_summary(op,session_id,principal_id=principal_id)['fields'],indent=2,ensure_ascii=False))
                answer,_=ask('review',"Confirm this summary with yes; use 'correct: field=answer', stop, or delete.")
                if normalized(answer) in ('yes','y','confirm','confirmed'): break
                if normalized(answer).startswith('correct:') and '=' in answer:
                    key,value=answer.split(':',1)[1].split('=',1); key=key.strip()
                    if key in dict(QUESTIONS):
                        # Route correction through the same consent/parser/confirmation path.
                        original=get_answer
                        supplied=[value.strip()]
                        def corrected_get(k,q): return supplied.pop(0) if supplied else original(k,q)
                        get_answer=corrected_get
                        try: collect(key,dict(QUESTIONS)[key])
                        finally: get_answer=original
                        continue
                print('Summary not confirmed. Please correct it or say stop.')
            else:
                return dict(session_id=session_id,confirmed=False,summary=session_summary(op,session_id,principal_id=principal_id))
    except InterviewStopped as exc:
        if exc.purge:
            delete_session(op,session_id,principal_id=principal_id); print('[purged session answers; customer withdrew consent]')
        else:
            with op.db: op.db.execute("UPDATE interview_sessions SET status='stopped',updated_at=? WHERE id=? AND status NOT IN ('deleted','confirmed')",(time.time(),session_id))
            print('[interview ended by customer; saved answers can be resumed or deleted]')
        if own: op.db.close()
        return dict(stopped=True,deleted=exc.purge,session_id=session_id)

    fields=session_summary(op,session_id,principal_id=principal_id)['fields']
    fmap={'who':'who','frequency':'frequency','cost':'cost','current':'current_solution','inadequacy':'inadequacy','wtp':'willingness_to_pay'}
    answered=[fmap[k] for k in fmap if fields[k]['status'] in ('answered','zero')]
    freq=scale01([weekly_frequency(fields['frequency'])],0,21) if fields['frequency'].get('value') is not None else 0
    # Never silently compare shillings/pounds to the USD scoring scale.
    unconverted=[k for k in ('cost','wtp') if fields[k].get('value') and fields[k]['currency']!='USD']
    cost=scale01([fields['cost']['value']],0,2000) if fields['cost'].get('value') is not None and 'cost' not in unconverted else 0
    wtp=scale01([monthly_amount(fields['wtp'])],0,500) if fields['wtp'].get('value') is not None and 'wtp' not in unconverted else 0
    pain_id=ee.record_pain(venture,fields['who']['raw'],freq,cost,fields['current']['raw'],fields['inadequacy']['raw'],wtp,answered=answered,structured=fields,session_id=session_id)
    gate=ee.pain_gate(venture,record_id=pain_id)
    contradictions=[]
    if weekly_frequency(fields['frequency'])==0 and ('miss' in normalized(fields['inadequacy']['raw'])) and any(n>0 for n in extract_numbers(fields['inadequacy']['raw'])):
        contradictions.append('conflicting missed-call frequencies; clarify before experiment')
    if 'never miss' in normalized(fields['frequency']['raw']) and fields['cost'].get('value',0):
        contradictions.append('claims never misses calls but assigns nonzero cost')
    if fields['wtp'].get('value',0) and fields['cost']['status']=='zero':
        contradictions.append('positive stated WTP despite zero cost; clarify')
    coverage=len(answered)/len(fmap)
    score=ee.score_opportunity(venture,'Customer discovery: missed-call follow-up',.7,(freq+cost)/2,wtp,.4,.8,.2,.3,.4,
                              evidence_quality=.5*coverage,unknowns=['retention','competitor pricing']+unconverted+contradictions,session_id=session_id)
    verdict='PROBE FURTHER — reported evidence needs validation'
    if not gate['pass']: verdict='COMPLETE MISSING ANSWERS — no experiment yet'
    if contradictions: verdict='CLARIFY CONTRADICTIONS — no experiment yet'
    with op.db:
        confirmed=op.db.execute("UPDATE interview_sessions SET status='confirmed',pain_id=?,opportunity_id=?,eligible=?,updated_at=? WHERE id=? AND status NOT IN ('deleted','confirmed')",(pain_id,score['id'],gate['pass'] and not contradictions,time.time(),session_id))
        if confirmed.rowcount!=1:
            raise PermissionError('session is deleted or already confirmed')
    print('\nSYSTEM VERDICT')
    print('pain_gate:',gate['pass'],'score:',score,'verdict:',verdict)
    if unconverted: print('Unconverted currency fields omitted from USD scoring:',unconverted)
    print('All customer statements remain reported; no execution permissions granted.')
    result=dict(gate=gate,score=score,contradictions=contradictions,verdict=verdict,
                session_id=session_id,confirmed=True,fields=fields,unconverted=unconverted)
    if own: op.db.close()
    return result
