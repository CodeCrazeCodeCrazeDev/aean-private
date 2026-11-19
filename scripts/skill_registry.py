"""AEAN operator CLI for skill-contract-v1.

View and maintain the versioned skill catalog. Mutations are
operator-side declarations only — a promoted skill still authorizes
nothing; tool execution stays behind the kernel.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.skill_registry import SkillRegistry, STATES

DEFAULT_STORE = os.path.join("data", "skills", "skills.json")


def _load(path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if not os.path.exists(path):
        return SkillRegistry(path)
    return SkillRegistry.load(path)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", default=DEFAULT_STORE)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")
    g = sub.add_parser("show"); g.add_argument("skill_id")
    g.add_argument("--version", type=int)
    r = sub.add_parser("register")
    r.add_argument("spec_json",
                   help="path to a skill-contract-v1 spec JSON file")
    t = sub.add_parser("transition")
    t.add_argument("skill_id"); t.add_argument("to_state",
                   choices=STATES)
    t.add_argument("--version", type=int)
    t.add_argument("--note", default="")
    rv = sub.add_parser("revoke")
    rv.add_argument("skill_id"); rv.add_argument("--version", type=int)
    rv.add_argument("--note", default="")
    u = sub.add_parser("usable"); u.add_argument("skill_id")
    u.add_argument("--version", type=int)
    a = sub.add_parser("active"); a.add_argument("skill_id")

    args = p.parse_args(argv)
    reg = _load(args.store)
    if args.cmd == "list":
        for e in reg.list():
            print(f"{e['skill_id']}@v{e['version']}  {e['state']}  "
                  f"{e['domain']}")
        if reg.load_report:
            print(f"load_report: {reg.load_report}")
        return 0
    if args.cmd == "register":
        spec = json.loads(open(args.spec_json,
                               encoding="utf-8").read())
        out = reg.register(spec)
    elif args.cmd == "transition":
        out = reg.transition(args.skill_id, args.to_state,
                             args.version, note=args.note)
    elif args.cmd == "revoke":
        out = reg.revoke(args.skill_id, args.version,
                         note=args.note)
    elif args.cmd == "usable":
        out = reg.usable(args.skill_id, args.version)
    elif args.cmd == "active":
        out = reg.active(args.skill_id)
        if out is None:
            print("no usable version")
            return 1
    else:  # show
        out = reg.get(args.skill_id, args.version)
        if out is None:
            return 1
    print(json.dumps(out, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
