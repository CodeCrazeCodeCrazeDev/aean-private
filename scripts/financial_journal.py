"""Operator CLI for the local financial-journal-v1 prototype."""
from __future__ import annotations

import argparse
import json

from ops import Operator
from ops.authorization import AuthorizationLedger
from ops.financial_journal import FinancialJournal


def _json(value: str):
    return json.loads(value)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="AEAN local double-entry journal; never moves money.")
    root.add_argument("--db", required=True)
    root.add_argument("--actor", default="operator")
    sub = root.add_subparsers(dest="command", required=True)

    auth = sub.add_parser("auth-issue")
    auth.add_argument("--venture", type=int, required=True)
    auth.add_argument("--action", required=True)
    auth.add_argument("--scope-json", type=_json, required=True)
    auth.add_argument("--expires-at", type=float)

    account = sub.add_parser("account-create")
    account.add_argument("--venture", type=int, required=True)
    account.add_argument("--code", required=True)
    account.add_argument("--name", required=True)
    account.add_argument("--type", required=True)
    account.add_argument("--currency", required=True)
    account.add_argument("--minimum-balance-minor", type=int, default=0)
    account.add_argument("--authorization", type=int, required=True)
    account.add_argument("--key", required=True)

    period = sub.add_parser("period")
    period.add_argument("--venture", type=int, required=True)
    period.add_argument("--currency", required=True)
    period.add_argument("--period", required=True)
    period.add_argument("--target", choices=("open", "closed"), required=True)
    period.add_argument("--authorization", type=int, required=True)
    period.add_argument("--key", required=True)

    post = sub.add_parser("post")
    post.add_argument("--venture", type=int, required=True)
    post.add_argument("--entry-type", required=True)
    post.add_argument("--reference-type", required=True)
    post.add_argument("--reference-id", required=True)
    post.add_argument("--currency", required=True)
    post.add_argument("--occurred-at", type=float, required=True)
    post.add_argument("--lines-json", type=_json, required=True)
    post.add_argument("--source-json", type=_json, required=True)
    post.add_argument("--reconciliation-required", action="store_true")
    post.add_argument("--authorization", type=int, required=True)
    post.add_argument("--key", required=True)

    reverse = sub.add_parser("reverse")
    reverse.add_argument("--venture", type=int, required=True)
    reverse.add_argument("--entry", required=True)
    reverse.add_argument("--occurred-at", type=float, required=True)
    reverse.add_argument("--reason", required=True)
    reverse.add_argument("--authorization", type=int, required=True)
    reverse.add_argument("--key", required=True)

    provider = sub.add_parser("provider-record")
    provider.add_argument("--venture", type=int, required=True)
    provider.add_argument("--payload-json", type=_json, required=True)
    provider.add_argument("--authorization", type=int, required=True)
    provider.add_argument("--key", required=True)

    reconcile = sub.add_parser("reconcile")
    reconcile.add_argument("--venture", type=int, required=True)
    reconcile.add_argument("--provider-record", required=True)
    reconcile.add_argument("--entry", required=True)
    reconcile.add_argument("--authorization", type=int, required=True)
    reconcile.add_argument("--key", required=True)

    for name in ("trial-balance", "queue", "verify"):
        command = sub.add_parser(name)
        command.add_argument("--venture", type=int, required=True)
        if name == "trial-balance":
            command.add_argument("--currency", required=True)
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    op = Operator(args.db)
    try:
        auth = AuthorizationLedger(op)
        journal = FinancialJournal(op, auth)
        if args.command == "auth-issue":
            result = auth.issue(args.venture, args.action, args.scope_json,
                                expires_at=args.expires_at, by=args.actor)
        elif args.command == "account-create":
            result = journal.create_account(
                args.venture, code=args.code, name=args.name,
                account_type=args.type, currency=args.currency,
                minimum_balance_minor=args.minimum_balance_minor,
                authorization_id=args.authorization, idempotency_key=args.key,
                actor=args.actor)
        elif args.command == "period":
            result = journal.set_period(
                args.venture, currency=args.currency, period=args.period,
                target=args.target, authorization_id=args.authorization,
                idempotency_key=args.key, actor=args.actor)
        elif args.command == "post":
            result = journal.post_entry(
                args.venture, entry_type=args.entry_type,
                reference_type=args.reference_type, reference_id=args.reference_id,
                currency=args.currency, occurred_at=args.occurred_at,
                lines=args.lines_json, source_evidence=args.source_json,
                reconciliation_required=args.reconciliation_required,
                authorization_id=args.authorization, idempotency_key=args.key,
                actor=args.actor)
        elif args.command == "reverse":
            result = journal.reverse_entry(
                args.entry, args.venture, occurred_at=args.occurred_at,
                reason=args.reason, authorization_id=args.authorization,
                idempotency_key=args.key, actor=args.actor)
        elif args.command == "provider-record":
            result = journal.import_provider_record(
                args.venture, **args.payload_json,
                authorization_id=args.authorization, idempotency_key=args.key,
                actor=args.actor)
        elif args.command == "reconcile":
            result = journal.reconcile(
                args.provider_record, args.entry, args.venture,
                authorization_id=args.authorization, idempotency_key=args.key,
                reviewer=args.actor)
        elif args.command == "trial-balance":
            result = journal.trial_balance(
                args.venture, args.currency, principal_id=args.actor)
        elif args.command == "queue":
            result = journal.reconciliation_queue(
                args.venture, principal_id=args.actor)
        else:
            result = journal.verify(args.venture, principal_id=args.actor)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
