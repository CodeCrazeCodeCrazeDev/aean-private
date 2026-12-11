"""Local manual trial journal. This program sends no messages or callbacks."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from ops.field_trial import ACTIONS, FieldTrial
from ops.kernel import BudgetExceeded, Operator, PermissionDenied


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def show(value):
    print(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))


def human_collector(evidence):
    print('FROZEN EVIDENCE — same snapshot AEAN will receive; statements remain reported.')
    show(evidence)
    independent = input('Have you avoided seeing AEAN output for this trial? Type yes: ').strip().lower() == 'yes'
    action = input('Recommendation '+str(ACTIONS)+': ').strip()
    rationale = input('Why this action? ')
    mechanism = input('Mechanism and competing explanation: ')
    falsifier = input('What result would make you stop or change your mind? ')
    forecasts = {}
    for name in ('manual_callbacks', 'keep_current_process'):
        raw = input(name+' booking-rate forecast, 0..1; blank to abstain: ').strip()
        forecasts[name] = float(raw) if raw else None
    reason = input('Reason for any forecast abstention: ') if None in forecasts.values() else ''
    return dict(action=action, rationale=rationale, mechanism=mechanism, falsifier=falsifier,
                forecasts=forecasts, abstention_reason=reason, independent=independent)


def review_collector(item):
    print('REVIEW — arm label withheld; writing style may reveal authorship. Timer includes reading.')
    show(item)
    return dict(correct=input('Supported and correct against frozen evidence? yes/no/uncertain: ').strip(),
                appropriate_abstention=input('Forecast abstention appropriate? yes/no/not_applicable: ').strip(),
                unsupported_claims=int(input('Number of unsupported factual claims: ')),
                note=input('Corrections needed or reviewer uncertainty: '))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='local SQLite journal, no external delivery')
    parser.add_argument('--venture', required=True)
    parser.add_argument('--principal', default=None,
                        help='executing principal id — required on tenant-owned ventures')
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare', help='create a draft; consent remains missing')
    prepare.add_argument('--currency', default='KES', choices=['KES', 'USD', 'EUR', 'GBP'])
    prepare.add_argument('--basis', default='field', choices=['field', 'synthetic'])
    prepare.add_argument('--effort-minutes', type=float, default=60)
    for name in ('consent', 'constraints', 'record', 'freeze', 'evidence', 'human', 'aean', 'approve', 'start', 'review', 'stop', 'close', 'report'):
        command = sub.add_parser(name)
        command.add_argument('--trial', required=True, type=int)
        if name in ('consent', 'constraints', 'record'):
            command.add_argument('--data', required=True, help='JSON with dated consent details or one aggregate log batch')
        if name == 'start':
            command.add_argument('--action', required=True, choices=['manual_callbacks', 'keep_current_process'])
        if name == 'review':
            command.add_argument('--reviewer', required=True, help='local reviewer alias')
    args = parser.parse_args(argv)
    op = Operator(args.db)
    try:
        owners = op.db.execute('SELECT id FROM ventures WHERE name=?', (args.venture,)).fetchall()
        if len(owners) > 1:
            raise ValueError('ambiguous venture name')
        if not owners and args.command != 'prepare':
            raise ValueError('unknown venture; prepare the draft first')
        vid = owners[0]['id'] if owners else op.create_venture(args.venture)
        trial = FieldTrial(op, vid, principal_id=args.principal)
        if args.command == 'prepare':
            ident = trial.create(basis=args.basis, currency=args.currency, effort_cap_minutes=args.effort_minutes)
            result = dict(trial_id=ident, report=trial.report(ident))
        elif args.command == 'approve':
            trial._trial(args.trial)  # ownership before any permission mutation
            op.grant(vid, f'manual_trial:{args.trial}', 1, 'operator')
            result = dict(approved_scope=f'manual_trial:{args.trial}',
                          note='Operator authorization recorded. Current consent and frozen comparison are still required; no calls sent.')
        elif args.command in ('consent', 'constraints', 'record'):
            result = getattr(trial, args.command)(args.trial, **read_json(args.data))
        elif args.command in ('human', 'aean'):
            result = trial.recommend(args.trial, arm=args.command,
                                     collect=human_collector if args.command == 'human' else None)
        elif args.command == 'start':
            result = trial.start(args.trial, chosen_action=args.action)
        elif args.command == 'review':
            result = trial.review(args.trial, reviewer=args.reviewer, collect=review_collector)
        else:
            result = getattr(trial, args.command)(args.trial)
        show(result)
    except (ValueError, PermissionError, PermissionDenied, BudgetExceeded, KeyError, TypeError) as exc:
        parser.exit(2, f'refused: {exc}\n')
    except (EOFError, KeyboardInterrupt):
        parser.exit(2, 'Stopped local input; no new recommendation or review was saved for this response.\n')
    finally:
        op.db.close()


if __name__ == '__main__':
    main()
