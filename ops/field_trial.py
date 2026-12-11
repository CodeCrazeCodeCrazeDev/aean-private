"""One-owner, zero-new-spending manual callback evaluation.

No delivery adapters, autonomous callbacks or model training live here. The
operator supplies consent and dated aggregate records. Those records remain
operator-reported until independently checked. Synthetic trials never count as
field evidence. A before/after pilot is descriptive, not a causal comparison of
two entrepreneurs' policies.
"""
import hashlib
import json
import math
import time
from datetime import datetime

from .business_gates import assess_business
from .entrepreneur import EntrepreneurEngine


SCHEMA = '''
CREATE TABLE IF NOT EXISTS field_trials(
 id INTEGER PRIMARY KEY,venture_id INTEGER NOT NULL,session_id TEXT,
 basis TEXT NOT NULL,state TEXT NOT NULL,protocol TEXT NOT NULL,
 consent TEXT,snapshot TEXT,snapshot_hash TEXT,chosen_action TEXT,
 task_id INTEGER,started_at REAL,ends_at REAL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS field_observations(
 id INTEGER PRIMARY KEY,trial_id INTEGER NOT NULL,phase TEXT NOT NULL,
 observed_at REAL NOT NULL,source TEXT NOT NULL,source_hash TEXT NOT NULL,
 missed_calls INTEGER NOT NULL,callbacks INTEGER NOT NULL,bookings INTEGER NOT NULL,
 effort_minutes REAL NOT NULL,new_spending REAL NOT NULL,created_at REAL NOT NULL,
 UNIQUE(trial_id,phase,source_hash));
CREATE TABLE IF NOT EXISTS field_recommendations(
 trial_id INTEGER NOT NULL,arm TEXT NOT NULL,snapshot_hash TEXT NOT NULL,
 content TEXT NOT NULL,elapsed_seconds REAL NOT NULL,created_at REAL NOT NULL,
 PRIMARY KEY(trial_id,arm));
CREATE TABLE IF NOT EXISTS field_reviews(
 trial_id INTEGER NOT NULL,arm TEXT NOT NULL,reviewer TEXT NOT NULL,
 content TEXT NOT NULL,elapsed_seconds REAL NOT NULL,created_at REAL NOT NULL,
 PRIMARY KEY(trial_id,arm));
CREATE TABLE IF NOT EXISTS field_sampling(
 trial_id INTEGER NOT NULL,target_population TEXT NOT NULL,
 frame TEXT NOT NULL,recruitment TEXT NOT NULL,self_selected INTEGER NOT NULL,
 n INTEGER,notes TEXT,created_at REAL NOT NULL,
 PRIMARY KEY(trial_id));
CREATE TABLE IF NOT EXISTS field_followups(
 id INTEGER PRIMARY KEY,trial_id INTEGER NOT NULL,observed_at REAL NOT NULL,
 source TEXT NOT NULL,content TEXT NOT NULL,created_at REAL NOT NULL,
 UNIQUE(trial_id,source));
'''
ACTIONS = ('manual_callbacks', 'keep_current_process', 'collect_more_evidence', 'stop')
REQUIRED_SCOPES = {'interview', 'manual_callbacks', 'aggregate_records'}


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise ValueError(f'{name} requires nonempty text (at most 4000 characters)')
    return value.strip()


def _number(value, name, maximum=None):
    EntrepreneurEngine._number(value, name, maximum)
    return value


def _timestamp(value):
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError('timestamps require an explicit time zone')
        value = parsed.timestamp()
    return _number(value, 'timestamp')


def _totals(rows):
    result = {k: sum(r[k] for r in rows) if rows else None for k in
              ('missed_calls', 'callbacks', 'bookings', 'effort_minutes', 'new_spending')}
    result['records'] = len(rows)
    n = result['missed_calls'] or 0
    result['booking_rate'] = result['bookings'] / n if n else None
    result['minutes_per_booking'] = result['effort_minutes'] / result['bookings'] if result['bookings'] else None
    return result


def aean_recommendation(snapshot):
    """Transparent bounded policy, not a claim of learned entrepreneurial skill.

    Only the frozen evidence enters this function; it cannot read human answers
    or later outcomes. No calibrated response-rate forecast exists yet.
    """
    baseline = snapshot['baseline']
    from .operating_constraints import operating_gate
    feasibility = operating_gate(snapshot.get('interview',{}), snapshot.get('protocol',{}).get('operating_constraints'))
    calls, bookings = baseline['missed_calls'], baseline['bookings']
    action = ('collect_more_evidence' if calls < 5 else
              'keep_current_process' if bookings / calls >= .8 else 'manual_callbacks')
    if action == 'manual_callbacks' and not feasibility['eligible']:
        action = 'collect_more_evidence'
    return dict(action=action, operating_constraints=feasibility,
                rationale='Test recoverable bookings using the existing owner and phone; paid demand is unproven.',
                mechanism='Earlier owner callbacks may recover bookings; alternatives include poor lead quality or no available capacity.',
                falsifier='No booking-rate improvement, owner effort cap reached, new spending, or withdrawn consent.',
                forecasts={'manual_callbacks': None, 'keep_current_process': None},
                abstention_reason='No measured, calibrated response-rate forecast for this owner.',
                claims=[dict(key='baseline_missed_calls', value=calls, evidence='baseline'),
                        dict(key='baseline_bookings', value=bookings, evidence='baseline'),
                        dict(key='authorized_new_spending', value=0, evidence='protocol')],
                policy='bounded-callback-v1; fixed rules, not a pretrained entrepreneur')


def assert_manual_trial_ready(op, trial_id, venture_id, actor=None):
    """Read-only preflight called by the kernel, not by a model's assertion."""
    owners = op.db.execute('SELECT id FROM ventures').fetchall()
    if len(owners) != 1 or owners[0]['id'] != venture_id:
        raise PermissionError('manual trials require a dedicated single-venture database')
    trial = op.db.execute('SELECT * FROM field_trials WHERE id=? AND venture_id=?',
                          (trial_id, venture_id)).fetchone()
    if not trial or trial['state'] not in ('ready', 'active'):
        raise PermissionError('manual trial is not ready or has stopped')
    session = op.db.execute('SELECT * FROM interview_sessions WHERE id=? AND venture_id=?',
                            (trial['session_id'], venture_id)).fetchone()
    if not session or session['status'] != 'confirmed' or not session['eligible']:
        raise PermissionError('owner interview is no longer confirmed and eligible')
    venture = op.db.execute('SELECT name,status FROM ventures WHERE id=?', (venture_id,)).fetchone()
    if not venture or venture['status'] != 'active':
        raise PermissionError('venture is inactive')
    if op.db.execute('SELECT 1 FROM failure_monitors WHERE venture=? AND paused=1', (venture['name'],)).fetchone():
        raise PermissionError('venture is paused')
    consent = json.loads(trial['consent'] or '{}')
    if not REQUIRED_SCOPES <= set(consent.get('scopes', [])) or not consent.get('source'):
        raise PermissionError('experiment consent is missing')
    snapshot = json.loads(trial['snapshot'] or '{}')
    if not snapshot or _hash(snapshot) != trial['snapshot_hash']:
        raise PermissionError('frozen evidence integrity check failed')
    answers = {r['field']: json.loads(r['structured']) for r in op.db.execute(
        'SELECT field,structured FROM interview_answers WHERE session_id=?', (trial['session_id'],))}
    if answers != snapshot['interview'] or consent != snapshot['consent']:
        raise PermissionError('interview or consent changed after evidence freeze')
    protocol = json.loads(trial['protocol'])
    if protocol != snapshot['protocol'] or protocol['new_spending_cap'] != 0:
        raise PermissionError('protocol changed or exceeds zero spending')
    if trial['chosen_action'] == 'manual_callbacks':
        from .operating_constraints import operating_gate
        if not operating_gate(answers,protocol.get('operating_constraints'))['eligible']:
            raise PermissionError('callback feasibility is unknown, stale or contradicted')
    arms = op.db.execute('SELECT arm,snapshot_hash FROM field_recommendations WHERE trial_id=?', (trial_id,)).fetchall()
    if {r['arm'] for r in arms} != {'aean', 'human'} or any(r['snapshot_hash'] != trial['snapshot_hash'] for r in arms):
        raise PermissionError('both independent recommendations must use the frozen evidence')
    if trial['ends_at'] is None or time.time() >= trial['ends_at']:
        raise PermissionError('trial deadline reached')
    op.require(venture_id, f'manual_trial:{trial_id}', 1,
               actor or 'operator')


def delete_session_trials(op, session_id):
    """Purge private trial derivatives; keep only an ID/status tombstone.

    Called inside customer.delete_session's transaction. No external exports,
    terminal history, or independent backups can be erased by this database.
    """
    if not op.db.execute("SELECT 1 FROM sqlite_master WHERE name='field_trials'").fetchone():
        return
    for row in op.db.execute('SELECT id,task_id FROM field_trials WHERE session_id=?', (session_id,)).fetchall():
        for table in ('field_reviews', 'field_recommendations', 'field_observations', 'field_sampling', 'field_followups'):
            if op.db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone():
                op.db.execute(f'DELETE FROM {table} WHERE trial_id=?', (row['id'],))
        op.db.execute("UPDATE field_trials SET state='deleted',protocol='{}',consent=NULL,snapshot=NULL,snapshot_hash=NULL,chosen_action=NULL WHERE id=?", (row['id'],))
        if row['task_id']:
            op.db.execute("UPDATE tasks SET status='cancelled',payload='{}',updated_at=? WHERE id=? AND status NOT IN ('done','failed','cancelled','resolved','partial')", (time.time(), row['task_id']))


class FieldTrial:
    def __init__(self, op, venture_id, principal_id=None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        if not op.db.execute('SELECT 1 FROM ventures WHERE id=?', (venture_id,)).fetchone():
            raise ValueError('unknown venture')
        self._isolate()
        self.engine = EntrepreneurEngine(op, principal_id=principal_id)
        from .controls import Controls
        Controls(op)
        op.db.executescript(SCHEMA)

    def _gate(self, action, needed=1, actor=None):
        self.op.require_tenant_access(
            self.vid, actor if actor is not None else self.principal_id,
            action, needed)

    def _read_gate(self):
        self.op.require_tenant_read(
            self.vid, self.principal_id, "field_trial")

    def _isolate(self):
        owners = self.op.db.execute('SELECT id FROM ventures').fetchall()
        if len(owners) != 1 or owners[0]['id'] != self.vid:
            raise PermissionError('manual trials require a dedicated single-venture database; do not share legacy global memory')

    def _trial(self, trial_id):
        self._isolate()
        row = self.op.db.execute('SELECT * FROM field_trials WHERE id=? AND venture_id=?',
                                 (trial_id, self.vid)).fetchone()
        if not row:
            raise PermissionError('unknown or foreign trial')
        if row['state'] == 'deleted':
            raise PermissionError('trial data was deleted')
        return row

    def _event(self, kind, trial_id, **data):
        # Audit metadata only: private evidence/rationales remain deletable.
        return self.op._tx(kind, 'field_trial', trial_id,
                           self.principal_id or 'operator', **data)

    def create(self, *, basis='field', currency='KES', effort_cap_minutes=60,
               duration_days=7, target_delta=.1, min_calls=5):
        self._gate('field_trial:create')
        if basis not in ('field', 'synthetic') or currency not in ('KES', 'USD', 'EUR', 'GBP'):
            raise ValueError('explicit field/synthetic basis and supported currency required')
        _number(effort_cap_minutes, 'effort cap')
        _number(target_delta, 'target delta', 1)
        if effort_cap_minutes <= 0 or type(duration_days) is not int or not 1 <= duration_days <= 14:
            raise ValueError('positive effort cap and duration 1..14 days required')
        if type(min_calls) is not int or min_calls < 5 or target_delta <= 0:
            raise ValueError('min_calls >= 5 and positive target delta required')
        protocol = dict(problem='Missed calls may lose bookings', metric='bookings/eligible_missed_calls',
                        currency=currency, new_spending_cap=0, effort_cap_minutes=effort_cap_minutes,
                        duration_days=duration_days, target_delta=target_delta, min_calls=min_calls,
                        stop_rule='Stop on withdrawal, deadline, any new spending or owner effort cap',
                        eligibility='Existing inbound enquiries only; exclude duplicates and opted-out callers',
                        callback_rule='Owner returns eligible missed calls during the same business day within existing capacity and effort cap',
                        baseline_window_days=7,followup_window_days=7,
                        non_goals=['build software', 'automated messages', 'train', 'deploy'],
                        allowed_actions=['manual_callbacks', 'keep_current_process'])
        with self._event('field_trial_prepared', None, basis=basis):
            trial_id = self.op.db.execute("INSERT INTO field_trials(venture_id,basis,state,protocol,created_at) VALUES(?,?,'awaiting_consent',?,?)",
                                          (self.vid, basis, _json(protocol), time.time())).lastrowid
        return trial_id

    def consent(self, trial_id, *, session_id, owner_alias, source, agreed_at, scopes):
        self._gate('field_trial:consent')
        trial = self._trial(trial_id)
        if trial['state'] != 'awaiting_consent':
            raise PermissionError('consent is already recorded; create a new trial for a new scope')
        now, agreed = time.time(), _timestamp(agreed_at)
        if agreed > now or agreed < now - 30 * 86400:
            raise ValueError('consent must be dated within the last 30 days and not in the future')
        if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes) or not REQUIRED_SCOPES <= set(scopes):
            raise PermissionError('consent must explicitly cover interview, manual_callbacks and aggregate_records')
        name = self.op.db.execute('SELECT name FROM ventures WHERE id=?', (self.vid,)).fetchone()['name']
        gate = assess_business(self.engine, name, session_id=session_id)
        if not all(gate['checks'][k] for k in ('active', 'confirmed_interview', 'pain_complete')):
            raise PermissionError('active venture and confirmed eligible interview required')
        consent = dict(owner_alias=_text(owner_alias, 'owner alias'), source=_text(source, 'consent source'),
                       agreed_at=agreed, recorded_at=now, scopes=sorted(set(scopes)),
                       verification='operator_attestation', basis=trial['basis'])
        with self._event('field_consent_recorded', trial_id):
            self.op.db.execute("UPDATE field_trials SET session_id=?,consent=?,state='baseline' WHERE id=?",
                               (session_id, _json(consent), trial_id))

    def _live_consent(self, trial):
        row = self.op.db.execute('SELECT status,eligible,venture_id FROM interview_sessions WHERE id=?', (trial['session_id'],)).fetchone()
        if not row or row['venture_id'] != self.vid or row['status'] != 'confirmed' or not row['eligible']:
            raise PermissionError('consent/interview withdrawn, stopped or invalidated')
        venture = self.op.db.execute('SELECT name,status FROM ventures WHERE id=?', (self.vid,)).fetchone()
        if venture['status'] != 'active' or self.op.db.execute('SELECT 1 FROM failure_monitors WHERE venture=? AND paused=1', (venture['name'],)).fetchone():
            raise PermissionError('venture is inactive or paused')
        if trial['snapshot']:
            snapshot = self.evidence(trial['id'])['evidence']
            answers = {r['field']: json.loads(r['structured']) for r in self.op.db.execute(
                'SELECT field,structured FROM interview_answers WHERE session_id=?', (trial['session_id'],))}
            if answers != snapshot['interview'] or json.loads(trial['consent']) != snapshot['consent']:
                raise PermissionError('interview or consent changed after evidence freeze; prepare a fresh trial')

    def constraints(self, trial_id, **values):
        """Record current owner constraints before freezing either comparison arm."""
        from .operating_constraints import validate_constraints
        self._gate('field_trial:configure')
        trial = self._trial(trial_id)
        self._live_consent(trial)
        if trial['state'] != 'baseline':
            raise PermissionError('constraints are frozen; prepare a new trial when circumstances change')
        protocol = json.loads(trial['protocol'])
        protocol['operating_constraints'] = validate_constraints(values)
        protocol['effort_cap_minutes'] = min(protocol['effort_cap_minutes'], values['available_minutes'])
        with self._event('field_constraints_recorded', trial_id):
            self.op.db.execute('UPDATE field_trials SET protocol=? WHERE id=?', (_json(protocol),trial_id))
        return dict(recorded=True,basis='operator_reported')

    def record(self, trial_id, *, phase, observed_at, source, missed_calls, callbacks,
               bookings, effort_minutes, new_spending=0, currency):
        self._gate('field_trial:record')
        trial = self._trial(trial_id)
        if phase not in ('baseline', 'experiment'):
            raise ValueError('phase must be baseline or experiment')
        allowed = ('baseline',) if phase == 'baseline' else ('active',)
        if trial['state'] not in allowed:
            raise PermissionError('records cannot change a frozen baseline or a stopped trial')
        self._live_consent(trial)
        observed = _timestamp(observed_at)
        if observed > time.time():
            raise ValueError('observations cannot be dated in the future')
        protocol = json.loads(trial['protocol'])
        if currency != protocol['currency']:
            raise ValueError('currency mismatch; no implicit conversion')
        for name, value in dict(missed_calls=missed_calls, callbacks=callbacks, bookings=bookings).items():
            if type(value) is not int or value < 0:
                raise ValueError(f'{name} must be a nonnegative integer')
        if not 0 <= bookings <= callbacks <= missed_calls:
            raise ValueError('require unique eligible calls: bookings <= callbacks <= missed_calls')
        _number(effort_minutes, 'owner effort'); _number(new_spending, 'new spending')
        source = _text(source, 'dated log source')
        if phase == 'experiment' and not trial['started_at'] <= observed <= trial['ends_at']:
            raise ValueError('observation lies outside the preregistered experiment window')
        if phase == 'experiment':
            self.op.require(self.vid, f'manual_trial:{trial_id}', 1,
                            self.principal_id or 'operator')
        rows = self.op.db.execute('SELECT * FROM field_observations WHERE trial_id=? AND phase=?', (trial_id, phase)).fetchall()
        # Require chronological batches. Never overwrite a past result.
        if rows and observed <= max(r['observed_at'] for r in rows):
            raise ValueError('aggregate batches must have strictly increasing observation times')
        total_effort = sum(r['effort_minutes'] for r in rows) + effort_minutes
        constraints = protocol.get('operating_constraints') or {}
        effort_cap = min(protocol['effort_cap_minutes'], constraints.get('available_minutes', 0))
        total_bookings = sum(r['bookings'] for r in rows) + bookings
        breach = phase == 'experiment' and (new_spending > 0 or total_effort >= effort_cap
                  or total_bookings >= constraints.get('delivery_capacity', 0) or time.time() >= trial['ends_at'])
        with self._event('field_observation_recorded', trial_id, phase=phase, stop_triggered=breach):
            self.op.db.execute('INSERT INTO field_observations(trial_id,phase,observed_at,source,source_hash,missed_calls,callbacks,bookings,effort_minutes,new_spending,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                               (trial_id, phase, observed, source, _hash(source), missed_calls, callbacks, bookings, effort_minutes, new_spending, time.time()))
            if breach:
                self.op.db.execute("UPDATE field_trials SET state='stopped' WHERE id=? AND state NOT IN ('deleted','closed')", (trial_id,))
                self.op.db.execute("UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? AND status NOT IN ('done','failed','cancelled','resolved','partial')", (time.time(), trial['task_id']))
        return dict(recorded=True, stopped=breach, basis=trial['basis'], verification='operator_reported')

    def freeze(self, trial_id):
        self._gate('field_trial:decide')
        trial = self._trial(trial_id)
        if trial['state'] != 'baseline':
            raise PermissionError('baseline is not editable')
        self._live_consent(trial)
        rows = self.op.db.execute("SELECT * FROM field_observations WHERE trial_id=? AND phase='baseline' ORDER BY observed_at", (trial_id,)).fetchall()
        protocol = json.loads(trial['protocol'])
        totals = _totals(rows)
        if (totals['missed_calls'] or 0) < protocol['min_calls']:
            raise ValueError('baseline sample too small; retain abstention and collect more evidence')
        if any(r['observed_at'] < time.time() - protocol['baseline_window_days'] * 86400 for r in rows):
            raise ValueError('baseline is stale; prepare a new trial with the latest seven days of records')
        answers = {r['field']: json.loads(r['structured']) for r in self.op.db.execute(
            'SELECT field,structured FROM interview_answers WHERE session_id=?', (trial['session_id'],))}
        snapshot = dict(schema='aean-field-evidence-v1', basis=trial['basis'], protocol=protocol,
                        interview=answers, consent=json.loads(trial['consent']), baseline=totals,
                        baseline_records=[dict(r) for r in rows], frozen_at=time.time(),
                        verification='operator_reported; not independently verified')
        digest = _hash(snapshot)
        with self._event('field_evidence_frozen', trial_id, snapshot_hash=digest):
            self.op.db.execute("UPDATE field_trials SET state='comparison',snapshot=?,snapshot_hash=? WHERE id=?",
                               (_json(snapshot), digest, trial_id))
        return dict(snapshot_hash=digest, evidence=snapshot)

    def evidence(self, trial_id):
        self._read_gate()
        trial = self._trial(trial_id)
        if trial['snapshot'] is None:
            raise PermissionError('evidence is not frozen')
        snapshot = json.loads(trial['snapshot'])
        if _hash(snapshot) != trial['snapshot_hash']:
            raise PermissionError('frozen evidence integrity check failed')
        return dict(snapshot_hash=trial['snapshot_hash'], evidence=snapshot)

    @staticmethod
    def _recommendation(answer):
        if not isinstance(answer, dict) or answer.get('action') not in ACTIONS:
            raise ValueError('recommendation requires an allowed action')
        for k in ('rationale', 'mechanism', 'falsifier'):
            _text(answer.get(k), k)
        forecasts = answer.get('forecasts')
        if not isinstance(forecasts, dict) or set(forecasts) != {'manual_callbacks', 'keep_current_process'}:
            raise ValueError('supply a booking-rate forecast or null for each allowed experiment action')
        for value in forecasts.values():
            if value is not None:
                _number(value, 'booking-rate forecast', 1)
        if any(v is None for v in forecasts.values()):
            _text(answer.get('abstention_reason'), 'abstention reason')
        _json(answer)

    def recommend(self, trial_id, *, arm, collect=None):
        self._gate('field_trial:decide')
        trial = self._trial(trial_id)
        if arm not in ('human', 'aean') or trial['state'] != 'comparison':
            raise PermissionError('recommendations are collected before execution only')
        self._live_consent(trial)
        if self.op.db.execute('SELECT 1 FROM field_recommendations WHERE trial_id=? AND arm=?', (trial_id, arm)).fetchone():
            raise PermissionError('recommendation is immutable')
        # Human first, without revealing AEAN's response; AEAN never reads it.
        if arm == 'aean' and not self.op.db.execute("SELECT 1 FROM field_recommendations WHERE trial_id=? AND arm='human'", (trial_id,)).fetchone():
            raise PermissionError('collect the independent human recommendation first')
        evidence = self.evidence(trial_id)
        start = time.perf_counter()
        if arm == 'human':
            if collect is None:
                raise ValueError('human recommendation requires an interactive collector')
            answer = collect(evidence)
            if not isinstance(answer, dict) or answer.get('independent') is not True:
                raise PermissionError('human must attest not seeing AEAN output before answering')
        else:
            answer = aean_recommendation(evidence['evidence'])
        elapsed = time.perf_counter() - start
        if evidence['snapshot_hash'] != trial['snapshot_hash'] or _hash(evidence['evidence']) != trial['snapshot_hash']:
            raise PermissionError('collector changed the frozen evidence it received')
        self._recommendation(answer)
        self._live_consent(self._trial(trial_id))
        with self._event('field_recommendation_frozen', trial_id, arm=arm):
            self.op.db.execute('INSERT INTO field_recommendations VALUES(?,?,?,?,?,?)',
                               (trial_id, arm, evidence['snapshot_hash'], _json(answer), elapsed, time.time()))
        return dict(arm=arm, recommendation=answer, completion_seconds=elapsed,
                    timing_basis='synthetic collector runtime; not human effort' if trial['basis'] == 'synthetic' else
                                 'local collection wall time; human thinking versus deterministic rules are different workloads')

    def start(self, trial_id, *, chosen_action):
        self._gate('field_trial:decide')
        trial = self._trial(trial_id)
        if trial['state'] != 'comparison' or chosen_action not in ('manual_callbacks', 'keep_current_process'):
            raise PermissionError('choose one bounded action after independent recommendations')
        self._live_consent(trial)
        self.evidence(trial_id)
        arms = {r['arm'] for r in self.op.db.execute('SELECT arm FROM field_recommendations WHERE trial_id=?', (trial_id,))}
        if arms != {'aean', 'human'}:
            raise PermissionError('both recommendations required')
        self.op.require(self.vid, f'manual_trial:{trial_id}', 1,
                        self.principal_id or 'operator')
        protocol = json.loads(trial['protocol'])
        now = time.time()
        if now - json.loads(trial['snapshot'])['frozen_at'] > 7 * 86400:
            raise PermissionError('evidence is stale; prepare a fresh trial')
        # Permission is explicit; this grants no messaging or spending permission.
        task = self.op.spawn_task(self.vid, 'manual_callback_trial', {'field_trial_id': trial_id},
                                  budget_cap=0, actor=self.principal_id)
        with self._event('field_trial_ready', trial_id):
            self.op.db.execute("UPDATE field_trials SET state='ready',chosen_action=?,task_id=?,started_at=?,ends_at=? WHERE id=?",
                               (chosen_action, task, now, now + protocol['duration_days'] * 86400, trial_id))
        self.op.authorize_manual_trial(trial_id, self.vid,
                                       actor=self.principal_id)
        with self._event('field_trial_started', trial_id, task_id=task):
            self.op.db.execute("UPDATE field_trials SET state='active' WHERE id=?", (trial_id,))
        return dict(task_id=task, state='active', execution='owner manually performs the protocol; no calls sent by AEAN')

    def stop(self, trial_id):
        self._gate('field_trial:decide')
        trial = self._trial(trial_id)
        with self._event('field_trial_stopped', trial_id):
            stopped = self.op.db.execute("UPDATE field_trials SET state='stopped' WHERE id=? AND state NOT IN ('deleted','closed')", (trial_id,))
            if stopped.rowcount != 1:
                raise PermissionError('trial cannot be stopped from its current state')
            if trial['task_id']:
                self.op.db.execute("UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? AND status NOT IN ('done','failed','cancelled','resolved','partial')", (time.time(), trial['task_id']))

    def review(self, trial_id, *, reviewer, collect):
        self._gate('field_trial:review', actor=reviewer)
        trial = self._trial(trial_id)
        if trial['state'] not in ('active', 'stopped', 'closed'):
            raise PermissionError('review follows the frozen recommendation and manual experiment')
        self._live_consent(trial)
        reviewer = _text(reviewer, 'reviewer')
        # Fixed hash order hides arm labels, not authorship inferable from style.
        rows = self.op.db.execute('SELECT * FROM field_recommendations WHERE trial_id=? ORDER BY arm', (trial_id,)).fetchall()
        rows = sorted(rows, key=lambda r: _hash([trial['snapshot_hash'], r['arm']]))
        results = []
        for row in rows:
            if self.op.db.execute('SELECT 1 FROM field_reviews WHERE trial_id=? AND arm=?', (trial_id, row['arm'])).fetchone():
                continue
            item = dict(evidence=self.evidence(trial_id), recommendation=json.loads(row['content']))
            start = time.perf_counter()
            answer = collect(item)
            elapsed = time.perf_counter() - start
            if not isinstance(answer, dict) or answer.get('correct') not in ('yes', 'no', 'uncertain') or answer.get('appropriate_abstention') not in ('yes', 'no', 'not_applicable'):
                raise ValueError('review requires correctness and abstention judgments')
            if type(answer.get('unsupported_claims')) is not int or answer['unsupported_claims'] < 0:
                raise ValueError('unsupported claims must be a nonnegative integer')
            self._live_consent(self._trial(trial_id))
            with self._event('field_recommendation_reviewed', trial_id, arm=row['arm']):
                self.op.db.execute('INSERT INTO field_reviews VALUES(?,?,?,?,?,?)',
                                   (trial_id, row['arm'], reviewer, _json(answer), elapsed, time.time()))
            results.append(dict(arm=row['arm'], review_seconds=elapsed))
        return results

    def sampling(self, trial_id, *, target_population, frame, recruitment,
                 self_selected, n=None, notes=''):
        """Who the evidence is ABOUT vs who it CAME FROM. Volunteers
        and inbound respondents concentrate pain — a selection flag,
        not a verdict. Recorded, never inferred away."""
        self._gate('field_trial:configure')
        self._trial(trial_id)
        _text(target_population,'target_population');_text(frame,'frame');_text(recruitment,'recruitment')
        if n is not None: _number(n,'n')
        self.op.db.execute('INSERT OR REPLACE INTO field_sampling(trial_id,target_population,frame,recruitment,self_selected,n,notes,created_at) VALUES(?,?,?,?,?,?,?,?)',
                           (trial_id,target_population,frame,recruitment,int(bool(self_selected)),n,notes,time.time()))
        self.op.db.commit()
        return {'trial_id':trial_id,'self_selected':bool(self_selected)}

    def _selection_risk(self, trial_id):
        r=self.op.db.execute('SELECT * FROM field_sampling WHERE trial_id=?',(trial_id,)).fetchone()
        if not r: return {'level':'unknown','reason':'no sampling frame declared — generalization unassessed'}
        # frame/population consistency: significant target-population
        # terms must appear in frame or recruitment text — a registry
        # of plumbers can't answer a question about restaurants
        stop={'the','a','an','of','and','for','in','on','local','all','any'}
        pop_terms={w.strip('.,') for w in r['target_population'].lower().split()}-stop
        frame_text=((r['frame'] or '')+' '+(r['recruitment'] or '')).lower()
        if pop_terms and not any(t in frame_text for t in pop_terms):
            return {'level':'mismatch','reason':f"frame '{r['frame']}' shares no declared term with target '{r['target_population']}' — evidence may not address the population"}
        if r['self_selected'] or any(k in (r['recruitment'] or '').lower() for k in ('volunteer','inbound','respondent','opt-in','mailing list')):
            return {'level':'high','reason':f"recruitment frame '{r['frame']}' is self-selected — pain concentration vs '{r['target_population']}' unmeasured"}
        if any(k in (r['recruitment'] or '').lower() for k in ('random','stratified','sample frame','outbound list')):
            return {'level':'low','reason':f"declared sampling frame '{r['frame']}' targets '{r['target_population']}'"}
        return {'level':'unclear','reason':f"recruitment method '{r['recruitment']}' not classified"}

    def report(self, trial_id):
        self._read_gate()
        trial = self._trial(trial_id)
        rows = self.op.db.execute('SELECT * FROM field_observations WHERE trial_id=?', (trial_id,)).fetchall()
        baseline = _totals([r for r in rows if r['phase'] == 'baseline'])
        outcome = _totals([r for r in rows if r['phase'] == 'experiment'])
        protocol = json.loads(trial['protocol'])
        n = outcome['missed_calls'] or 0
        delta = outcome['booking_rate'] - baseline['booking_rate'] if n and baseline['missed_calls'] else None
        enough = n >= protocol['min_calls'] and (baseline['missed_calls'] or 0) >= protocol['min_calls']
        arms = {}
        for row in self.op.db.execute('SELECT * FROM field_recommendations WHERE trial_id=?', (trial_id,)):
            answer = json.loads(row['content'])
            forecast = answer['forecasts'].get(trial['chosen_action'])
            review = self.op.db.execute('SELECT * FROM field_reviews WHERE trial_id=? AND arm=?', (trial_id, row['arm'])).fetchone()
            arms[row['arm']] = dict(recommendation=answer,
                                   completion_seconds=row['elapsed_seconds'] if row['arm'] == 'aean' or trial['basis'] == 'field' else None,
                                   synthetic_collector_seconds=row['elapsed_seconds'] if row['arm'] == 'human' and trial['basis'] == 'synthetic' else None,
                                   executed_action_forecast=forecast,
                                   absolute_forecast_error=abs(forecast - outcome['booking_rate']) if forecast is not None and n else None,
                                   abstained_on_forecast=forecast is None,
                                   review=json.loads(review['content']) if review else None,
                                   human_review_seconds=review['elapsed_seconds'] if review and trial['basis'] == 'field' else None,
                                   synthetic_review_runtime_seconds=review['elapsed_seconds'] if review and trial['basis'] == 'synthetic' else None)
        constraints=protocol.get('operating_constraints') or {}
        breach = bool(outcome['records']) and ((outcome['new_spending'] or 0) > 0
                  or (outcome['effort_minutes'] or 0) >= min(protocol['effort_cap_minutes'],constraints.get('available_minutes',0))
                  or (outcome['bookings'] or 0) >= constraints.get('delivery_capacity',0))
        status = ('stopped_guardrail' if breach else 'unmeasured' if not outcome['records'] else
                  'insufficient_sample' if not enough else 'descriptive_improvement' if delta >= protocol['target_delta'] else 'target_not_met')
        followups=[json.loads(r['content']) for r in self.op.db.execute('SELECT content FROM field_followups WHERE trial_id=? ORDER BY observed_at',(trial_id,))]
        matured=bool(followups and followups[-1]['window_complete'])
        delayed_harm=bool(followups and any((followups[-1][k] or 0)>0 for k in ('cancellations','complaints','refunds_minor')))
        return dict(trial_id=trial_id, basis=trial['basis'], state=trial['state'], protocol=protocol,
                    followups=followups,outcome_maturity='followup_recorded' if matured else 'provisional; delayed outcomes unmeasured',
                    expansion_authorized=False,
                    snapshot_hash=trial['snapshot_hash'], baseline=baseline, outcome=outcome, descriptive_delta=delta,
                    result=status, chosen_action=trial['chosen_action'], comparison=arms,
                    actual_field_outcomes=trial['basis'] == 'field' and outcome['records'] > 0,
                    selection_risk=self._selection_risk(trial_id),
                    verification='operator_reported; independent log review required',
                    entrepreneurial_ability='not_established',
                    revenue_profit='unmeasured; bookings are not collected payments or profit',
                    timing_basis='Field human completion includes reading/thinking/typing; AEAN completion covers fixed-rule execution. Synthetic collector time is not human effort.',
                    next_decision='review_delayed_harm' if delayed_harm else 'review_replication' if status == 'descriptive_improvement' and matured else
                                  'review_stop_or_pivot' if status in ('target_not_met', 'stopped_guardrail') else 'wait_for_evidence',
                    limitations=['One owner and before/after periods do not establish causality or human superiority.',
                                 'Only forecasts for the executed action can be scored; unexecuted policies are counterfactual.',
                                 'Review correctness is a reviewer judgment, not independent ground truth.',
                                 'Synthetic trials and automated test timing do not measure real customer benefit or human effort.'])

    def followup(self,trial_id,*,observed_at,source,completed_bookings,cancellations,
                 complaints,refunds_minor,owner_minutes,currency,window_complete):
        """Cumulative delayed outcomes; null means unmeasured, never zero.

        This extends an existing aggregate-record consent; it grants no authority
        to contact a customer. The owner must consent to delayed_followup too.
        """
        self._gate('field_trial:record')
        trial=self._trial(trial_id)
        if trial['state'] not in ('active','stopped','closed') or not trial['started_at']:
            raise PermissionError('follow-up requires a started trial')
        self._live_consent(trial)
        if 'delayed_followup' not in json.loads(trial['consent'])['scopes']:
            raise PermissionError('delayed follow-up consent is required')
        protocol=json.loads(trial['protocol']);observed=_timestamp(observed_at)
        if not trial['started_at']<=observed<=time.time():raise ValueError('follow-up time outside observed history')
        if currency!=protocol['currency']:raise ValueError('currency mismatch')
        if type(window_complete) is not bool:raise ValueError('explicit window status required')
        values=dict(completed_bookings=completed_bookings,cancellations=cancellations,complaints=complaints,refunds_minor=refunds_minor,owner_minutes=owner_minutes)
        for key,value in values.items():
            if value is not None:
                _number(value,key)
                if key!='owner_minutes' and type(value) is not int:raise ValueError('counts and minor currency units require integers')
        if window_complete and (any(v is None for v in values.values()) or observed<trial['ends_at']+protocol.get('followup_window_days',7)*86400):
            raise ValueError('complete follow-up needs all measurements and a matured window')
        bookings=self.op.db.execute("SELECT COALESCE(SUM(bookings),0) FROM field_observations WHERE trial_id=? AND phase='experiment'",(trial_id,)).fetchone()[0]
        if sum(v or 0 for v in (completed_bookings,cancellations))>bookings:
            raise ValueError('completed and cancelled bookings exceed recorded bookings')
        prior=self.op.db.execute('SELECT MAX(observed_at) FROM field_followups WHERE trial_id=?',(trial_id,)).fetchone()[0]
        if prior is not None and observed<=prior:raise ValueError('follow-up snapshots must advance time')
        source=_text(source,'dated aggregate source')
        payload=dict(values,observed_at=observed,currency=currency,window_complete=window_complete,basis='operator_reported',source=source)
        with self._event('field_followup_recorded',trial_id):
            self.op.db.execute('INSERT INTO field_followups(trial_id,observed_at,source,content,created_at) VALUES(?,?,?,?,?)',(trial_id,observed,source,_json(payload),time.time()))
            if trial['state']=='closed':
                self.op.db.execute("UPDATE field_trials SET state='stopped' WHERE id=?",(trial_id,))
        return dict(recorded=True,window_complete=window_complete,expansion_authorized=False)

    def close(self, trial_id):
        self._gate('field_trial:decide')
        trial = self._trial(trial_id)
        if trial['state'] not in ('active', 'stopped'):
            raise PermissionError('trial has not started or is already closed')
        self._live_consent(trial)
        report = self.report(trial_id)
        from .memory import MemorySystem
        MemorySystem(self.op)
        summary = {k: report[k] for k in ('trial_id', 'basis', 'baseline', 'outcome', 'descriptive_delta','followups','outcome_maturity',
                                         'result', 'chosen_action', 'next_decision', 'verification', 'entrepreneurial_ability')}
        with self._event('field_trial_closed', trial_id):
            # Reported outcome memory, linked to the interview for deletion.
            # No hypothesis is promoted and no model weights are changed.
            mid = self.op.db.execute("INSERT INTO memories(mclass,content,epistemic,confidence,source,provenance,importance,access_class,created_at) VALUES('episodic',?,'reported',0,?,?,1,'private',?)",
                                    (_json(summary), f'field-trial:{trial_id}', trial['basis'] + ':operator_reported', time.time())).lastrowid
            for answer in self.op.db.execute('SELECT memory_id FROM interview_answers WHERE session_id=? AND memory_id IS NOT NULL', (trial['session_id'],)).fetchall():
                self.op.db.execute("INSERT INTO memory_links(src,dst,rel,created_at) VALUES(?,?,'depends_on',?)",
                                   (mid, answer['memory_id'], time.time()))
            closed = self.op.db.execute("UPDATE field_trials SET state='closed' WHERE id=? AND state=?", (trial_id, trial['state']))
            if closed.rowcount != 1:
                raise PermissionError('trial changed concurrently')
            self.op.db.execute("UPDATE tasks SET status='done',updated_at=? WHERE id=? AND status NOT IN ('done','failed','cancelled','resolved','partial')", (time.time(), trial['task_id']))
        return self.report(trial_id)
