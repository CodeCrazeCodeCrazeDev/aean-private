"""One conservative business decision policy for standalone and research callers.

An interview is a reported claim, financial inputs are assumptions, and a
recommendation never grants execution authority. This policy does not infer
verified demand from a filled-in form or a favourable financial ratio.
"""
import json
import re


def reported_payment_tier(value):
    """Classify a statement, never verify a transaction from interview prose."""
    s = str(value).casefold().strip()
    if re.search(r"\b(?:unpaid|not|never|no|unconfirmed|pending|will|might|could)\b", s):
        return 'stated'
    if re.search(r'\b(?:prepaid|deposit placed|deposit paid|deposit received)\b', s):
        return 'prepaid'
    if re.search(r'\b(?:paid|payment received)\b', s):
        return 'paid'
    # Invoice, subscription, pre-order and letter of intent do not prove payment.
    return 'stated'


def assess_business(engine, venture, *, session_id=None, economics=None):
    op = engine.op
    owners = op.db.execute('SELECT id,status FROM ventures WHERE name=?', (venture,)).fetchall()
    if len(owners) > 1:
        raise ValueError('ambiguous venture name')
    tables = {r['name'] for r in op.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    owner = owners[0] if owners else None
    if owner is not None:
        op.require_tenant_read(
            owner['id'], getattr(engine, 'principal_id', None), 'venture')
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
    # payer evidence is tiered: money that already moved outranks a
    # statement about money. 'stated' demand is a lead, not proof.
    ev_raw = str(fields.get('wtp_evidence', {}).get('value',
                 fields.get('payment_evidence', {}).get('value', 'stated'))).lower()
    payer_tier = reported_payment_tier(ev_raw)
    # the interviewee's role matters: a user who isn't the budget
    # owner can't deliver the revenue signal their wtp implies
    role_raw = str(fields.get('user_is_buyer', {}).get('value',
                  fields.get('payer_role', {}).get('value', 'same'))).lower()
    payer_is_decision_maker = not any(k in role_raw for k in
                                      ('no', 'different', 'other', 'manager', 'finance', 'procurement'))
    from .operating_constraints import operating_gate
    feasibility = operating_gate(fields)
    unit = None
    cashflow = None
    sales_cycle_flag = None
    if economics is not None:
        if not active or not consent or not pain['pass']:
            raise PermissionError('active venture and confirmed owner evidence required before economics assessment')
        required = {'cac', 'ltv', 'margin', 'payback_months', 'churn', 'currency', 'period'}
        if not isinstance(economics, dict) or not required <= set(economics):
            raise ValueError('economics requires CAC, LTV, margin, payback_months, churn, currency and period')
        if economics['currency'] not in ('KES', 'USD', 'EUR', 'GBP') or economics['period'] != 'month':
            raise ValueError('state one supported currency and monthly churn period; no automatic FX conversion')
        unit = engine.unit_economics(venture, **{k: economics[k] for k in
                                                ('cac', 'ltv', 'margin', 'payback_months', 'churn')})
        unit.update(currency=economics['currency'], period='month',
                    units={'cac': 'currency/customer', 'ltv': 'lifetime currency/customer',
                           'margin': 'fraction', 'payback_months': 'months', 'churn': 'fraction/month'},
                    basis='operator_supplied_assumptions', measurement_verified=False)
        # optional cash-runway model: favourable LTV/CAC with fatal
        # collection lag is still a dead venture
        cash_keys = {'cash_on_hand', 'monthly_fixed_cost', 'price',
                     'new_customers_per_month'}
        if cash_keys <= set(economics):
            cashflow = engine.cashflow_survival(
                venture,
                cash_on_hand=economics['cash_on_hand'],
                monthly_fixed_cost=economics['monthly_fixed_cost'],
                price=economics['price'],
                new_customers_per_month=economics['new_customers_per_month'],
                churn=economics['churn'], cac=economics['cac'],
                collection_lag_months=int(economics.get('collection_lag_months', 0)),
                refund_rate=economics.get('refund_rate', 0.0),
                support_cost_per_customer=economics.get('support_cost_per_customer', 0.0),
                implementation_cost_per_customer=economics.get('implementation_cost_per_customer', 0.0),
                sales_cycle_months=int(economics.get('sales_cycle_months', 0)))
        # long-cycle flag: months with zero revenue before the first
        # collection vs runway the cash actually covers
        if 'sales_cycle_months' in economics:
            pre_rev = int(economics['sales_cycle_months']) + int(economics.get('collection_lag_months', 0))
            runway_months = None
            if 'cash_on_hand' in economics and 'monthly_fixed_cost' in economics:
                runway_months = (economics['cash_on_hand'] / max(economics['monthly_fixed_cost'], 0.01)
                                 if economics['monthly_fixed_cost'] else float('inf'))
            sales_cycle_flag = {'pre_revenue_months': pre_rev,
                                'runway_months': runway_months,
                                'pre_revenue_runway_ok': (None if runway_months is None
                                                          else runway_months > pre_rev)}
        else:
            sales_cycle_flag = None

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
    elif not payer_is_decision_maker:
        action, reason = 'clarify', 'The interviewee is not the budget owner; payment evidence needs the payer'
    elif feasibility['blockers']:
        action, reason = 'clarify', 'Resolve reported operating prohibitions before proposing a business experiment'
    elif unit is None:
        action, reason = 'measure_unit_economics', 'Currency, units, period and economics must be explicit'
    elif unit['verdict'] != 'healthy':
        action, reason = 'kill_or_pivot_proposal', 'Supplied economics fail the base case or stress scenarios'
    elif cashflow is not None and not cashflow['survived']:
        action, reason = 'kill_or_pivot_proposal', f"Lifetime economics healthy but cash runs out at month {cashflow['death_month']} — collection lag and timing, not the ratio, kill it"
    elif sales_cycle_flag and sales_cycle_flag['pre_revenue_runway_ok'] is False:
        action, reason = 'clarify', f"{sales_cycle_flag['pre_revenue_months']} months before first revenue but only ~{sales_cycle_flag['runway_months']:.0f} months of runway — the cycle is longer than the cash"
    else:
        action = 'review_small_experiment'
        reason = ('Payment is reported, not independently verified; favourable assumptions justify only a bounded test'
                  if payer_tier in ('prepaid', 'paid') else
                  'Stated willingness only — the bounded test must convert statement into a deposit, LOI or paid order')
    return dict(gate_version='business-v1', venture=venture, session_id=session['id'] if session else None,
                pain_gate=pain, operating_constraints=feasibility, unit_economics=unit, cashflow=cashflow,
                action=action, reason=reason,
                checks=dict(active=bool(active), confirmed_interview=bool(consent),
                            pain_complete=bool(pain['pass']), positive_stated_wtp=positive_wtp,
                            payer_evidence_tier=payer_tier,
                            payer_evidence_basis='interview_report',
                            paid_demand_reported=payer_tier in ('prepaid', 'paid'),
                            paid_demand_observed=False,
                            payer_is_decision_maker=payer_is_decision_maker,
                            sales_cycle=sales_cycle_flag,
                            measured_demand=False),
                build_authorized=False, new_spending=0,
                note='Reported claims, scoring, assumed economics and simulation never authorize building or prove customer value.')
