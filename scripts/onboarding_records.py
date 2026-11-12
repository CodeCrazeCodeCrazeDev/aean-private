"""AEAN operator CLI for onboarding-records-v1.

Record and inspect vendor/expert intake applications. Aliases only —
never names, emails or phones.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.onboarding_records import STATES, OnboardingStore

DEFAULT_STORE = os.path.join("data", "marketplace",
                             "onboarding.json")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", default=DEFAULT_STORE)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("receive")
    r.add_argument("application_id")
    r.add_argument("--alias", required=True,
                   help="applicant alias (never a name/email/phone)")
    r.add_argument("--channel", required=True)
    r.add_argument("--note", default="")
    t = sub.add_parser("transition")
    t.add_argument("application_id")
    t.add_argument("state", choices=list(STATES))
    t.add_argument("--note", default="")
    l = sub.add_parser("list"); l.add_argument("--state", default=None,
                                             choices=list(STATES))
    g = sub.add_parser("show"); g.add_argument("application_id")
    sub.add_parser("summary")

    args = p.parse_args(argv)
    s = (OnboardingStore.load(args.store)
         if os.path.exists(args.store)
         else OnboardingStore(args.store))

    if args.cmd == "receive":
        s.receive(args.application_id, args.alias, args.channel,
                  note=args.note)
        print("ok")
    elif args.cmd == "transition":
        s.transition(args.application_id, args.state,
                     note=args.note)
        print("ok")
    elif args.cmd == "list":
        for a in s.list(args.state):
            print(f"{a['application_id']}  {a['state']}  "
                  f"{a['applicant_alias']}  via {a['channel']}")
    elif args.cmd == "show":
        a = s.get(args.application_id)
        print(json.dumps(a, indent=2, sort_keys=True, default=str))
        return 0 if a else 1
    elif args.cmd == "summary":
        summ = s.summary()
        print(json.dumps(summ, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
