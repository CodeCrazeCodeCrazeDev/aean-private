"""AEAN operator CLI for review-queue-v1.

Prints the catalog-side "needs a decision" queue aggregated from the
marketplace registries. Read-only — lists pending states, mutates and
authorizes nothing.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.claim_graph import ClaimStore
from ops.disputes import DisputeRegistry
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.quotes import QuoteRegistry
from ops.review_queue import review_queue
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
    mo = (ManualOutcomeStore.load(j("manual_outcomes.json"),
                                  work_orders=wos)
          if os.path.exists(j("manual_outcomes.json")) else None)
    disp = (DisputeRegistry.load(j("disputes.json"), work_orders=wos)
            if os.path.exists(j("disputes.json")) else None)
    return pkgs, quotes, wos, disp, mo


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--marketplace", default="data/marketplace",
                   help="catalog dir (absent files = unbound stores)")
    p.add_argument("--format", choices=("json", "markdown"),
                   default="markdown")
    p.add_argument("--queue", default=None,
                   help="show only this queue name")
    args = p.parse_args(argv)
    rep = review_queue(*_load(args.marketplace))
    if args.queue:
        rep["items"] = [i for i in rep["items"]
                        if i["queue"] == args.queue]
        rep["counts"] = {args.queue: len(rep["items"])} \
            if rep["items"] else {}
        rep["total"] = len(rep["items"])
    if args.format == "json":
        print(json.dumps(rep, indent=2, sort_keys=True, default=str))
        return 0
    lines = ["# Review queue (pending operator decisions)", ""]
    if rep["items"]:
        for i, it in enumerate(rep["items"], 1):
            lines.append(f"{i}. **{it['queue']}** `{it['id']}` — "
                         f"{it['detail']}")
    else:
        lines.append("Queue empty — nothing awaiting operator review.")
    lines += ["", f"total={rep['total']} counts={rep['counts']} "
              f"sources={rep['sources']} mutates=false "
              "authorizes=false"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
