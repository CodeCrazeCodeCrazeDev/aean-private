"""AEAN operator CLI for onboarding-status-v1.

Prints the per-expert lifecycle rollup derived from the marketplace
catalog (and optionally the org directory). Derived view — records
and advances nothing.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.claim_graph import ClaimStore
from ops.onboarding import onboarding_status
from ops.org_identity import OrgDirectory
from ops.package_registry import PackageRegistry


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--marketplace", default="data/marketplace",
                   help="catalog dir")
    p.add_argument("--format", choices=("json", "markdown"),
                   default="markdown")
    args = p.parse_args(argv)

    def j(name):
        return os.path.join(args.marketplace, name)
    claims = (ClaimStore.load(j("claims.json"))
              if os.path.exists(j("claims.json")) else None)
    pkgs = (PackageRegistry.load(j("packages.json"), claims=claims)
            if os.path.exists(j("packages.json")) else None)
    orgs = (OrgDirectory.load(j("orgs.json"))
            if os.path.exists(j("orgs.json")) else None)

    rep = onboarding_status(packages=pkgs, orgs=orgs)
    if args.format == "json":
        print(json.dumps(rep, indent=2, sort_keys=True, default=str))
        return 0
    lines = ["# Onboarding status (derived - records nothing)", ""]
    if rep["experts"]:
        for e in rep["experts"]:
            lines.append(
                f"- **{e['expert_id']}**: {e['packages_total']} "
                f"pkg(s), furthest={e['furthest_stage']}, "
                f"listed={e['listed']}, stale={e['stale_listed']}, "
                f"orgs={e['orgs']}, blockers={e['blockers']}")
    else:
        lines.append("No experts in catalog.")
    lines += ["", f"experts_total={rep['experts_total']} "
              f"sources={rep['sources']} mutates=false "
              "authorizes=false"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
