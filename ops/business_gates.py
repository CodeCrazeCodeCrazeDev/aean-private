"""One conservative business decision policy for standalone and research callers.

An interview is a reported claim, financial inputs are assumptions, and a
recommendation never grants execution authority. This policy does not infer
verified demand from a filled-in form or a favourable financial ratio.
"""
import json


def assess_business(engine, venture, *, session_id=None, economics=None):
    op = engine.op
    owners = op.db.execute('SELECT id,status FROM ventures WHERE name=?', (venture,)).fetchall()
    if len(owners) > 1:
        raise ValueError('ambiguous venture name')
    tables = {r['name'] for r in op.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    owner = owners[0] if owners else None
    session = None
    if session_id is not None:
        if not owner or 'interview_sessions' not in tables:
            raise PermissionError('confirmed, owned interview required')
        session = op.db.execute('SELECT * FROM interview_sessions WHERE id=? AND venture_id=?',
                                (session_id, owner['id'])).fetchone()
        if session is None:
            raise PermissionError('unknown or foreign interview')
    elif owner and 'interview_sessions' in tables:
        sessions = op.db.execute("SELECT * FROM interview_sessions WHERE venture_id=? AND status='confirmed'",
                                 (owner['id'],)).fetchall()
        # Never silently choose between different owners' reported problems.
        if len(sessions) == 1:
            session = sessions[0]

    active = bool(owner and owner['status'] == 'active')
    if owner and 'failure_monitors' in tables:
        active = active and not op.db.execute('SELECT 1 FROM failure_monitors WHERE venture=? AND paused=1',
                                              (venture,)).fetchone()
    consent = bool(session and session['status'] == 'confirmed' and session['eligible'])
    pain = engine.pain_gate(venture, session['pain_id']) if consent and session['pain_id'] else {
        'pass': False, 'missing': 'confirmed, eligible interview', 'reason': 'research the pain with a consenting owner'}
    consent = consent and bool(session['pain_id'])
    fields = {}
    if consent:
        pain_owner = op.db.execute('SELECT venture FROM pain_records WHERE id=?', (session['pain_id'],)).fetchone()
        if not pain_owner or pain_owner['venture'] != venture:
            raise PermissionError('interview pain record belongs to another venture')
        fields = {r['field']: json.loads(r['structured']) for r in op.db.execute(
            'SELECT field,structured FROM interview_answers WHERE session_id=?', (session['id'],))}
    wtp = fields.get('wtp', {}).get('value')
    positive_wtp = (isinstance(wtp, (int, float)) and not isinstance(wtp, bool) and wtp > 0)
    zero_wtp = wtp == 0
    from .operating_constraints import operating_gate
    feasibility = operating_gate(fields)
    unit = None
    if economics is not None:
        if not active or not consent or not pain['pass']:
            raise PermissionError('active venture and confirmed owner evidence required before economics assessment')
        required = {'cac', 'ltv', 'margin', 'payback_months', 'churn', 'currency', 'period'}
        if not isinstance(economics, dict) or set(economics) != required:
            raise ValueError('economics requires CAC, LTV, margin, payback_months, churn, currency and period')
        if economics['currency'] not in ('KES', 'USD', 'EUR', 'GBP') or economics['period'] != 'month':
            raise ValueError('state one supported currency and monthly churn period; no automatic FX conversion')
        unit = engine.unit_economics(venture, **{k: economics[k] for k in
                                                ('cac', 'ltv', 'margin', 'payback_months', 'churn')})
        unit.update(currency=economics['currency'], period='month',
                    units={'cac': 'currency/customer', 'ltv': 'lifetime currency/customer',
                           'margin': 'fraction', 'payback_months': 'months', 'churn': 'fraction/month'},
                    basis='operator_supplied_assumptions', measurement_verified=False)

    if not active and owner:
        action, reason = 'stop', 'Venture is inactive or paused'
    elif session and session['status'] in ('stopped', 'deleted'):
        action, reason = 'stop', 'Interview stopped or consent withdrawn; do not continue the previous decision'
    elif not consent or not pain['pass']:
        action, reason = 'research_the_pain', 'Obtain or clarify a confirmed, consenting owner interview'
    elif zero_wtp:
        action, reason = 'kill_or_pivot_proposal', 'Explicit zero willingness to pay: do not infer paid demand; a free process test is still possible'
    elif not positive_wtp:
        action, reason = 'clarify', 'Willingness to pay is unknown; scoring defaults are not payment evidence'
    elif feasibility['blockers']:
        action, reason = 'clarify', 'Resolve reported operating prohibitions before proposing a business experiment'
    elif unit is None:
        action, reason = 'measure_unit_economics', 'Currency, units, period and economics must be explicit'
    elif unit['verdict'] != 'healthy':
        action, reason = 'kill_or_pivot_proposal', 'Supplied economics fail the base case or stress scenarios'
    else:
        action, reason = 'review_small_experiment', 'Favourable assumptions justify a bounded test, not building'
    return dict(gate_version='business-v1', venture=venture, session_id=session['id'] if session else None,
                pain_gate=pain, operating_constraints=feasibility, unit_economics=unit, action=action, reason=reason,
                checks=dict(active=bool(active), confirmed_interview=bool(consent),
                            pain_complete=bool(pain['pass']), positive_stated_wtp=positive_wtp,
                            measured_demand=False),
                build_authorized=False, new_spending=0,
                note='Reported claims, scoring, assumed economics and simulation never authorize building or prove customer value.')
