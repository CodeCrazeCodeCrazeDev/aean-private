"""AEAN operator CLI for org-identity-v1.

View and maintain the org/member/venture-role directory. Mutations are
operator-side records only — this directory authorizes nothing.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.org_identity import OrgDirectory

DEFAULT_STORE = os.path.join("data", "marketplace", "orgs.json")


def _load(path):
    if not os.path.exists(path):
        return OrgDirectory(path)
    return OrgDirectory.load(path)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", default=DEFAULT_STORE)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")
    g = sub.add_parser("show"); g.add_argument("org")
    c = sub.add_parser("create")
    c.add_argument("org"); c.add_argument("--name", required=True)
    c.add_argument("--owner", required=True)
    a = sub.add_parser("add-member")
    a.add_argument("org"); a.add_argument("alias")
    a.add_argument("role", choices=["owner", "admin", "member",
                                    "viewer"])
    r = sub.add_parser("role-of")
    r.add_argument("org"); r.add_argument("alias")
    v = sub.add_parser("venture")
    v.add_argument("org"); v.add_argument("venture_id")
    v.add_argument("--detach", action="store_true")

    args = p.parse_args(argv)
    d = _load(args.store)
    if args.cmd == "list":
        for o in d.list():
            print(f"{o['org_id']}  {o['name']}  members="
                  f"{o['members']}  ventures={o['ventures']}")
        return 0
    if args.cmd == "show":
        o = d.get(args.org)
        print(json.dumps(o, indent=2, sort_keys=True,
                         default=str))
        return 0 if o else 1
    if args.cmd == "create":
        d.create_org(args.org, args.name, args.owner)
    elif args.cmd == "add-member":
        d.add_member(args.org, args.alias, args.role)
    elif args.cmd == "role-of":
        print(d.role_of(args.org, args.alias))
        return 0
    elif args.cmd == "venture":
        (d.detach_venture if args.detach
         else d.attach_venture)(args.org, args.venture_id)
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
