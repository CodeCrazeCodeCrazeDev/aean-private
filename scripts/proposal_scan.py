"""AEAN operator CLI for proposal-scan-v1.

Prints requirement-aware quote proposal cards for one customer. The
requirements JSON is a package-search query plus a mandatory
`customer` field. Advisory only — files nothing.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ops.claim_graph import ClaimStore
from ops.package_registry import PackageRegistry
from ops.proposal_scan import requirement_scan
from ops.quotes import QuoteRegistry
from ops.work_orders import WorkOrderRegistry


def _load(mdir: str):
    def j(name):
        return os.path.join(mdir, name)
    claims = (ClaimStore.load(j("claims.json"))
              if os.path.exists(j("claims.json")) else None)
    pkgs = (PackageRegistry.load(j("packages.json"), claims=claims)
            if os.path.exists(j("packages.json")) else None)
    wos = (WorkOrderRegistry.load(j("work_orders.json"), packages=pkgs)
           if os.path.exists(j("work_orders.json")) else None)
    quotes = (QuoteRegistry.load(j("quotes.json"), packages=pkgs,
                                 work_orders=wos)
              if os.path.exists(j("quotes.json")) else None)
    return pkgs, quotes


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--marketplace", default="data/marketplace",
                   help="catalog dir")
    p.add_argument("--requirements", required=True,
                   help="JSON file: search query + 'customer'")
    p.add_argument("--format", choices=("json", "markdown"),
                   default="markdown")
    args = p.parse_args(argv)
    reqs = json.loads(Path(args.requirements)
                      .read_text(encoding="utf-8"))
    rep = requirement_scan(*_load(args.marketplace), reqs)
    if args.format == "json":
        print(json.dumps(rep, indent=2, sort_keys=True, default=str))
        return 0
    lines = [f"# Proposal scan: {rep['customer']}", "",
             f"- Requirements: `{json.dumps(rep['requirements'], sort_keys=True)}`",
             f"- Proposed: {rep['counts']['proposed']} of "
             f"{rep['counts']['eligible']} eligible / "
             f"{rep['counts']['listed_evaluated']} listed "
             f"(skipped live quotes: "
             f"{rep['counts']['skipped_live_quote']})",
             f"- Top tie: {rep['top_tie']}", ""]
    if rep["cards"]:
        for i, c in enumerate(rep["cards"], 1):
            lines.append(f"{i}. `{c['package_id']}` v"
                         f"{c['package_version']} - {c['detail']}")
    else:
        lines.append("No proposals — nothing eligible or already "
                     "live.")
    if rep["excluded"]:
        lines += ["", "## Excluded"]
        for e in rep["excluded"]:
            lines.append(f"- {e['package_id']} v{e['version']}: "
                         + ", ".join(e["reasons"]))
    lines += ["", "files_nothing=true authorizes=false"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
