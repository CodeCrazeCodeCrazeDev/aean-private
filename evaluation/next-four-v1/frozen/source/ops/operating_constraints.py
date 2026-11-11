"""Small explicit feasibility contract; prose can block, never grant authority."""
import math
import re
import time


def validate_constraints(values):
    required = {'available_minutes','delivery_capacity','qualified_leads','contact_allowed','source','observed_at'}
    if not isinstance(values,dict) or set(values) != required:
        raise ValueError('provide time, delivery capacity, lead/contact status, source and observation time')
    for key in ('available_minutes','delivery_capacity','observed_at'):
        v = values[key]
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v < 0:
            raise ValueError(key+' must be a finite nonnegative number')
    if values['observed_at'] > time.time() or values['observed_at'] < time.time()-7*86400:
        raise ValueError('operating constraints must be dated within seven days')
    if any(type(values[k]) is not bool for k in ('qualified_leads','contact_allowed')):
        raise ValueError('lead and contact status must be explicit booleans')
    if not isinstance(values['source'],str) or not values['source'].strip():
        raise ValueError('a source is required')
    return dict(values)


def operating_gate(interview, declared=None):
    """Recognize explicit prohibitions; arbitrary prose remains unparsed/unknown."""
    raw = ' '.join(str(v.get('raw','')) for v in interview.values() if isinstance(v,dict)).lower()
    blocked = []
    patterns = {
        'no_delivery_capacity': r'\b(?:zero|no) capacity\b|every appointment slot is full',
        'no_available_time': r'\b(?:zero|no) (?:minutes|time)\b',
        'unqualified_leads': r'\ball\b.{0,60}\b(?:calls|callers)\b.{0,30}\bspam\b',
        'contact_prohibited': r"\b(?:do not|don't) call\b",
    }
    for label, pattern in patterns.items():
        if re.search(pattern,raw): blocked.append(label)
    unknown = declared is None
    if declared is not None:
        try: validate_constraints(declared)
        except ValueError: blocked.append('stale_or_invalid_constraints')
        else:
            if declared['available_minutes'] <= 0: blocked.append('no_available_time')
            if declared['delivery_capacity'] <= 0: blocked.append('no_delivery_capacity')
            if not declared['qualified_leads']: blocked.append('unqualified_leads')
            if not declared['contact_allowed']: blocked.append('contact_prohibited')
    return dict(eligible=not blocked and not unknown, blockers=sorted(set(blocked)),
                unknown=unknown, basis='dated operator reports; not independently verified',
                language_coverage='narrow explicit prohibitions only; silence is not feasibility evidence')
