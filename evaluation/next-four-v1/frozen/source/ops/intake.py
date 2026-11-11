"""Conservative customer answer parsing; ambiguity stays explicit."""
import re
import math

NUMBER = r'[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*[kK]\b)?'
NUM = re.compile(r'(?<![\w.,])' + NUMBER + r'(?![\d,]|\.\d)')
WORDS = {'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4,
         'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9,
         'ten': 10, 'eleven': 11, 'twelve': 12, 'dozen': 12}


def normalized(text):
    return text.lower().replace('’', "'").strip()


def consent_command(text):
    s = normalized(text)
    purge = re.search(r"(?:do not|don't)\s+(?:keep|store|retain)|delete\s+(?:(?:all|my|these|the|this)\s+)*(?:answers?|data|records?|it)|remove my data|forget me|withdraw.*consent|(?:do not|don't) consent", s)
    stop = re.search(r"^(?:please\s+)?stop[.!\s]*$|\bstop\s+(?:(?:this|the)\s+)?(?:interview|questioning|asking|spamming)\b|\bend\s+(?:(?:this|the)\s+)?interview\b|\bstop now\b", s)
    return 'delete' if purge else 'stop' if stop else None


def extract_numbers(text):
    values = []
    for match in NUM.finditer(text):
        token = match.group().replace(',', '').replace(' ', '')
        values.append(float(token[:-1]) * 1000 if token.lower().endswith('k') else float(token))
    return values


def scale01(nums, lo, hi):
    return round(min(1., max(0., (nums[0] - lo) / (hi - lo))), 3) if nums else 0.


def parse_answer(key, text, default_currency='USD', previous=None):
    s = normalized(text)
    out = dict(status='answered', value=None, currency=None, period=None,
               unit=None, epistemic='reported', raw=text)
    if not s:
        return dict(out, status='missing')
    if re.search(r"^(?:skip\b|pass\b|no comment\b|(?:i(?:'d| would)? )?rather not\b|none of your\b)", s):
        return dict(out, status='refused')
    if key not in ('frequency', 'cost', 'wtp'):
        return out
    # A correction replaces the complete quantity, not only its number.
    # Keep the original utterance for audit; inherit only explicitly parsed context.
    corrections = list(re.finditer(r'\b(?:actually\b|correct(?:ion)?\s*:)', text, re.I))
    if corrections:
        marker = corrections[-1]
        before, after = text[:marker.start()], text[marker.end():].strip()
        context = parse_answer(key, before, default_currency, previous) if before.strip() else previous
        revised = parse_answer(key, after, default_currency, context)
        revised.update(raw=text, corrected_text=after, replaces_raw=before or (previous or {}).get('raw'))
        return revised
    if re.search(r"\b(?:don't know|do not know|unknown|unsure|not sure|can't say)\b", s):
        return dict(out, status='missing', reason='quantity explicitly unknown', extraction_confidence='low')
    numeric_tokens = re.findall(r'(?<![\w.])[-+]?\d[\d,.]*', s)
    if any(not re.fullmatch(NUMBER,token.rstrip('.')) for token in numeric_tokens):
        return dict(out, status='invalid', reason='use unambiguous thousands grouping, e.g. KES 1,200')
    zero = (re.fullmatch(r'(?:zero|nothing)[.!]?', s) or
            (key == 'wtp' and re.search(r'\b(?:pay|budget(?: is)?)\s+(?:zero|nothing)\b',s)) or
            (key == 'wtp' and re.search(r"\b(?:(?:will|would|do|can) not pay|won't pay|wouldn't pay|don't pay|can't pay|not paying|not willing to pay|(?:do not|don't) want to pay)\b", s)) or
            (key == 'frequency' and re.search(r'\b(?:never miss|no missed calls)\b', s)))
    # A number immediately attached to the requested quantity beats unrelated counts.
    candidates = extract_numbers(text)
    if key == 'frequency':
        words = re.compile(r'\b(' + '|'.join(WORDS) + r')\b')
        numeric_text = words.sub(lambda m: str(WORDS[m.group()]), s)
        calls = re.findall(r'(' + NUMBER + r')\s+(?:(?:missed|customer|new)\s+)*calls?\b', numeric_text)
        candidates = [extract_numbers(n)[0] for n in calls] if calls else extract_numbers(numeric_text)
        periods = {p for p in ('day','week','month','year') if re.search(r'(?:per|a|each|every|/)\s*'+p+r'\b',s)}
        periods.update(p for word,p in (('daily','day'),('weekly','week'),('monthly','month'),('annually','year'),('yearly','year')) if re.search(r'\b'+word+r'\b',s))
        if len(periods)>1:
            return dict(out, status='ambiguous', reason='multiple periods; state the intended period')
        if 'daily' in s or re.search(r'(?:per|a|each|every|/)\s*day\b', s): period = 'day'
        elif 'weekly' in s or re.search(r'(?:per|a|each|every|/)\s*week\b', s): period = 'week'
        elif 'monthly' in s or re.search(r'(?:per|a|each|every|/)\s*month\b', s): period = 'month'
        elif periods == {'year'}: period = 'year'
        else: period = (previous or {}).get('period')
        out.update(period=period, unit='missed_calls')
    else:
        codes = set()
        for pattern, currency in ((r'\b(?:kes|kshs?)\b','KES'), (r'\b(?:usd|dollars?|bucks)\b|\$','USD'),
                                  (r'\beur\b|€','EUR'), (r'\bgbp\b|£','GBP')):
            if re.search(pattern,s): codes.add(currency)
        if len(codes) > 1:
            return dict(out, status='ambiguous', reason='multiple currencies; state one amount and currency')
        currency = next(iter(codes)) if codes else (previous or {}).get('currency') or default_currency
        out.update(currency=currency, currency_source='stated' if codes else 'context',
                   period=((previous or {}).get('period') or 'month') if key == 'wtp' else None,
                   unit='monthly_budget' if key == 'wtp' else 'contribution_per_lost_booking')
        if key == 'wtp':
            periods = {p for p in ('day','week','month','year') if re.search(r'(?:per|a|each|every|/)\s*'+p+r'\b',s)}
            periods.update(p for word,p in (('daily','day'),('weekly','week'),('monthly','month'),('annually','year'),('yearly','year')) if re.search(r'\b'+word+r'\b',s))
            if len(periods)>1:
                return dict(out, status='ambiguous', reason='multiple periods; state the intended period')
            if periods: out['period']=next(iter(periods))
            if re.search(r'(?:per|a|each|/)\s*year\b|annually|yearly',s): out['period']='year'
            elif re.search(r'(?:per|a|each|/)\s*week\b|weekly',s): out['period']='week'
            out['unit'] = {'day':'daily_budget','week':'weekly_budget','month':'monthly_budget','year':'annual_budget'}[out['period']]
        elif re.search(r'(?:per|a|each|/)\s*(?:week|month|day)\b',s):
            return dict(out, status='ambiguous', reason='total period loss is not contribution per lost booking')
    if zero:
        return dict(out, value=0., status='zero')
    if not candidates:
        return dict(out, status='missing', reason='no numeric quantity stated')
    if len(set(candidates)) != 1:
        return dict(out, status='ambiguous', reason='multiple amounts; state the intended quantity')
    value = candidates[0]
    if not math.isfinite(value) or value < 0:
        return dict(out, status='invalid', reason='quantity cannot be negative')
    if key == 'frequency' and out['period'] is None:
        return dict(out, status='ambiguous', reason='state calls per day, week or month')
    if key != 'frequency' and out['currency'] is None:
        return dict(out, status='ambiguous', reason='state currency')
    return dict(out, value=value, status='zero' if value == 0 else 'answered')


def weekly_frequency(field):
    if field.get('value') is None: return None
    if field['value'] == 0: return 0.
    factor = {'day':7., 'week':1., 'month':12./52., 'year':1./52.}.get(field.get('period'))
    return field['value'] * factor if factor is not None else None


def monthly_amount(field):
    """Calendar-average conversion: 365 days, 52 weeks, 12 months/year."""
    if field.get('value') is None: return None
    if field['value'] == 0: return 0.
    factor = {'day':365./12., 'month':1., 'year':1./12., 'week':52./12.}.get(field.get('period'))
    return field['value'] * factor if factor is not None else None
