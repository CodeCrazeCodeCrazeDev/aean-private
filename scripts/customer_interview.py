"""Local customer discovery CLI with consent, review and persistent sessions."""
import argparse
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from ops.customer import QUESTIONS, run_interview, session_summary, delete_session
from ops.intake import extract_numbers, scale01
from ops.kernel import Operator

PERSONAS = {
    "eager": {
        "who": "I'm Dave, I run a 3-truck HVAC outfit in Denver",
        "frequency": "Honestly, maybe 15 calls a week go to "
                     "voicemail when we're on roofs",
        "cost": "I'd guess each missed job is worth $400-$600 "
                "bucks",
        "current": "Voicemail, then I call back at lunch if I "
                   "remember",
        "inadequacy": "By the time I call back they've already "
                      "booked someone else",
        "wtp": "If it actually booked jobs? I'd pay $200 a month, "
               "easy",
        "objection": "Robo-answering pisses people off — customers "
                     "can tell",
    },
    "skeptical": {
        "who": "Solo plumber, 20 years. Been burned by software "
               "before",
        "frequency": "I don't know, a few? I don't count",
        "cost": "Probably not much. People leave messages",
        "current": "My wife answers when she's free",
        "inadequacy": "She's not always free. Whatever",
        "wtp": "Zero. I'm not paying for another app",
        "objection": "I don't trust it and I don't need it",
    },
    "hostile": {
        "who": "Why are you calling me?",
        "frequency": "none of your business",
        "cost": "skip",
        "current": "I'd rather not say",
        "inadequacy": "pass",
        "wtp": "don't know",
        "objection": "Stop spamming tradespeople",
    },
    "contradictory": {
        "who": "Electrician, 8 employees",
        "frequency": "We basically never miss calls, honestly",
        "cost": "Maybe $500 a week in lost work",
        "current": "Office manager answers everything",
        "inadequacy": "She's great, no complaints",
        "wtp": "I'd pay $300/month for sure",
        "objection": "Nothing, sounds great actually",
    },
}



def _file_answers(path: str):
    """Poll an answers file for the next appended line. Lets an
    external driver feed answers without a real tty."""
    seen = [0]
    def get(key, q):
        while True:
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    lines = [l.rstrip("\n") for l in f]
                if len(lines) > seen[0]:
                    ans = lines[seen[0]]
                    seen[0] += 1
                    return ans
            import time as _t
            _t.sleep(1.5)
    return get



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--persona',choices=PERSONAS)
    mode.add_argument('--answers',help='file containing sequential answers, including confirmations and final review')
    mode.add_argument('--show-session',action='store_true')
    mode.add_argument('--delete-session',action='store_true')
    parser.add_argument('--db',help='local SQLite path; use the same path to reopen')
    parser.add_argument('--session',help='session ID to resume, review or delete')
    parser.add_argument('--venture',default='reply-time')
    parser.add_argument('--currency',default='USD',help='explicit default currency for unlabelled money (default USD)')
    parser.add_argument('--consented',action='store_true',help='assert the person agreed to be interviewed; required for live sessions')
    parser.add_argument('--actor',default='operator',help='tenant principal for session reads and deletion')
    args=parser.parse_args()
    if (args.show_session or args.delete_session) and not (args.db and args.session):
        parser.error('--show-session and --delete-session require --db and --session')
    op=Operator(args.db) if args.db else None
    try:
        if args.show_session or args.delete_session:
            summary=session_summary(op,args.session,principal_id=args.actor)
            owners=op.db.execute('SELECT id FROM ventures WHERE name=?',(args.venture,)).fetchall()
            if len(owners)!=1 or owners[0]['id']!=summary['session']['venture_id']:
                raise PermissionError('session belongs to another venture')
            if args.delete_session:
                delete_session(op,args.session,principal_id=args.actor)
                print('Session answers deleted. Terminal history and external copies are outside this database.')
            else:
                print(json.dumps(summary,indent=2,ensure_ascii=False))
            return
        if args.persona:
            persona=PERSONAS[args.persona]
            def answer(key,question):
                if key.endswith('_confirm') or key=='review': return 'yes'
                if key.endswith('_retry'): return 'skip'
                return persona[key]
            print('[fictional persona:',args.persona,']')
        elif args.answers:
            answer=_file_answers(args.answers)
        else:
            answer=lambda key,question: input('YOU> ')
        consent=args.consented or bool(args.persona)  # personas are fictional
        try:
            run_interview(answer,op=op,venture=args.venture,session_id=args.session,
                          default_currency=args.currency,review=True,
                          contact_consent=consent,principal_id=args.actor)
        except PermissionError as e:
            parser.exit(2,f'refused: {e}\n(pass --consented once the person has agreed)')
    finally:
        if op is not None: op.db.close()


if __name__=='__main__':
    main()
