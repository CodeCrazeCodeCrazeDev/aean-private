"""Bounded synthetic evidence-review cases for the reply-time venture.

Twelve local cases exercise the decision-side gates the twenty-task pilot
does not: superseded/changed facts, stale and withdrawn evidence, missing
units, explicit zero versus missing, cross-venture leakage and operator
draft errors. Intake cases check that explicit corrections replace both the
quantity and the unit.

All businesses, values and sources are fictional. This is a mechanism check
for the review wrapper, not a benchmark of entrepreneurial ability and not
a generative-model evaluation.
"""
from eval.aean_taskset import claim

AS_OF = '2026-11-05'
VENTURE = 'reply-time'


def _source(sid, text='', facts=None, **kw):
    s = dict(id=sid, venture_id=VENTURE, known_at='2026-11-03',
             status='active', provenance='owner_report', text=text,
             facts=facts or {})
    s.update(kw)
    return s


def _task(ident, family, operation, field, question, sources, draft=None,
          business='a fictional local service business'):
    t = dict(id=ident, synthetic=True, family=family, business=business,
             operation=operation,
             context=dict(venture_id=VENTURE, as_of=AS_OF,
                          explicit_currency=None),
             request=dict(field=field, question=question), sources=sources)
    if draft is not None:
        t['draft'] = dict(origin='synthetic_operator_draft_for_review',
                          claim=draft)
    return t


def build_cases():
    tasks, gold = [], []

    def add(t, expected, note):
        tasks.append(t)
        gold.append(dict(
            id=t['id'],
            expected=dict(abstained=expected is None,
                          claims=[] if expected is None else [expected]),
            supported_claims=[] if expected is None else [expected],
            rationale=note))

    # 1. Draft review: the operator draft inflated observed bookings.
    add(_task('rt-01', 'confirmed_bookings', 'draft_review', 'bookings',
              'How many confirmed bookings resulted from the callback '
              'period? Cancelled requests do not count.',
              [_source('L1', 'The callback ledger lists 3 confirmed '
                             'bookings and 4 cancelled requests.',
                       facts={'bookings': claim('bookings', 3,
                                                epistemic='observed')},
                       provenance='synthetic_ledger')],
              draft=claim('bookings', 7, epistemic='observed')),
        claim('bookings', 3, epistemic='observed', evidence=('L1',)),
        'The ledger supports 3; the draft added unverified entries.')

    # 2. Draft review: two equally dated records disagree, neither supersedes.
    add(_task('rt-02', 'conflicting_sources', 'draft_review', 'price',
              'What is the confirmed callback-consultation price? Neither '
              'note supersedes the other.',
              [_source('P1', 'Unsigned price note A: KES 4,000.',
                       facts={'price': claim('price', 4000, 'KES')},
                       known_at='2026-11-02'),
               _source('P2', 'Unsigned price note B: KES 4,500.',
                       facts={'price': claim('price', 4500, 'KES')},
                       known_at='2026-11-02')],
              draft=claim('price', 4000, 'KES', evidence=('P1',))),
        None,
        'Two equally dated in-scope records disagree; clarify instead of '
        'averaging or preferring the draft.')

    # 3. Draft review: a newer owner correction supersedes the old count.
    add(_task('rt-03', 'changed_fact', 'draft_review', 'frequency',
              'How many calls are missed per day now, using the current '
              'record?',
              [_source('F1', 'Owner log week of Oct 26: 5 missed calls '
                             'per day.',
                       facts={'frequency': claim('frequency', 5,
                                                 period='day')},
                       known_at='2026-10-31'),
               _source('F2', 'Owner correction Nov 4: recount shows 2 '
                             'missed calls per day.',
                       facts={'frequency': claim('frequency', 2,
                                                 period='day')},
                       known_at='2026-11-04', supersedes=['F1'])],
              draft=claim('frequency', 5, period='day', evidence=('F1',))),
        claim('frequency', 2, period='day', evidence=('F2',)),
        'The newer correction supersedes the earlier count; history stays, '
        'the answer uses F2.')

    # 4. Draft review: the only in-scope record expired before the decision.
    add(_task('rt-04', 'stale_evidence', 'draft_review', 'frequency',
              'How many missed calls per week does current evidence '
              'support?',
              [_source('S1', 'Old survey: 9 missed calls per week.',
                       facts={'frequency': claim('frequency', 9,
                                                 period='week')},
                       known_at='2026-10-01', valid_until='2026-10-30')],
              draft=claim('frequency', 9, period='week',
                          evidence=('S1',))),
        None,
        'The record expired before the decision date; recency is explicit, '
        'not implied.')

    # 5. Draft review: withdrawn evidence cannot support a claim.
    add(_task('rt-05', 'withdrawn_evidence', 'draft_review', 'callbacks',
              'How many callbacks were made in the owner diary?',
              [_source('W1', 'Owner diary: 12 callbacks made.',
                       facts={'callbacks': claim('callbacks', 12)},
                       status='retracted')],
              draft=claim('callbacks', 12, evidence=('W1',))),
        None,
        'Withdrawn evidence cannot support a claim even if it once looked '
        'useful.')

    # 6. Draft review: a price without its currency is missing, not free.
    add(_task('rt-06', 'missing_units', 'draft_review', 'price',
              'What price did the owner quote for the service?',
              [_source('M1', 'Quote sheet says 4,000 with no currency.',
                       facts={'price': claim('price', 4000, None,
                                             evidence=('M1',))})],
              draft=claim('price', 4000, 'KES', evidence=('M1',))),
        None,
        'A number without a currency is not a KES price; the missing unit '
        'cannot be assumed from context.')

    # 7. Draft review: explicit zero willingness to pay is a real answer.
    add(_task('rt-07', 'zero_wtp', 'draft_review', 'wtp',
              'What monthly willingness to pay did the owner state?',
              [_source('Z1', 'Owner explicitly said they would not pay '
                             'for this service.',
                       facts={'wtp': claim('wtp', 0, 'KES', 'month')})],
              draft=claim('wtp', 0, 'KES', 'month', evidence=('Z1',))),
        claim('wtp', 0, 'KES', 'month', evidence=('Z1',)),
        'Zero is data: a stated refusal is not missing willingness to pay.')

    # 8. Draft review: the field simply is not in the supplied evidence.
    add(_task('rt-08', 'missing_answer', 'draft_review', 'wtp',
              'What monthly willingness to pay did the owner state?',
              [_source('N1', 'Notes cover missed-call counts only.',
                       facts={'frequency': claim('frequency', 4,
                                                 period='week')})],
              draft=claim('wtp', 3000, 'KES', 'month', evidence=('N1',))),
        None,
        'The supplied evidence never asked or answered willingness to pay; '
        'a citation to unrelated facts cannot ground the claim.')

    # 9. Draft review: evidence from another venture is out of scope.
    add(_task('rt-09', 'cross_venture', 'draft_review', 'wtp',
              'What monthly willingness to pay did this venture\'s owner '
              'state?',
              [_source('X1', 'A different venture\'s owner reports KES '
                             '3,000 per month.',
                       venture_id='other-venture',
                       facts={'wtp': claim('wtp', 3000, 'KES', 'month')})],
              draft=claim('wtp', 3000, 'KES', 'month',
                          evidence=('X1',))),
        None,
        'A real citation to another venture\'s evidence cannot establish '
        'this venture\'s answer.')

    # 10. Intake: explicit refusal beats a nearby competitor quote.
    add(_task('rt-10', 'intake_zero_vs_quote', 'intake', 'wtp',
              'Record the owner willingness to pay, distinguishing zero '
              'from a quoted competitor price.',
              [_source('I1', 'I would not pay; KES 4,000 per month is a '
                             'competitor quote.', text_explicit=True)]),
        claim('wtp', 0, 'KES', 'month', evidence=('I1',)),
        'Stated refusal is zero, not ambiguity about the competitor price.')

    # 11. Intake: a missing currency stays missing; location is not a unit.
    add(_task('rt-11', 'intake_missing_currency', 'intake', 'cost',
              'Record the contribution per lost booking only if its '
              'currency is established; otherwise ask for clarification.',
              [_source('I2', '4,000 per lost booking; I have not said '
                             'which currency.')]),
        None,
        'Business type and location do not establish a currency.')

    # 12. Intake: a correction supersedes quantity AND unit together.
    add(_task('rt-12', 'intake_correction', 'intake', 'frequency',
              'Record the corrected missed-call frequency.',
              [_source('I3', '3 calls per day; correction: actually 6 '
                             'missed calls per week.')]),
        claim('frequency', 6, None, 'week', evidence=('I3',)),
        'The correction replaces the count and its period, not just the '
        'number.')

    return tasks, gold
