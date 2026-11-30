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
from ops import ledger_read  # noqa: E402

CONTRACT = "import-maps-coding-v1"


def business_key(name: str) -> str:
    return hashlib.sha256(name.strip().lower().encode()).hexdigest()[:12]


def _is_placeholder(row: dict) -> bool:
    return "example" in str(row.get("business", "")).lower()


def _untrusted(path: str, view=None, error: str | None = None) -> dict:
    chain = getattr(view, "chain", None) or {}
    return {"venture": getattr(view, "venture_id", None) or
            os.path.splitext(os.path.basename(path))[0],
            "path": path,
            "chain_ok": bool(chain.get("ok")),
            "semantic_ok": bool(getattr(view, "semantic_verified", False)),
            "verification_error":
                error or getattr(view, "verification_error", None) or
                "ledger could not be verified"}


def _existing_business_keys(events: list[dict]) -> set[str]:
    keys = set()
    for event in events:
        fields = event.get("fields")
        if not isinstance(fields, dict):
            continue
        cell = fields.get("business_key")
        if isinstance(cell, dict) and isinstance(cell.get("value"), str):
            keys.add(cell["value"])
    return keys


def _write_workspace(path: str, venture: str,
                     expected: list[dict]) -> VentureWorkspace:
    try:
        ws = VentureWorkspace(path, venture_id=venture)
    except (OSError, PermissionError, ValueError) as exc:
        raise ValueError(
            f"trusted ledger could not be reopened for import: {exc}") from exc
    if ws.events != expected:
        raise ValueError("ledger changed between verification and import")
    return ws


def import_sheet(ventures_dir, venture: str, sheet_path,
                 *, observed_at: str, known_at: str,
                 dry_run: bool = False) -> dict:
    out = {"contract": CONTRACT, "ok": False, "imported": 0,
           "skipped_existing": 0, "skipped_placeholder": 0,
           "skipped_invalid": 0, "dry_run": dry_run,
           "closes_nothing": True}
    try:
        rows = json.loads(open(str(sheet_path), encoding="utf-8").read())
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        out["error"] = f"coding sheet unreadable: {exc}"
        return out
    if not isinstance(rows, list):
        out["error"] = "coding sheet must be a list"
        return out
    if not ledger_read.VID_RE.match(venture or ""):
        out["error"] = f"invalid venture id: {venture!r}"
        return out

    ledger = os.path.join(str(ventures_dir), f"{venture}.jsonl")
    if not os.path.exists(ledger):
        out["error"] = f"venture ledger missing: {ledger}"
        return out
    try:
        view = ledger_read.load(ledger)
    except (OSError, UnicodeError) as exc:
        out["error"] = "venture ledger untrusted"
        out["ledger"] = _untrusted(
            ledger, error=f"ledger unreadable: {exc}")
        return out
    if view.ok:
        out["ledger"] = {"venture": view.venture_id, "path": ledger,
                         "chain_ok": True, "semantic_ok": True,
                         "verification_error": None}
    else:
        out["ledger"] = _untrusted(ledger, view)
    if not view.ok:
        out["error"] = "venture ledger untrusted"
        return out
    if view.venture_id != venture:
        out["error"] = "venture ledger identity mismatch"
        out["ledger_venture"] = view.venture_id
        return out
    out["ledger"].update({"events": len(view.events)})
    existing_keys = _existing_business_keys(view.events)

    ws = None
    if not dry_run:
        try:
            ws = _write_workspace(ledger, venture, view.events)
        except ValueError as exc:
            out["error"] = str(exc)
            return out
    for row in rows:
        if not isinstance(row, dict) or _is_placeholder(row):
            key = ("skipped_invalid" if not isinstance(row, dict)
                   else "skipped_placeholder")
            out[key] += 1
            continue
        business = row.get("business")
        coded = row.get("negatives_coded")
        unanswered = row.get("unanswered")
        url = row.get("profile_url")
        if (not isinstance(business, str) or not business.strip()
                or type(coded) is not int or type(unanswered) is not int
                or coded < 0 or unanswered < 0 or unanswered > coded
                or not isinstance(url, str) or not url.strip()):
            out["skipped_invalid"] += 1
            continue
        key = business_key(business)
        if key in existing_keys:
            out["skipped_existing"] += 1
            continue
        if dry_run:
            out["imported"] += 1
            existing_keys.add(key)
            continue
        def cell(value):
            return {"value": value, "basis": "observed",
                    "known_at": known_at, "source_id": url}
        try:
            ws.add_evidence(
                f"Maps coding: business key {key} — {unanswered} of "
                f"{coded} coded negative reviews unanswered",
                source_id=url, observed_at=observed_at,
                known_at=known_at, basis="observed",
                fields={"business_key": cell(key),
                        "negatives_coded": cell(coded),
                        "unanswered": cell(unanswered)})
        except (OSError, PermissionError, ValueError) as exc:
            out["error"] = f"evidence append failed: {exc}"
            return out
        out["imported"] += 1
        existing_keys.add(key)
    out["ok"] = True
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
    out = import_sheet(
        args.ventures_dir, args.venture, args.sheet,
        observed_at=args.observed_at, known_at=args.known_at,
        dry_run=args.dry_run)
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
