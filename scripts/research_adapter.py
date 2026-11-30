"""Research adapter CLI: fetch public pages into ledger evidence.

  fetch        one URL -> snapshot hash + extracted text -> evidence event
  houzz-scan   listing URL(s) -> profile stats -> flag profiles with
               negative reviews -> ONE aggregate evidence event

Same workspace discipline as venture_cycle.py: append-only JSONL,
typed fields, no external side effects beyond read-only fetches under
an explicit domain allowlist.

  PYTHONPATH=. python scripts/research_adapter.py --dir data/ventures \
    fetch --venture review-gap --url https://example.com/page \
    --domain example.com --claim "..." --observed-at 2026-11-11 \
    --known-at 2026-11-11
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _ws(args):
    from aean.memory import VentureWorkspace
    from ops.ledger_read import workspace_for
    os.makedirs(args.dir, exist_ok=True)
    return VentureWorkspace(workspace_for(args.dir, args.venture),
                            venture_id=args.venture)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default="ventures")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch")
    p.add_argument("--venture", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--domain", action="append", required=True,
                   help="allowlisted domain; repeat for more")
    p.add_argument("--claim", required=True)
    p.add_argument("--observed-at", required=True)
    p.add_argument("--known-at", required=True)
    p.add_argument("--basis", default="reported_by_source")

    p = sub.add_parser("houzz-scan")
    p.add_argument("--venture", required=True)
    p.add_argument("--listing", action="append", required=True,
                   help="Houzz listing page URL; repeat for more pages")
    p.add_argument("--observed-at", required=True)
    p.add_argument("--known-at", required=True)
    p.add_argument("--max-profiles", type=int, default=40)

    args = ap.parse_args(argv)

    from ops.web_intake import (fetch_snapshot, evidence_from_snapshot,
                                houzz_profile_urls, houzz_profile_stats)

    if args.cmd == "fetch":
        snap = fetch_snapshot(args.url, tuple(args.domain))
        ev = evidence_from_snapshot(_ws(args), snap, args.claim,
                                    args.observed_at, args.known_at,
                                    basis=args.basis)
        print(json.dumps({"id": ev["id"], "kind": ev["kind"],
                          "final_url": snap["final_url"],
                          "body_sha256": snap["body_sha256"][:16]},
                         indent=2))
        return 0

    if args.cmd == "houzz-scan":
        # profile links live in anchor hrefs, which extract_page strips —
        # work on raw HTML via the client directly.
        from ops.public_web import PublicWebClient, WebPolicy
        domains = ("www.houzz.com", "houzz.com")
        client = PublicWebClient(WebPolicy(allowed_domains=domains,
                                           max_bytes=1_500_000,
                                           timeout=30., max_seconds=300.,
                                           max_requests=100))
        seen, profiles = set(), []
        for listing in args.listing:
            html = client.get(listing).body.decode("utf-8", "replace")
            for u in houzz_profile_urls(html):
                if u not in seen:
                    seen.add(u)
                    profiles.append(u)
        stats = []
        for u in profiles[:args.max_profiles]:
            try:
                html = client.get(u).body.decode("utf-8", "replace")
                stats.append(houzz_profile_stats(html, u))
            except Exception as e:  # noqa: BLE001 - record, continue
                stats.append({"profile_url": u, "error": str(e)})
        flagged = [s for s in stats if s.get("has_negative_reviews")]
        ev = evidence_from_snapshot(
            _ws(args),
            {"requested_url": ",".join(args.listing),
             "final_url": ",".join(args.listing), "http_status": 200,
             "body_sha256": "", "title": "houzz listing scan",
             "retrieved_at": ""}, 
            claim=(f"Houzz scan: {len(stats)} profiles fetched, "
                   f"{len(flagged)} flagged as likely having "
                   f"negative reviews (rating<4.9, reviews>=3)"),
            observed_at=args.observed_at, known_at=args.known_at,
            basis="inferred",
            extra_fields={
                "profiles_scanned": len(stats),
                "profiles_flagged": len(flagged),
                "flagged_profiles": "; ".join(
                    f"{s.get('name')}|{s['rating']}|{s['review_count']}|"
                    f"{s['profile_url']}" for s in flagged)[:1900],
                "scan_listings": "; ".join(args.listing)[:500]})
        print(json.dumps({"evidence_id": ev["id"], "scanned": len(stats),
                          "flagged": flagged}, indent=2))
        return 0


if __name__ == "__main__":
    sys.exit(main())
