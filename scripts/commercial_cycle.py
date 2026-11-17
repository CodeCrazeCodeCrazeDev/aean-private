"""Local, operator-reviewed commercial journal; no messages or payments sent."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from ops.commercial import CommercialCycle
from ops.kernel import Operator, PermissionDenied, VerificationError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True)
    parser.add_argument('--venture', required=True)
    parser.add_argument('--actor', default='operator',
                        help='tenant principal operating the journal')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('init', 'capabilities', 'create', 'quote', 'approve', 'record', 'review', 'report', 'close'):
        command = sub.add_parser(name)
        if name in ('create', 'quote', 'approve', 'record', 'close'):
            command.add_argument('--data', required=True, help='local JSON input; empty placeholders fail validation')
        if name in ('quote', 'approve', 'record', 'review', 'report', 'close'):
            command.add_argument('--case', required=True, type=int)
        if name in ('approve', 'record'):
            command.add_argument('--offer', required=True, type=int)
        if name == 'review':
            command.add_argument('--event', required=True, type=int)
            command.add_argument('--reviewer', required=True)
            command.add_argument('--outcome', required=True, choices=['supported','contradicted','insufficient_evidence'])
            command.add_argument('--notes', required=True)
            command.add_argument('--independent-source-review', required=True, action='store_true',
                                 help='operator attests a different reviewer actually checked the source; labels alone do not prove independence')
    args = parser.parse_args(argv)
    op = Operator(args.db)
    try:
        owners = op.db.execute('SELECT id FROM ventures WHERE name=?', (args.venture,)).fetchall()
        if len(owners) > 1 or not owners and args.command != 'init':
            raise PermissionError('initialize one unambiguous venture first')
        vid = owners[0]['id'] if owners else op.create_venture(args.venture)
        cycle = CommercialCycle(op, vid, principal_id=args.actor)
        data = json.loads(Path(args.data).read_text(encoding='utf-8-sig')) if hasattr(args, 'data') else {}
        if args.command in ('init', 'capabilities'):
            result = cycle.capability_report()
        elif args.command == 'create':
            result = {'case_id':cycle.create_case(**data)}
        elif args.command == 'quote':
            result = cycle.draft_offer(args.case, **data)
        elif args.command == 'approve':
            # Explicit operator command grants this exact offer only.
            from ops.commercial import _case, _offer
            _case(op, vid, args.case); _offer(op, args.case, args.offer)
            op.grant(vid, f'manual_offer:{args.offer}', 1, 'operator')
            result = cycle.approve_offer(args.case, args.offer, review=data)
        elif args.command == 'record':
            result = cycle.record(args.case, args.offer, **data)
        elif args.command == 'review':
            from ops.commercial import _case
            _case(op, vid, args.case, live=False)
            if not op.db.execute('SELECT 1 FROM commercial_events WHERE id=? AND case_id=?', (args.event, args.case)).fetchone():
                raise PermissionError('unknown or foreign event')
            op.register_agent(args.reviewer, 'verifier')
            cycle.review(args.case, args.event, reviewer=args.reviewer, outcome=args.outcome, notes=args.notes)
            result = {'recorded':'source review judgment; no business ability established'}
        elif args.command == 'report':
            result = cycle.report(args.case)
        else:
            result = cycle.close(args.case, **data)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (ValueError, TypeError, KeyError, PermissionError, PermissionDenied, VerificationError) as exc:
        parser.exit(2, f'refused: {exc}\n')
    finally:
        op.db.close()


if __name__ == '__main__':
    main()
