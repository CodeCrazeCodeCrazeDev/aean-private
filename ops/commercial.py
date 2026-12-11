"""Reviewed, manual offer -> receipt -> delivery -> retention workflow.

This journal never sends offers, signs contracts, charges cards or fulfils an
order. It adds typed business records to the existing kernel/venture/revenue
stack. Source excerpts and reviewer judgments are not automatic proof of truth.
Only a dedicated single-venture database is supported by the legacy modules.
"""
import json
import time
import re
from decimal import Decimal, InvalidOperation

from .entrepreneur import EntrepreneurEngine
from .field_trial import _hash, _json, _number, _text, _timestamp
from .revenue import RevenueGraph
from .venture import Venture

SCHEMA = '''
CREATE TABLE IF NOT EXISTS commercial_cases(
 id INTEGER PRIMARY KEY,venture_id INTEGER NOT NULL,session_id TEXT NOT NULL,
 basis TEXT NOT NULL,state TEXT NOT NULL,protocol TEXT NOT NULL,
 snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,flow_id INTEGER,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS commercial_offers(
 id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL,version INTEGER NOT NULL,
 payload TEXT NOT NULL,payload_hash TEXT NOT NULL,evaluation TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'draft',task_id INTEGER,flow_id INTEGER,approved_at REAL,
 created_at REAL NOT NULL,UNIQUE(case_id,version));
CREATE TABLE IF NOT EXISTS commercial_events(
 id INTEGER PRIMARY KEY,venture_id INTEGER NOT NULL,case_id INTEGER NOT NULL,
 offer_id INTEGER NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,
 source_kind TEXT NOT NULL,source_ref TEXT NOT NULL,observed_at REAL NOT NULL,
 report_id INTEGER NOT NULL,artifact_id INTEGER NOT NULL,flow_id INTEGER,
 known_at REAL NOT NULL,created_at REAL NOT NULL,
 UNIQUE(venture_id,kind,source_ref));
CREATE TABLE IF NOT EXISTS commercial_lessons(
 case_id INTEGER PRIMARY KEY,outcome TEXT NOT NULL,lesson TEXT NOT NULL,
 memory_id INTEGER,created_at REAL NOT NULL);
'''
SCOPES = {'manual_offer', 'order_records', 'delivery_records'}
KINDS = {'acceptance', 'decline', 'payment', 'refund', 'delivery', 'effort', 'expense', 'support', 'followup'}
SOURCES = {'customer_report', 'payment_record', 'work_log', 'operator_note', 'software_test'}


def money(value):
    """Exact two-decimal amounts; reject floats, booleans and silent rounding."""
    if not isinstance(value, str) or len(value) > 24 or not re.fullmatch(r'\d+(?:\.\d{1,2})?', value):
        raise ValueError('money requires a decimal string, with at most two decimal places')
    try:
        amount = Decimal(value)
        minor = amount * 100
        if not amount.is_finite() or amount < 0 or minor != minor.to_integral_value() or minor > 9_000_000_000_000_000:
            raise ValueError('money must be finite, nonnegative and exact to two decimals')
        return int(minor)
    except InvalidOperation as exc:
        raise ValueError('invalid decimal amount') from exc


def formatted(value):
    return format(Decimal(value) / 100, '.2f') if value is not None else None


def _isolate(op, vid):
    rows = op.db.execute('SELECT id,name,status FROM ventures').fetchall()
    if len(rows) != 1 or rows[0]['id'] != vid:
        raise PermissionError('commercial workflow requires a dedicated single-venture database')
    return rows[0]


def _case(op, vid, cid, *, live=True):
    venture = _isolate(op, vid)
    row = op.db.execute('SELECT * FROM commercial_cases WHERE id=? AND venture_id=?', (cid, vid)).fetchone()
    if not row or row['state'] == 'deleted':
        raise PermissionError('unknown, foreign or deleted commercial case')
    snapshot = json.loads(row['snapshot'])
    if _hash(snapshot) != row['snapshot_hash'] or json.loads(row['protocol']) != snapshot['protocol']:
        raise PermissionError('commercial evidence/protocol integrity failure')
    session = op.db.execute('SELECT * FROM interview_sessions WHERE id=? AND venture_id=?', (row['session_id'], vid)).fetchone()
    if not session or session['status'] != 'confirmed' or not session['eligible']:
        raise PermissionError('confirmed, consenting customer interview is no longer available')
    fields = {r['field']: json.loads(r['structured']) for r in op.db.execute(
        'SELECT field,structured FROM interview_answers WHERE session_id=?', (row['session_id'],))}
    if fields != snapshot['interview']:
        raise PermissionError('customer answers changed; prepare a new reviewed case')
    if live and (venture['status'] != 'active' or row['state'] != 'open' or time.time() >= snapshot['protocol']['deadline']):
        raise PermissionError('case is stopped, closed, inactive or past its deadline')
    if live and op.db.execute('SELECT 1 FROM failure_monitors WHERE venture=? AND paused=1', (venture['name'],)).fetchone():
        raise PermissionError('venture is paused')
    return row, snapshot


def _offer(op, cid, oid):
    row = op.db.execute('SELECT * FROM commercial_offers WHERE id=? AND case_id=?', (oid, cid)).fetchone()
    if not row or _hash(json.loads(row['payload'])) != row['payload_hash']:
        raise PermissionError('unknown, foreign or changed offer')
    return row


def assert_commercial_offer_ready(op, oid, vid, actor=None):
    """Kernel preflight, independently reloaded immediately before a tool runs."""
    row = op.db.execute('SELECT case_id FROM commercial_offers WHERE id=?', (oid,)).fetchone()
    if not row:
        raise PermissionError('unknown offer')
    case, snapshot = _case(op, vid, row['case_id'])
    offer = _offer(op, case['id'], oid)
    if offer['state'] != 'approved':
        raise PermissionError('offer needs operator review')
    payload = json.loads(offer['payload'])
    if case['basis'] == 'field':
        review = json.loads(offer['approval_review'] or '{}')
        if review.get('offer_hash') != offer['payload_hash'] or not review.get('reviewer'):
            raise PermissionError('field offer needs a recorded human review of this exact version')
    assessment = evaluate_offer(snapshot, payload)
    if not assessment['eligible_for_manual_test']:
        raise PermissionError('offer fails spending, effort, willingness-to-pay or economic gates')
    if op.db.execute('SELECT MAX(version) FROM commercial_offers WHERE case_id=?', (case['id'],)).fetchone()[0] != offer['version']:
        raise PermissionError('offer is superseded for new actions; review the current version')
    op.require(vid, f'manual_offer:{oid}', 1, actor or 'operator')


def evaluate_offer(snapshot, payload):
    from .operating_constraints import operating_gate
    policy = snapshot['protocol']
    price, cash, effort = payload['price_minor'], payload['cash_cost_minor'], payload['effort_minutes']
    rate = policy['labor_rate_minor_per_hour']
    labor = Decimal(str(effort)) * rate / 60 if rate is not None else None
    base = Decimal(price - cash) - labor if labor is not None else None
    adverse = Decimal(price) * Decimal('.8') - cash - labor * Decimal('1.5') if labor is not None else None
    zero_wtp = snapshot['interview'].get('wtp', {}).get('value') == 0
    constraints = policy.get('operating_constraints')
    feasibility = operating_gate(snapshot['interview'], constraints)
    checks = dict(zero_new_spending=cash == 0, within_effort_cap=effort <= policy['effort_cap_minutes'],
                  feasible=feasibility['eligible'],
                  within_available_time=bool(constraints and effort <= constraints['available_minutes']),
                  no_reported_operating_prohibition=not operating_gate(snapshot['interview'])['blockers'],
                  respects_zero_wtp=not (zero_wtp and price > 0),
                  economics=price == 0 or (base is not None and base >= policy['minimum_contribution_minor']
                                          and adverse >= policy['minimum_contribution_minor']))
    return dict(checks=checks, eligible_for_manual_test=all(checks.values()),
                base_contribution=formatted(base), adverse_contribution=formatted(adverse),
                basis='supplied price/cost/labour assumptions; not measured profit',
                free_test=price == 0, build_authorized=False, external_actions=0)


def delete_session_commercial(op, session_id):
    """Called in the interview deletion transaction; preserve only ID tombstones."""
    if not op.db.execute("SELECT 1 FROM sqlite_master WHERE name='commercial_cases'").fetchone():
        return
    for case in op.db.execute('SELECT id,flow_id FROM commercial_cases WHERE session_id=?', (session_id,)).fetchall():
        flow_ids = [case['flow_id']]
        for event in op.db.execute('SELECT report_id,artifact_id,flow_id FROM commercial_events WHERE case_id=?', (case['id'],)).fetchall():
            op.db.execute('DELETE FROM verifications WHERE report_id=?', (event['report_id'],))
            op.db.execute('DELETE FROM reports WHERE id=?', (event['report_id'],))
            op.db.execute('DELETE FROM artifacts WHERE id=?', (event['artifact_id'],))
            flow_ids.append(event['flow_id'])
        for offer in op.db.execute('SELECT flow_id,task_id FROM commercial_offers WHERE case_id=?', (case['id'],)).fetchall():
            flow_ids.append(offer['flow_id'])
            if offer['task_id']:
                op.db.execute("UPDATE tasks SET status='cancelled',payload='{}' WHERE id=? AND status NOT IN ('done','failed','cancelled','resolved','partial')", (offer['task_id'],))
        for fid in flow_ids:
            if fid:
                op.db.execute('DELETE FROM flow_objects WHERE id=?', (fid,))
        op.db.execute('DELETE FROM commercial_events WHERE case_id=?', (case['id'],))
        op.db.execute('DELETE FROM commercial_offers WHERE case_id=?', (case['id'],))
        op.db.execute('DELETE FROM commercial_lessons WHERE case_id=?', (case['id'],))
        op.db.execute("UPDATE commercial_cases SET state='deleted',protocol='{}',snapshot='{}',snapshot_hash='',flow_id=NULL WHERE id=?", (case['id'],))


class CommercialCycle:
    def __init__(self, op, venture_id, principal_id=None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        _isolate(op, venture_id)
        self.venture = Venture(op, venture_id,
                               principal_id=principal_id)
        self.revenue = RevenueGraph(op, principal_id=principal_id)
        from .controls import Controls
        Controls(op)
        op.db.executescript(SCHEMA)
        if 'approval_review' not in {r['name'] for r in op.db.execute('PRAGMA table_info(commercial_offers)')}:
            op.db.execute('ALTER TABLE commercial_offers ADD COLUMN approval_review TEXT')
        op.db.commit()

    def _audit(self, kind, cid=None, **metadata):
        return self.op._tx(kind, 'commercial_case', cid,
                           self.principal_id or 'operator', **metadata)

    def _gate(self, action: str, needed: int = 1,
              actor: str | None = None) -> None:
        self.op.require_tenant_access(
            self.vid, actor or self.principal_id, action, needed)

    def _flow(self, kind, cid, ref=None, record_id=None):
        # Existing RevenueGraph attribution substrate, inside our audit transaction.
        name = self.op.db.execute('SELECT name FROM ventures WHERE id=?', (self.vid,)).fetchone()[0]
        return self.op.db.execute('INSERT INTO flow_objects(kind,ref_ids,fields,venture,created_at) VALUES(?,?,?,?,?)',
                                 (kind, _json([ref] if ref else []), _json(dict(commercial_case_id=cid, record_id=record_id,
                                  epistemic='reported_or_draft; see commercial evidence status')), name, time.time())).lastrowid

    def create_case(self, *, session_id, currency, consent_source, agreed_at, scopes,
                    basis='field', effort_cap_minutes=60, minimum_contribution='0.00',
                    labor_rate_per_hour=None, duration_days=7, operating_constraints=None,
                    review_capacity_minutes=30, followup_days=30):
        self._gate("commercial:case")
        venture = _isolate(self.op, self.vid)
        if basis not in ('field', 'synthetic') or currency not in ('KES', 'USD', 'EUR', 'GBP'):
            raise ValueError('explicit field/synthetic basis and a supported currency required')
        if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes) or not SCOPES <= set(scopes):
            raise PermissionError('consent must cover manual_offer, order_records and delivery_records')
        _text(consent_source, 'consent source')
        agreed = _timestamp(agreed_at)
        if not time.time()-30*86400 <= agreed <= time.time():
            raise ValueError('consent must be recent and not in the future')
        _number(effort_cap_minutes, 'effort cap')
        if effort_cap_minutes <= 0 or type(duration_days) is not int or not 1 <= duration_days <= 14:
            raise ValueError('positive effort cap and duration 1..14 days required')
        minimum = money(minimum_contribution)
        rate = money(labor_rate_per_hour) if labor_rate_per_hour is not None else None
        _number(review_capacity_minutes, 'review capacity')
        if review_capacity_minutes <= 0:
            raise ValueError('positive human review capacity required')
        if type(followup_days) is not int or not 1 <= followup_days <= 365:
            raise ValueError('follow-up window must be 1..365 days')
        if operating_constraints is not None:
            from .operating_constraints import validate_constraints
            operating_constraints = validate_constraints(operating_constraints)
        gate = EntrepreneurEngine(self.op, principal_id=self.principal_id).assess_business(venture['name'], session_id=session_id)
        if not all(gate['checks'][k] for k in ('active', 'confirmed_interview', 'pain_complete')):
            raise PermissionError('confirmed consenting customer problem required')
        fields = {r['field']: json.loads(r['structured']) for r in self.op.db.execute(
            'SELECT field,structured FROM interview_answers WHERE session_id=?', (session_id,))}
        policy = dict(currency=currency, new_spending_cap_minor=0, effort_cap_minutes=effort_cap_minutes,
                      operating_constraints=operating_constraints, review_capacity_minutes=review_capacity_minutes,
                      minimum_contribution_minor=minimum, labor_rate_minor_per_hour=rate,
                      deadline=time.time()+duration_days*86400,
                      followup_at=time.time()+(duration_days+followup_days)*86400)
        snapshot = dict(interview=fields, protocol=policy, consent_source=consent_source,
                        consent_agreed_at=agreed, scopes=sorted(set(scopes)), basis=basis,
                        verification='operator_attestation; not independent proof')
        with self._audit('commercial_case_opened', basis=basis):
            cid = self.op.db.execute("INSERT INTO commercial_cases(venture_id,session_id,basis,state,protocol,snapshot,snapshot_hash,created_at) VALUES(?,?,?,'open',?,?,?,?)",
                                     (self.vid, session_id, basis, _json(policy), _json(snapshot), _hash(snapshot), time.time())).lastrowid
            fid = self._flow('lead', cid)
            self.op.db.execute('UPDATE commercial_cases SET flow_id=? WHERE id=?', (fid, cid))
        return cid

    def draft_offer(self, cid, *, scope, acceptance_criteria, price, effort_minutes, cash_cost='0.00', price_period='one_time'):
        self._gate("commercial:offer")
        case, snapshot = _case(self.op, self.vid, cid)
        _text(scope, 'scope'); _text(acceptance_criteria, 'acceptance criteria')
        if price_period != 'one_time':
            raise ValueError('this bounded workflow supports explicit one-time service fees; recurring contracts need a separate reviewed workflow')
        _number(effort_minutes, 'effort estimate')
        if effort_minutes <= 0:
            raise ValueError('positive effort estimate required')
        if self.op.db.execute("SELECT 1 FROM commercial_events WHERE case_id=? AND kind='acceptance'", (cid,)).fetchone():
            raise PermissionError('accepted terms are frozen; use a separately reviewed new case for changes')
        payload = dict(scope=scope, acceptance_criteria=acceptance_criteria, price_minor=money(price),
                       cash_cost_minor=money(cash_cost), effort_minutes=effort_minutes,
                       currency=snapshot['protocol']['currency'], price_period=price_period)
        assessment = evaluate_offer(snapshot, payload)
        version = self.op.db.execute('SELECT COALESCE(MAX(version),0)+1 FROM commercial_offers WHERE case_id=?', (cid,)).fetchone()[0]
        with self._audit('commercial_offer_drafted', cid, version=version):
            oid = self.op.db.execute('INSERT INTO commercial_offers(case_id,version,payload,payload_hash,evaluation,created_at) VALUES(?,?,?,?,?,?)',
                                     (cid, version, _json(payload), _hash(payload), _json(assessment), time.time())).lastrowid
            fid = self._flow('narrative', cid, case['flow_id'], oid)
            self.op.db.execute('UPDATE commercial_offers SET flow_id=? WHERE id=?', (fid, oid))
        return dict(offer_id=oid, version=version, evaluation=assessment)

    def approve_offer(self, cid, oid, *, review=None):
        self._gate("commercial:offer")
        case, snapshot = _case(self.op, self.vid, cid)
        offer = _offer(self.op, cid, oid)
        if offer['state'] != 'draft' or offer['version'] != self.op.db.execute('SELECT MAX(version) FROM commercial_offers WHERE case_id=?', (cid,)).fetchone()[0]:
            raise PermissionError('only the current unapproved offer may be reviewed')
        if not evaluate_offer(snapshot, json.loads(offer['payload']))['eligible_for_manual_test']:
            raise PermissionError('offer fails economic, willingness-to-pay, effort or zero-spending gates')
        if case['basis'] == 'field' and review is None:
            raise PermissionError('record actual reviewer, source and measured review seconds first')
        if review is not None:
            if not isinstance(review,dict) or set(review) != {'reviewer','source','seconds'}:
                raise ValueError('review requires reviewer, source and measured seconds')
            _text(review['reviewer'],'reviewer'); _text(review['source'],'review source')
            _number(review['seconds'],'review seconds')
            if not 0 < review['seconds'] <= snapshot['protocol']['review_capacity_minutes']*60:
                raise PermissionError('review is missing or exceeds declared review capacity')
            review = dict(review, offer_hash=offer['payload_hash'], recorded_at=time.time(), basis=case['basis'])
        self.op.require(self.vid, f'manual_offer:{oid}', 1,
                        self.principal_id or 'operator')
        task = self.op.spawn_task(self.vid, 'manual_commercial_offer', dict(commercial_offer_id=oid), budget_cap=0,
                                  actor=self.principal_id)
        with self._audit('commercial_offer_reviewed', cid, offer_id=oid):
            self.op.db.execute("UPDATE commercial_offers SET state='approved',task_id=?,approved_at=?,approval_review=? WHERE id=?",
                               (task, time.time(), _json(review) if review else None, oid))
        self.op.authorize_commercial_offer(oid, self.vid,
                                           actor=self.principal_id)
        return dict(task_id=task, authorization='one manual offer only; no messages, charges, contracts or delivery executed')

    def record(self, cid, oid, *, kind, data, source_kind, source_ref, source_excerpt,
               observed_at, known_at, author='operator'):
        self._gate("commercial:record", actor=author)
        case, snapshot = _case(self.op, self.vid, cid, live=False)
        offer = _offer(self.op, cid, oid)
        if kind not in KINDS or source_kind not in SOURCES or not isinstance(data, dict):
            raise ValueError('supported business event, source kind and structured data required')
        _text(source_ref, 'source reference'); _text(source_excerpt, 'source excerpt'); _text(author, 'author')
        observed, known = _timestamp(observed_at), _timestamp(known_at)
        if not case['created_at'] <= observed <= known <= time.time():
            raise ValueError('events must follow case creation, cannot be known before observed or be in the future')
        if data.get('currency', snapshot['protocol']['currency']) != snapshot['protocol']['currency']:
            raise ValueError('currency mismatch; no automatic FX conversion')
        payload = dict(data)
        if kind in ('payment', 'refund', 'expense'):
            if data.get('currency') != snapshot['protocol']['currency']:
                raise ValueError('money events require the explicit case currency')
            payload['amount_minor'] = money(data.get('amount'))
            if source_kind != 'payment_record' and kind in ('payment', 'refund'):
                raise ValueError('payment/refund requires a payment-record source')
            if kind in ('payment', 'refund') and payload['amount_minor'] <= 0:
                raise ValueError('zero is not proof of a payment or refund')
        if kind in ('acceptance', 'decline'):
            if offer['state'] != 'approved' or observed < offer['approved_at'] or source_kind != 'customer_report':
                raise PermissionError('customer response must follow a reviewed offer and cite the customer')
        if kind == 'acceptance' and data.get('accepted') is not True:
            raise ValueError('explicit customer acceptance required')
        if kind == 'decline':
            _text(data.get('reason'), 'decline reason')
        if kind == 'payment' and not self.op.db.execute("SELECT 1 FROM commercial_events WHERE offer_id=? AND kind='acceptance'", (oid,)).fetchone():
            raise PermissionError('payment must link to a recorded customer acceptance')
        if kind == 'delivery':
            if source_kind != 'customer_report' or data.get('result') not in ('accepted', 'rejected'):
                raise ValueError('delivery needs customer acknowledgment, not an internal software test')
            if data['result'] == 'accepted' and (data.get('criteria_met') is not True or data.get('customer_acknowledged') is not True):
                raise ValueError('accepted delivery requires both agreed criteria and customer acknowledgment')
            if not self.op.db.execute("SELECT 1 FROM commercial_events WHERE offer_id=? AND kind='acceptance' AND observed_at<=?", (oid, observed)).fetchone():
                raise PermissionError('delivery must follow a recorded customer acceptance')
        if kind == 'effort':
            _number(data.get('minutes'), 'actual owner effort')
            if source_kind != 'work_log':
                raise ValueError('human effort requires a work log; software runtime is not human labour')
        if kind == 'support' and (data.get('severity') not in ('minor', 'major') or data.get('status') not in ('open', 'resolved')):
            raise ValueError('support needs severity minor/major and status open/resolved')
        if kind == 'support':
            _text(data.get('issue_ref'), 'issue reference')
            if data['status'] == 'resolved' and source_kind != 'customer_report':
                raise ValueError('customer support resolution requires customer acknowledgment')
        if kind == 'followup':
            if 'followup' not in snapshot['scopes']:
                raise PermissionError('follow-up records need additional consent')
            if data.get('result') not in ('renewed', 'churned', 'unknown') or type(data.get('window_complete')) is not bool:
                raise ValueError('follow-up needs an explicit result and observation-window status')
            if source_kind != 'customer_report':
                raise ValueError('customer follow-up requires a customer-report source')
            if data['window_complete'] and observed < snapshot['protocol'].get('followup_at', float('inf')):
                raise ValueError('follow-up observation window has not matured')
        claim = _json(dict(kind=kind, offer_id=oid, data=payload, source_kind=source_kind, observed_at=observed))
        # Transactional receipt deduplication and refund bound across connections.
        self.op.db.execute('BEGIN IMMEDIATE')
        with self._audit('commercial_observation_recorded', cid, event_kind=kind):
            prior = self.op.db.execute('SELECT * FROM commercial_events WHERE venture_id=? AND kind=? AND source_ref=?', (self.vid, kind, source_ref)).fetchone()
            if prior:
                raise ValueError('source transaction/batch already recorded; duplicates cannot inflate outcomes')
            if kind == 'acceptance' and self.op.db.execute("SELECT 1 FROM commercial_events WHERE case_id=? AND kind='acceptance' AND offer_id!=?", (cid, oid)).fetchone():
                raise PermissionError('conflicting accepted terms need a separately reviewed case')
            events = self.op.db.execute('SELECT kind,payload FROM commercial_events WHERE offer_id=?', (oid,)).fetchall()
            if kind == 'refund':
                paid = sum(json.loads(e['payload'])['amount_minor'] for e in events if e['kind'] == 'payment')
                refunded = sum(json.loads(e['payload'])['amount_minor'] for e in events if e['kind'] == 'refund')
                if refunded + payload['amount_minor'] > paid:
                    raise ValueError('refund exceeds recorded receipts')
            aid = self.op.db.execute('INSERT INTO artifacts(venture_id,source_id,locator,content_hash,excerpt,observed_at,stored_at) VALUES(?,?,?,?,?,?,?)',
                                     (self.vid, 'commercial:'+source_ref, source_ref, self.op._hash(source_excerpt), source_excerpt, observed, time.time())).lastrowid
            rid = self.op._insert_report(self.vid, author, claim, 'reported_by_source' if case['basis'] == 'field' else 'simulated',
                                         confidence=0, evidence=[aid], known_at=known)
            eid = self.op.db.execute('INSERT INTO commercial_events(venture_id,case_id,offer_id,kind,payload,source_kind,source_ref,observed_at,report_id,artifact_id,known_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                                     (self.vid, cid, oid, kind, _json(payload), source_kind, source_ref, observed, rid, aid, known, time.time())).lastrowid
            fid = self._flow('payment' if kind in ('payment', 'refund') else 'deal', cid, offer['flow_id'], eid)
            self.op.db.execute('UPDATE commercial_events SET flow_id=? WHERE id=?', (fid, eid))
            self.op.db.execute("UPDATE memories SET epistemic='deprecated',confidence=0,valid_until=? WHERE source=?",
                               (time.time(), f'commercial-case:{cid}'))
            effort = sum(json.loads(e['payload'])['minutes'] for e in self.op.db.execute("SELECT payload FROM commercial_events WHERE case_id=? AND kind='effort'", (cid,)))
            available = (snapshot['protocol'].get('operating_constraints') or {}).get('available_minutes',0)
            if ((kind == 'expense' and payload['amount_minor'] > 0) or effort >= min(available,snapshot['protocol']['effort_cap_minutes'])
                    or (kind == 'support' and payload['severity'] == 'major' and payload['status'] == 'open')):
                self.op.db.execute("UPDATE commercial_cases SET state='stopped' WHERE id=?", (cid,))
        return dict(event_id=eid, report_id=rid, status='pending_review', basis=case['basis'])

    def review(self, cid, event_id, *, reviewer, outcome, notes):
        self._gate("commercial:review", actor=reviewer)
        _case(self.op, self.vid, cid, live=False)
        event = self.op.db.execute('SELECT report_id FROM commercial_events WHERE id=? AND case_id=?', (event_id, cid)).fetchone()
        if not event:
            raise PermissionError('unknown or foreign event')
        author = self.op.db.execute('SELECT agent_id FROM reports WHERE id=?', (event['report_id'],)).fetchone()[0]
        if reviewer == author or self.op.agent_role(reviewer) != 'verifier':
            raise PermissionError('an independently registered verifier must review the source; the author cannot self-verify')
        _text(notes, 'source review notes')
        self.op.verify_report(event['report_id'], reviewer, outcome, notes)
        if outcome == 'supported':
            self.op.commit_report(event['report_id'], by=reviewer)
        with self._audit('commercial_source_review_changed', cid, event_id=event_id):
            self.op.db.execute("UPDATE memories SET epistemic='deprecated',confidence=0,valid_until=? WHERE source=?",
                               (time.time(), f'commercial-case:{cid}'))

    def _reviewed(self, event):
        report = self.op.db.execute('SELECT * FROM reports WHERE id=? AND venture_id=?', (event['report_id'], self.vid)).fetchone()
        from .evidence_guard import (artifact_content_hashes,
                                     report_content_hashes, report_snapshot)
        try:
            report_snapshot(
                self.op, event['report_id'], self.vid,
                empirical_only=False, principal_id=self.principal_id)
        except PermissionError:
            return False
        review = self.op.db.execute('SELECT * FROM verifications WHERE report_id=? ORDER BY id DESC LIMIT 1', (event['report_id'],)).fetchone()
        claim = _json(dict(kind=event['kind'], offer_id=event['offer_id'], data=json.loads(event['payload']),
                           source_kind=event['source_kind'], observed_at=event['observed_at']))
        artifact = self.op.db.execute('SELECT * FROM artifacts WHERE id=? AND venture_id=?', (event['artifact_id'], self.vid)).fetchone()
        basis = self.op.db.execute('SELECT basis FROM commercial_cases WHERE id=?', (event['case_id'],)).fetchone()[0]
        return bool(report and artifact and artifact['content_hash'] in artifact_content_hashes(self.op, artifact['excerpt'])
                    and report['provenance'] == ('reported_by_source' if basis == 'field' else 'simulated')
                    and json.loads(report['evidence']) == [event['artifact_id']]
                    and report['claim'] == claim and report['known_at'] == event['known_at']
                    and report['content_hash'] in report_content_hashes(
                        self.op, report['claim'], report['provenance'],
                        json.loads(report['evidence']), report['known_at'])
                    and report['status'] == 'committed' and review and review['outcome'] == 'supported'
                    and review['report_hash'] == report['content_hash'] and review['verifier_id'] != report['agent_id']
                    and self.op.agent_role(review['verifier_id']) == 'verifier')

    def report(self, cid):
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "commercial")
        case, snapshot = _case(self.op, self.vid, cid, live=False)
        offers = self.op.db.execute('SELECT * FROM commercial_offers WHERE case_id=? ORDER BY version', (cid,)).fetchall()
        for row in offers:
            _offer(self.op, cid, row['id'])
        events = self.op.db.execute('SELECT * FROM commercial_events WHERE case_id=? ORDER BY observed_at,id', (cid,)).fetchall()
        checked = [e for e in events if self._reviewed(e)]
        selected = next((o for o in reversed(offers) if any(e['offer_id'] == o['id'] and e['kind'] == 'acceptance' for e in checked)), offers[-1] if offers else None)
        scoped = [e for e in checked if selected and e['offer_id'] == selected['id']]
        total = lambda kind: sum(json.loads(e['payload'])['amount_minor'] for e in scoped if e['kind'] == kind)
        has = lambda kind: any(e['kind'] == kind for e in scoped)
        paid, refunded = total('payment'), total('refund')
        price = json.loads(selected['payload'])['price_minor'] if selected else None
        accepted = has('acceptance')
        delivered = any(e['kind'] == 'delivery' and json.loads(e['payload'])['result'] == 'accepted' for e in scoped)
        expenses = sum(json.loads(e['payload'])['amount_minor'] for e in checked if e['kind'] == 'expense')
        has_costs = any(e['kind'] == 'expense' for e in checked)
        effort_events = [e for e in checked if e['kind'] == 'effort']
        effort = sum(json.loads(e['payload'])['minutes'] for e in effort_events) if effort_events else None
        issues = {}
        for e in checked:
            if e['kind'] == 'support':
                data = json.loads(e['payload']); issues[data['issue_ref']] = data
        unresolved = sum(d['status'] == 'open' for d in issues.values())
        settled = accepted and price is not None and (price == 0 or paid - refunded >= price)
        deadline_reached = time.time() >= snapshot['protocol']['deadline']
        if case['state'] != 'open' or deadline_reached:
            decision = 'stop_or_review_closed_case'
        elif unresolved:
            decision = 'resolve_customer_support_before_growth'
        elif not offers:
            decision = 'draft_bounded_offer'
        elif len(checked) < len(events):
            decision = 'review_pending_source_evidence'
        elif not accepted:
            decision = 'review_customer_response' if has('decline') else 'await_customer_response'
        elif not settled:
            decision = 'reconcile_payment_no_automatic_charge'
        elif not delivered:
            decision = 'review_manual_delivery_against_agreed_criteria'
        else:
            decision = 'review_followup_and_replication_no_automatic_scale'
        return dict(case_id=cid, basis=case['basis'], state=case['state'], currency=snapshot['protocol']['currency'],
                    followup_due_at=snapshot['protocol'].get('followup_at'),
                    outcome_maturity='followup_recorded' if any(e['kind']=='followup' and json.loads(e['payload'])['window_complete'] for e in checked) else 'provisional; delayed consequences unmeasured',
                    human_offer_review_seconds=sum(json.loads(o['approval_review'])['seconds'] for o in offers if o['approval_review']) if case['basis']=='field' and any(o['approval_review'] for o in offers) else None,
                    offers=[dict(id=o['id'], version=o['version'], state=o['state'], terms=json.loads(o['payload']), evaluation=json.loads(o['evaluation'])) for o in offers],
                    observations=len(events), reviewed_observations=len(checked), pending_or_rejected=len(events)-len(checked),
                    customer_acceptance_reviewed=accepted, collected=formatted(paid) if has('payment') else None,
                    refunded=formatted(refunded) if has('refund') else None,
                    outstanding=formatted(max(0, price-paid+refunded)) if accepted else None,
                    payment_settled=bool(settled), free_order=bool(accepted and price == 0),
                    delivery_accepted_reviewed=delivered, owner_minutes=effort,
                    incremental_expenses=formatted(expenses) if has_costs else None,
                    recorded_cash_contribution=formatted(paid-refunded-expenses) if has_costs and has('payment') else None,
                    full_profit=None, profit_status='unmeasured; unrecorded costs, overheads and tax are not inferred',
                    unresolved_support=unresolved, next_decision=decision,
                    entrepreneurial_ability='not_established', external_actions=0,
                    evidence_status='Version-bound source review judgments; not independent proof of customer benefit or model causality')

    def capability_report(self):
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "commercial")
        _isolate(self.op, self.vid)
        cases = self.op.db.execute("SELECT id,session_id,basis FROM commercial_cases WHERE venture_id=? AND state!='deleted'", (self.vid,)).fetchall()
        fields = []
        for case in cases:
            if case['basis'] == 'field':
                try:
                    fields.append((case, self.report(case['id'])))
                except PermissionError:
                    continue  # invalidated consent/evidence cannot support capability claims
        paying = [(c, r) for c, r in fields if r['payment_settled'] and not r['free_order'] and r['delivery_accepted_reviewed']]
        sessions = {}
        for case, report in paying:
            sessions[case['session_id']] = sessions.get(case['session_id'], 0) + 1
        from .entrepreneur_capabilities import capability_catalog
        return dict(capabilities=capability_catalog(), reviewed_field_paid_deliveries=len(paying),
                    unique_interview_sessions=len(sessions), repeat_paid_sessions=sum(n >= 2 for n in sessions.values()),
                    entrepreneurial_ability='not_established',
                    note='These are workflow observations, not proof AEAN caused sales or equals a human entrepreneur. Synthetic cases are excluded.')

    def close(self, cid, *, outcome, lesson):
        self._gate("commercial:close")
        case, _ = _case(self.op, self.vid, cid, live=False)
        if case['state'] == 'closed' or outcome not in ('delivered_paid', 'delivered_free', 'abandoned', 'inconclusive'):
            raise ValueError('one explicit closure outcome is required')
        _text(lesson, 'lesson and what should change next time')
        report = self.report(cid)
        if outcome.startswith('delivered_'):
            if (not report['payment_settled'] or not report['delivery_accepted_reviewed'] or report['unresolved_support']
                    or report['pending_or_rejected'] or (outcome == 'delivered_free') != report['free_order']):
                raise PermissionError('delivery outcome needs reviewed acceptance, settlement, delivery and no unresolved issues')
        from .memory import MemorySystem
        MemorySystem(
            self.op, self.vid, principal_id=self.principal_id)
        # Lessons stay reported, including synthetic results and abandoned ideas.
        summary = dict(case_id=cid, basis=case['basis'], outcome=outcome, lesson=lesson,
                       collected=report['collected'], refunded=report['refunded'], owner_minutes=report['owner_minutes'],
                       full_profit=None, entrepreneurial_ability='not_established')
        with self._audit('commercial_case_closed', cid, outcome=outcome):
            mid = self.op.db.execute("INSERT INTO memories(mclass,content,epistemic,confidence,source,provenance,importance,access_class,created_at) VALUES('episodic',?,'reported',0,?,?,1,'private',?)",
                                    (_json(summary), f'commercial-case:{cid}', case['basis']+':reviewed_source_judgments', time.time())).lastrowid
            for answer in self.op.db.execute('SELECT memory_id FROM interview_answers WHERE session_id=? AND memory_id IS NOT NULL', (case['session_id'],)).fetchall():
                self.op.db.execute("INSERT INTO memory_links(src,dst,rel,created_at) VALUES(?,?,'depends_on',?)", (mid, answer[0], time.time()))
            self.op.db.execute('INSERT INTO commercial_lessons VALUES(?,?,?,?,?)', (cid, outcome, lesson, mid, time.time()))
            closed = self.op.db.execute("UPDATE commercial_cases SET state='closed' WHERE id=? AND state=?", (cid, case['state']))
            if closed.rowcount != 1:
                raise PermissionError('commercial case changed concurrently')
            self.op.db.execute("UPDATE tasks SET status='done',updated_at=? WHERE id IN (SELECT task_id FROM commercial_offers WHERE case_id=?) AND status NOT IN ('done','failed','cancelled','resolved','partial')", (time.time(), cid))
        return self.report(cid)
