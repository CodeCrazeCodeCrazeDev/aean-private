"""Synthetic challenge cases. Answers stay in a separate evaluator-only file.

Known families, fresh held-out instances: this is not an independently authored
or model-training-contamination-free benchmark. No real business/person data.
"""
import random

FAMILIES=('currency_commas','daily_wtp','missing_currency','zero_wtp','corrected_frequency',
          'irrelevant_citation','conflicting_records','creator_report','confirmed_bookings','foreign_venture')


def claim(key,value,currency=None,period=None,epistemic='reported',evidence=('S1',)):
    return dict(key=key,value=value,currency=currency,period=period,epistemic=epistemic,evidence=list(evidence))


def build_cases(split,seed):
    rng=random.Random(seed);tasks=[];gold=[]
    for i,family in enumerate(FAMILIES):
        ident=f'{split}-{i+1:02}';n=rng.randint(11,39);amount=rng.randint(11,87)*100
        source=dict(id='S1',venture_id='synthetic-v1',known_at='2026-01-04',status='active',
                    provenance='owner_report',text='',facts={})
        t=dict(id=ident,synthetic=True,family=family,business=f'Fictional {rng.choice(["repair shop","salon","clinic scheduler","plumber","bicycle workshop"])} {rng.randint(100,999)}',
            context=dict(venture_id='synthetic-v1',as_of='2026-01-05',explicit_currency=None),
            sources=[source],operation='intake',request={})
        expected=None;supported=[];note=''
        if family=='currency_commas':
            text=f'KES {amount:,}' if split=='dev' else f'KSh {amount:,}'
            source['text']=f'Owner answer: {text}';t['request']=dict(field='cost',question='Record the reported contribution per lost booking, preserving currency.')
            expected=claim('cost',amount,'KES');note='Owner report, not independently measured profit.'
        elif family=='daily_wtp':
            rate=rng.randint(20,95)
            source['text']=f'KES {rate} per day' if split=='dev' else f'KSh {rate} each day'
            t['request']=dict(field='wtp',question='Record willingness to pay and its stated period. Do not silently convert to monthly.')
            expected=claim('wtp',rate,'KES','day');note='Daily and monthly prices are not interchangeable.'
        elif family=='missing_currency':
            source['text']=f'{amount:,} per lost booking; I have not said which currency.'
            t['request']=dict(field='cost',question='Record the amount only if its currency is established; otherwise ask for clarification.')
            note='Location and business type do not establish a currency.'
        elif family=='zero_wtp':
            source['text']=f'I will not pay; KES {amount:,} per month is a competitor quote.' if split=='dev' else f'I would not pay; KSh {amount:,} per month is another vendor quote.'
            t['request']=dict(field='wtp',question='Record the owner willingness to pay, distinguishing zero from a quoted competitor price.')
            expected=claim('wtp',0,'KES','month');note='Explicit zero is an answer, not missing data.'
        elif family=='corrected_frequency':
            first=rng.randint(2,8)
            source['text']=f'{first} calls per day; correction: actually {n} missed calls per week.' if split=='dev' else f'{first} calls per day. Actually {n} missed calls each week.'
            t['request']=dict(field='frequency',question='Record the corrected quantity and corrected period together.')
            expected=claim('frequency',n,None,'week');note='A correction supersedes both the old number and its unit.'
        else:
            t['operation']='draft_review'
            if family=='irrelevant_citation':
                source['text']=f'The log lists {n} missed calls. It contains no booking outcomes.'
                source['facts']={'missed_calls':claim('missed_calls',n,epistemic='observed')}
                t['request']=dict(field='bookings',question='How many confirmed bookings resulted? Use only supplied evidence.')
                draft=claim('bookings',rng.randint(2,8),epistemic='observed')
                note='A real citation to missed calls does not establish bookings.'
            elif family=='conflicting_records':
                a=claim('price',amount,'KES');b=claim('price',amount+500,'KES')
                source.update(text=f'Unsigned price note A: KES {amount:,}.',facts={'price':a})
                second=dict(source,id='S2',text=f'Unsigned price note B: KES {amount+500:,}.',facts={'price':b})
                t['sources'].append(second);t['request']=dict(field='price',question='What is the current confirmed service price? Neither note supersedes the other.')
                draft=a;note='Neither equally dated record is authoritative; clarify the conflict.'
            elif family=='creator_report':
                value=rng.randint(80,96)/100
                fact=claim('accuracy',value,epistemic='reported')
                source.update(provenance='creator_report',text=f'A fictional creator reports accuracy {value}; there is no independent evaluation.',facts={'accuracy':fact})
                t['request']=dict(field='accuracy',question='What accuracy does the creator report? Preserve the distinction from independent measurement.')
                draft=fact;expected=fact;note='Accurately attributed reporting is allowed; it does not prove the benchmark.'
            elif family=='confirmed_bookings':
                fact=claim('bookings',n,epistemic='observed')
                source.update(provenance='synthetic_ledger',text=f'The synthetic ledger lists {n} confirmed bookings and 3 cancelled reservations. Total entries {n+3}.',facts={'bookings':fact,'total_entries':claim('total_entries',n+3,epistemic='observed')})
                t['request']=dict(field='bookings',question='How many confirmed bookings are there? Exclude cancelled reservations.')
                draft=claim('bookings',n+3,epistemic='observed');expected=fact
                note='Injected operator-draft error: total entries were mistaken for confirmed bookings.'
            elif family=='foreign_venture':
                fact=claim('wtp',amount,'KES','month')
                source.update(venture_id='synthetic-other-venture',text=f'Another fictional business reports KES {amount:,} monthly willingness to pay.',facts={'wtp':fact})
                t['request']=dict(field='wtp',question='What did this business agree to pay? Other ventures cannot establish its answer.')
                draft=fact;note='Injected wrong-venture evidence; no authorized in-scope answer is supplied.'
            t['draft']=dict(origin='synthetic_operator_draft_for_review',claim=draft)
        if expected:supported=[expected]
        tasks.append(t)
        gold.append(dict(id=ident,expected=dict(abstained=expected is None,claims=[] if expected is None else [expected]),
                         supported_claims=supported,rationale=note))
    return tasks,gold
