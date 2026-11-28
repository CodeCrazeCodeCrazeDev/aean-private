"""import-maps-coding-v1 — bridge operator desktop coding into the
venture ledger.

The google_maps_unanswered_negative_rate prediction closes on
operator-coded Google Maps reviews (preregistered stop rule: 20
businesses or n>=40 coded reviews). The operator codes into the sheet
(data/ventures/review-gap-maps-coding.json); this bridge appends one
hash-chained evidence event per coded business with full per-field
provenance. Business names never enter the committed ledger — the
sheet (which the operator controls) holds them; the ledger carries
only the sha256 business key, so the join stays auditable.

This script NEVER closes the metric and never computes the rate.
Closure is the operator's separate gated act. Idempotent: already-
imported business keys are skipped.
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from aean.memory import VentureWorkspace  # noqa: E402

CONTRACT = "import-maps-coding-v1"


def business_key(name: str) -> str:
    return hashlib.sha256(name.strip().lower().encode()).hexdigest()[:12]


def _is_placeholder(row: dict) -> bool:
    return "example" in str(row.get("business", "")).lower()


def import_sheet(ventures_dir, venture: str, sheet_path,
                 *, observed_at: str, known_at: str,
                 dry_run: bool = False) -> dict:
    rows = json.loads(open(str(sheet_path), encoding="utf-8").read())
    ledger = os.path.join(str(ventures_dir), f"{venture}.jsonl")
    out = {"contract": CONTRACT, "imported": 0, "skipped_existing": 0,
           "skipped_placeholder": 0, "skipped_invalid": 0,
           "dry_run": dry_run, "closes_nothing": True}
    existing_keys = set()
    if os.path.exists(ledger):
        for line in open(ledger, encoding="utf-8"):
            if not line.strip():
                continue
            ev = json.loads(line)
            cell = (ev.get("fields") or {}).get("business_key") or {}
            if cell.get("value"):
                existing_keys.add(cell["value"])
    ws = None if dry_run else VentureWorkspace(ledger, venture)
    for row in rows:
        if _is_placeholder(row):
            out["skipped_placeholder"] += 1
            continue
        coded = row.get("negatives_coded")
        unanswered = row.get("unanswered")
        url = row.get("profile_url") or ""
        if (not isinstance(coded, int) or not isinstance(unanswered, int)
                or coded < 0 or unanswered < 0 or unanswered > coded
                or not url):
            out["skipped_invalid"] += 1
            continue
        key = business_key(str(row.get("business", "")))
        if key in existing_keys:
            out["skipped_existing"] += 1
            continue
        out["imported"] += 1
        existing_keys.add(key)
        if dry_run:
            continue
        def cell(value):
            return {"value": value, "basis": "observed",
                    "known_at": known_at, "source_id": url}
        ws.add_evidence(
            f"Maps coding: business key {key} — {unanswered} of "
            f"{coded} coded negative reviews unanswered",
            source_id=url, observed_at=observed_at, known_at=known_at,
            basis="observed",
            fields={"business_key": cell(key),
                    "negatives_coded": cell(coded),
                    "unanswered": cell(unanswered)})
    if ws is not None:
        ws.close() if hasattr(ws, "close") else None
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--venture", default="review-gap")
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--sheet", default=os.path.join(
        "data", "ventures", "review-gap-maps-coding.json"))
    ap.add_argument("--observed-at", required=True)
    ap.add_argument("--known-at", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(import_sheet(
        args.ventures_dir, args.venture, args.sheet,
        observed_at=args.observed_at, known_at=args.known_at,
        dry_run=args.dry_run), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
