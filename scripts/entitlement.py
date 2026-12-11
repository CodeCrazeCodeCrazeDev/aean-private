"""AEAN operator commands for subscriptions, licenses and entitlements."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.authorization import AuthorizationLedger
from ops.entitlements import EntitlementService
from ops.kernel import Operator


def _json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _base(sub, name, help_text):
    parser = sub.add_parser(name, help=help_text)
    parser.add_argument("--db", required=True)
    parser.add_argument("--venture", required=True, type=int)
    parser.add_argument("--actor", default="operator")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = _base(sub, "auth-issue", "issue a scoped entitlement authorization")
    p.add_argument("--action", required=True, choices=(
        "granting_software_permissions", "renewing_software_permissions",
        "suspending_software_permissions", "revoking_software_permissions"))
    p.add_argument("--scope", required=True, help="JSON scope file")
    p.add_argument("--expires-at", type=float)
    p.add_argument("--note", default="")

    p = _base(sub, "create", "declare an entitlement from an authorized order")
    p.add_argument("--order", required=True)
    p.add_argument("--terms", required=True, help="JSON terms file")
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "authorize", "bind scoped operator authority")
    p.add_argument("--entitlement", required=True)
    p.add_argument("--authorization", required=True, type=int)
    p.add_argument("--idempotency-key", required=True)
    p.add_argument("--renewal-terms", help="JSON next-period file")

    p = _base(sub, "provision-start", "open receipt-waiting provisioning state")
    p.add_argument("--entitlement", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "provider-receipt", "record a verified provider receipt")
    p.add_argument("--entitlement", required=True)
    p.add_argument("--outcome", required=True,
                   choices=("granted", "suspended", "revoked", "failed"))
    p.add_argument("--provider-reference-hash", required=True)
    p.add_argument("--artifact-hash", required=True)
    p.add_argument("--observed-at", required=True, type=float)
    p.add_argument("--license-reference-hash")
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "suspend-request", "record authorized suspension request")
    p.add_argument("--entitlement", required=True)
    p.add_argument("--authorization", required=True, type=int)
    p.add_argument("--reason", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "revoke-request", "record authorized revocation request")
    p.add_argument("--entitlement", required=True)
    p.add_argument("--authorization", required=True, type=int)
    p.add_argument("--reason", required=True)
    p.add_argument("--idempotency-key", required=True)

    for name, help_text in (
            ("renewal-due", "mark a reached renewal window without renewing"),
            ("expire", "expire a reached contract period")):
        p = _base(sub, name, help_text)
        p.add_argument("--entitlement", required=True)
        p.add_argument("--idempotency-key", required=True)

    for name, help_text in (
            ("access", "evaluate current effective access"),
            ("replay", "replay the complete entitlement record"),
            ("show", "show one entitlement")):
        p = _base(sub, name, help_text)
        p.add_argument("--entitlement", required=True)
    return parser


def run(args):
    operator = Operator(args.db)
    try:
        auth = AuthorizationLedger(operator)
        service = EntitlementService(operator, auth)
        common = {"actor": args.actor}
        if args.command == "auth-issue":
            return auth.issue(
                args.venture, args.action, _json(args.scope), by=args.actor,
                expires_at=args.expires_at, note=args.note)
        if args.command == "create":
            return service.create(
                args.order, args.venture, _json(args.terms),
                idempotency_key=args.idempotency_key, **common)
        if args.command == "authorize":
            return service.authorize(
                args.entitlement, args.venture,
                authorization_id=args.authorization,
                renewal_terms=_json(args.renewal_terms)
                if args.renewal_terms else None,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "provision-start":
            return service.begin_provisioning(
                args.entitlement, args.venture,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "provider-receipt":
            return service.record_provider_receipt(
                args.entitlement, args.venture, outcome=args.outcome,
                provider_reference_hash=args.provider_reference_hash,
                artifact_hash=args.artifact_hash, observed_at=args.observed_at,
                verification_status="verified_provider_receipt",
                license_reference_hash=args.license_reference_hash,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "suspend-request":
            return service.request_suspend(
                args.entitlement, args.venture,
                authorization_id=args.authorization, reason=args.reason,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "revoke-request":
            return service.request_revoke(
                args.entitlement, args.venture,
                authorization_id=args.authorization, reason=args.reason,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "renewal-due":
            return service.mark_renewal_due(
                args.entitlement, args.venture,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "expire":
            return service.expire(
                args.entitlement, args.venture,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "access":
            return service.effective_access(
                args.entitlement, args.venture, principal_id=args.actor)
        if args.command == "replay":
            return service.replay(
                args.entitlement, args.venture, principal_id=args.actor)
        return service.get(
            args.entitlement, args.venture, principal_id=args.actor)
    finally:
        operator.db.close()


def main(argv=None) -> int:
    result = run(build_parser().parse_args(argv))
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
