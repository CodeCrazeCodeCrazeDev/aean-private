"""AEAN operator CLI for package-search-v1.

Read-only advisory search over the Outcome Package catalog. Prints a
ranked candidate list with every gate decision and score component;
never quotes, purchases, contacts or provisions anything.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ops.claim_graph import ClaimStore
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.package_search import search


def _load_catalog(args):
    claims = None
    if args.claims and os.path.exists(args.claims):
        claims = ClaimStore.load(args.claims)
    return PackageRegistry.load(args.catalog, claims=claims)


def _outcome_counts(path: str | None) -> dict | None:
    """Complete verified_observed counts per package, or None when no
    outcome store is supplied (reported as 'unmeasured', not zero)."""
    if not path or not os.path.exists(path):
        return None
    store = ManualOutcomeStore.load(path)
    counts: dict[str, int] = {}
    for rec in store.list(kind="outcome"):
        outcome = rec.get("outcome") or {}
        if outcome.get("verification_status") == "verified_observed":
            pid = outcome.get("package_id")
            if pid:
                counts[pid] = counts.get(pid, 0) + 1
    return counts


def _markdown(rep: dict) -> str:
    lines = ["# Package search", "",
             f"- Contract: `{rep['contract']}`",
             f"- Query: `{json.dumps(rep['query'], sort_keys=True)}`",
             f"- Eligible: {rep['counts']['eligible']} / "
             f"{rep['counts']['listed_versions_evaluated']} listed, "
             f"excluded: {rep['counts']['excluded']}",
             f"- Top tie: {rep['top_tie']}",
             "- Advisory only — purchase_authorized: false, "
             "purchase_or_provisioning_executed: false", ""]
    if rep["candidates"]:
        lines += ["| # | Package | Score | Context | Metric | "
                  "Verified outcomes | Price | Permissions |",
                  "|---:|---|---:|---:|---:|---:|---|---|"]
        for i, c in enumerate(rep["candidates"], 1):
            comp = c["components"]
            ctx = comp["context_match"]
            met = comp["metric_match"]
            outc = c["verified_observed_outcomes"]
            lines.append(
                f"| {i} | {c['package_id']} v{c['version']} | "
                f"{c['score']} | "
                f"{'-' if ctx is None else round(ctx, 3)} | "
                f"{'-' if met is None else met} | {outc} | "
                f"{c['price']} {c['currency']} | "
                f"{c['permission_status']} |")
    else:
        lines.append("No eligible candidates.")
    if rep["excluded"]:
        lines += ["", "## Excluded", ""]
        for e in rep["excluded"]:
            lines.append(f"- {e['package_id']} v{e['version']}: "
                         + ", ".join(e["reasons"]))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", required=True,
                   help="packages.json catalog path")
    p.add_argument("--claims", default=None,
                   help="claims.json path (absent = freshness "
                        "reported unverified)")
    p.add_argument("--query", required=True,
                   help="JSON file with the search query")
    p.add_argument("--outcomes", default=None,
                   help="manual_outcomes.json path for verified-"
                        "outcome evidence counts")
    p.add_argument("--format", choices=("json", "markdown"),
                   default="markdown")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    query = json.loads(Path(args.query).read_text(encoding="utf-8"))
    pkgs = _load_catalog(args)
    rep = search(pkgs, query,
                 outcome_counts=_outcome_counts(args.outcomes))
    print(rep if args.format == "json" else _markdown(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
