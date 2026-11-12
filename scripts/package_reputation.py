"""AEAN operator CLI for package-reputation-v1.

Prints receipt-derived per-package counters (work orders, outcomes,
complaints, disputes, reopens). A counter, never a score — read-only,
no external actions.
"""

from __future__ import annotations

import argparse
import json
import os

from ops.claim_graph import ClaimStore
from ops.disputes import DisputeRegistry
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.package_reputation import reputation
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
    mo = (ManualOutcomeStore.load(j("manual_outcomes.json"),
                                  work_orders=wos)
          if os.path.exists(j("manual_outcomes.json")) else None)
    disp = (DisputeRegistry.load(j("disputes.json"), work_orders=wos)
            if os.path.exists(j("disputes.json")) else None)
    return pkgs, wos, mo, disp


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--marketplace", default="data/marketplace",
                   help="catalog dir (absent files = unmeasured)")
    p.add_argument("--format", choices=("json", "markdown"),
                   default="markdown")
    args = p.parse_args(argv)
    rep = reputation(*_load(args.marketplace))
    if args.format == "json":
        print(json.dumps(rep, indent=2, sort_keys=True, default=str))
        return 0
    lines = ["# Package reputation (receipt counters - not a score)", ""]
    for pid, s in rep["packages"].items():
        lines.append(f"## {pid} ({s.get('catalog_state', 'no catalog')})")
        lines.append(f"- work orders: {s['work_orders_total']} "
                     f"{s['work_order_states'] or ''}")
        lines.append(f"- outcomes: {s['outcomes_total']} "
                     f"(verified_observed: "
                     f"{s['verified_observed_outcomes']}, "
                     f"complaints: {s['complaints_total']}, "
                     f"owner_minutes: {s['owner_minutes_total']})")
        lines.append(f"- reopens: {s['reopens_total']}  disputes: "
                     f"open={s['disputes_open']} "
                     f"resolved={s['disputes_resolved']} "
                     f"{s['dispute_resolutions'] or ''}")
        lines.append("")
    lines.append(f"basis={rep['basis']} calibrated={rep['calibrated']}"
                 f" is_score={rep['is_score']} "
                 f"unmapped={rep['unmapped_records']}")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
