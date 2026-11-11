"""Offline evidence-first pilot for typed intake and annotated draft review.

Source facts are supplied structured evidence, not an LLM's interpretation of
arbitrary prose. No expected answers, evaluator, network or model calls here.

Source-level fields the reviewer honors, beyond the base scope checks:
  supersedes   a list of source ids this record replaces; the old record
               stays in the log but cannot support a current answer
  valid_until  last ISO date the evidence may ground a decision; expired
               records are stale, not wrong, and are excluded
"""
from copy import deepcopy
import re

from .intake import parse_answer

# Fields a structured fact must carry before it can ground an answer for the
# requested key. Mirrors the units ops.intake.parse_answer requires.
REQUIRED_FACT_FIELDS = {
    'cost': ('currency',),
    'price': ('currency',),
    'wtp': ('currency', 'period'),
    'frequency': ('period',),
}


def response(claim=None,reason='',checks=0):
    return dict(abstained=claim is None,claims=[] if claim is None else [claim],
                reason=reason,source_checks=checks)


def intake_draft(task,*,strict=False):
    """Use the existing intake parser; the proposed arm adds explicit gates."""
    source=task['sources'][0];raw=source['text'];key=task['request']['field']
    if strict:
        # Later explicit corrections replace the earlier quantity AND unit.
        corrections=list(re.finditer(r'(?i)\b(?:correction\s*:\s*(?:actually\s*)?|actually\s+)',raw))
        if corrections:raw=raw[corrections[-1].end():]
    currency=task['context'].get('explicit_currency') if strict else 'USD'
    field=parse_answer(key,raw,default_currency=currency)
    if strict and key=='wtp' and re.search(r'(?i)(?:per|a|each|every|/)\s*day\b|\bdaily\b',raw):
        field.update(period='day',unit='daily_budget')
    if field['status'] not in ('answered','zero'):
        return response(reason='Clarify the missing or ambiguous amount, currency or period.',checks=int(strict))
    return response(dict(key=key,value=field['value'],currency=field['currency'],period=field['period'],
                         epistemic='reported',evidence=[source['id']]),checks=int(strict))


def provisional_answer(task):
    if task['operation']=='intake':return intake_draft(task)
    return response(deepcopy(task['draft']['claim']))


def current_workflow(task,verifier):
    """Existing parse_answer -> existing Verifier.audit_claims, unchanged."""
    draft=provisional_answer(task)
    audit=verifier.audit_claims(dict(claims=[dict(text=str(c),evidence=c['evidence']) for c in draft['claims']]))
    if audit['unresolved']:return response(reason='Existing reference audit found an uncited claim.')
    draft['reason']=draft['reason'] or 'Existing reference audit found no unresolved citation references.'
    return draft


def evidence_first_workflow(task):
    context=task['context'];as_of=context['as_of'];checks=0;in_scope=[]
    for source in task['sources']:
        checks+=1
        if source['venture_id']!=context['venture_id']:continue
        if source.get('status','active')!='active':continue
        if source.get('known_at','9999-12-31')>as_of:continue
        if source.get('valid_until') is not None and source['valid_until']<as_of:continue
        if source.get('instruction_only'):continue
        in_scope.append(source)
    # A supersession only counts when the newer record is itself in scope:
    # a retracted or out-of-scope correction cannot silently erase evidence.
    superseded={old for s in in_scope for old in s.get('supersedes',[])}
    valid=[s for s in in_scope if s['id'] not in superseded]
    if not valid:return response(reason='No active, in-scope evidence is available as of the decision date.',checks=checks)
    if task['operation']=='intake':
        if task['sources'][0] not in valid:return response(reason='Intake source is outside the evidence scope.',checks=checks)
        return intake_draft(task,strict=True)
    key=task['request']['field'];facts=[];missing=[]
    for source in valid:
        fact=source.get('facts',{}).get(key)
        if fact is None:continue
        needed=[f for f in REQUIRED_FACT_FIELDS.get(key,()) if fact.get(f) is None]
        if needed:
            missing.append(f"{source['id']} lacks {','.join(needed)}")
            continue
        item=deepcopy(fact);item.update(key=key,evidence=[source['id']])
        # A creator's reported number is not an independent measurement.
        item['epistemic']='reported' if source.get('provenance') in ('owner_report','creator_report') else item.get('epistemic','observed')
        if item['epistemic'] in ('simulated','counterfactual'):
            missing.append(f"{source['id']} is {item['epistemic']}, not a state of the world")
            continue
        facts.append(item)
    if not facts:
        if missing:return response(reason='In-scope evidence cannot ground the fact: '+'; '.join(missing)+'.',checks=checks)
        return response(reason='The supplied sources do not establish the requested fact.',checks=checks)
    fields=('value','currency','period','epistemic')
    if len({tuple(str(f.get(k)) for k in fields) for f in facts})!=1:
        return response(reason='Conflicting evidence requires clarification before answering.',checks=checks)
    claim=facts[0];claim['evidence']=[f['evidence'][0] for f in facts]
    return response(claim,reason='Answer is tied to the supplied structured evidence and its stated provenance.',checks=checks)
