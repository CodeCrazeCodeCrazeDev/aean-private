"""Operator CLI for tenant-access-v1 local enforcement records."""
from __future__ import annotations

import argparse
import json

from ops import Operator
from ops.tenant_access import TenantAccess


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="AEAN local organization ownership and tenant guard.")
    root.add_argument("--db", required=True)
    sub = root.add_subparsers(dest="command", required=True)
    create = sub.add_parser("org-create")
    create.add_argument("--org", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--owner", required=True)
    create.add_argument("--key", required=True)
    member = sub.add_parser("member-add")
    member.add_argument("--org", required=True)
    member.add_argument("--principal", required=True)
    member.add_argument("--role", choices=("owner", "admin", "member", "viewer"),
                        required=True)
    member.add_argument("--expires-at", type=float)
    member.add_argument("--key", required=True)
    role = sub.add_parser("member-role")
    role.add_argument("--org", required=True)
    role.add_argument("--principal", required=True)
    role.add_argument("--role", choices=("owner", "admin", "member", "viewer"),
                      required=True)
    role.add_argument("--key", required=True)
    revoke = sub.add_parser("member-revoke")
    revoke.add_argument("--org", required=True)
    revoke.add_argument("--principal", required=True)
    revoke.add_argument("--key", required=True)
    policy = sub.add_parser("policy-set")
    policy.add_argument("--org", required=True)
    policy.add_argument("--action", required=True)
    policy.add_argument("--level", type=int, required=True)
    policy.add_argument("--data-class", required=True)
    policy.add_argument("--key", required=True)
    bind = sub.add_parser("venture-bind")
    bind.add_argument("--org", required=True)
    bind.add_argument("--venture", type=int, required=True)
    bind.add_argument("--key", required=True)
    bind.add_argument("--by", default="operator",
                    help="organization owner principal")
    release = sub.add_parser("venture-release")
    release.add_argument("--org", required=True)
    release.add_argument("--venture", type=int, required=True)
    release.add_argument("--key", required=True)
    release.add_argument("--by", default="operator",
                       help="organization owner principal")
    status = sub.add_parser("org-status")
    status.add_argument("--org", required=True)
    status.add_argument("--status", choices=("active", "suspended"),
                        required=True)
    status.add_argument("--key", required=True)
    mode = sub.add_parser("mode")
    mode.add_argument("--value", choices=("legacy_optional", "strict"),
                      required=True)
    decision = sub.add_parser("decision")
    decision.add_argument("--venture", type=int, required=True)
    decision.add_argument("--principal", required=True)
    decision.add_argument("--action", required=True)
    decision.add_argument("--needed", type=int, default=0)
    view = sub.add_parser("org-show")
    view.add_argument("--org", required=True)
    view.add_argument("--principal", required=True)
    sub.add_parser("verify")
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    op = Operator(args.db)
    try:
        access = TenantAccess(op)
        if args.command == "org-create":
            result = access.create_organization(
                args.org, args.name, args.owner, idempotency_key=args.key)
        elif args.command == "member-add":
            result = access.add_member(
                args.org, args.principal, args.role, expires_at=args.expires_at,
                idempotency_key=args.key)
        elif args.command == "member-role":
            result = access.change_role(
                args.org, args.principal, args.role, idempotency_key=args.key)
        elif args.command == "member-revoke":
            result = access.revoke_member(
                args.org, args.principal, idempotency_key=args.key)
        elif args.command == "policy-set":
            result = access.set_policy(
                args.org, args.action, args.level, data_class=args.data_class,
                idempotency_key=args.key)
        elif args.command == "venture-bind":
            result = access.bind_venture(
                args.org, args.venture, idempotency_key=args.key,
                by=args.by)
        elif args.command == "venture-release":
            result = access.release_venture(
                args.org, args.venture, idempotency_key=args.key,
                by=args.by)
        elif args.command == "org-status":
            result = access.set_organization_status(
                args.org, args.status, idempotency_key=args.key)
        elif args.command == "mode":
            result = access.set_enforcement_mode(args.value)
        elif args.command == "decision":
            result = access.decision(
                args.venture, args.principal, args.action, args.needed)
        elif args.command == "org-show":
            result = access.organization_view(args.org, args.principal)
        else:
            result = access.verify()
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
