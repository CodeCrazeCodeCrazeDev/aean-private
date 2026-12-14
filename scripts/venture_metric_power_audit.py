"""venture-metric-power-audit-v1 — read-only statistical precision audit.

Scans venture metric registries and their hash-chained ledgers, then reports
whether each registered ``min_n`` can even resolve the separation between
that metric's support and weaken thresholds at the preregistered predicted
rate. The audit never closes metrics, never rewrites preregistered values,
and never treats a provisional value as a result. A ledger that fails
integrity or lifecycle validation is rendered as untrusted: its proposal
payloads are not consumed as preregistrations.

Usage:
    PYTHONPATH=. python scripts/venture_metric_power_audit.py \
        [--venture aean-beta] [--out data/venture_metric_power_audit.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ops import ledger_read, metric_power, metrics  # noqa: E402

SCHEMA = "venture-metric-power-audit-v1"


def _sha256_path(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _payload_hash(out: dict) -> str:
    payload = {k: v for k, v in out.items()
               if k not in ("generated_at_utc", "payload_sha256")}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def scan(ventures_dir: str, venture: str | None = None,
         generated_at: str | None = None) -> dict:
    root = Path(ventures_dir)
    paths = sorted(root.glob("*-metrics.json"))
    rows = []
    inputs = []
    unreadable = []
    for registry_path in paths:
        vid = registry_path.name[:-len("-metrics.json")]
        if venture and vid != venture:
            continue
        ledger_path = root / f"{vid}.jsonl"
        inputs.append({
            "venture": vid,
            "registry_path": str(registry_path),
            "registry_sha256": _sha256_path(registry_path),
            "registry_bytes": (registry_path.stat().st_size
                               if registry_path.is_file() else None),
            "ledger_path": str(ledger_path),
            "ledger_sha256": _sha256_path(ledger_path),
            "ledger_bytes": (ledger_path.stat().st_size
                             if ledger_path.is_file() else None),
        })
        try:
            specs = metrics.load_registry(str(registry_path))
        except Exception as exc:
            unreadable.append({"venture": vid,
                               "path": str(registry_path),
                               "error": f"{type(exc).__name__}: {exc}"})
            continue
        proposal_views = {}
        events = []
        ledger_ok = None
        chain_ok = None
        semantic_ok = None
        verification_error = None
        if ledger_path.is_file():
            view = ledger_read.load(str(ledger_path))
            ledger_ok = view.ok
            chain_ok = view.chain.get("ok")
            semantic_ok = view.semantic_verified
            verification_error = view.verification_error
            if view.ok:
                events = view.events
                proposal_views = {
                    p.event.get("id"): p for p in view.proposals()
                    if isinstance(p.event.get("id"), str)}
        for spec in specs:
            pid = spec.get("proposal_id")
            proposal_view = proposal_views.get(pid)
            proposal = proposal_view.event if proposal_view else {}
            if ledger_ok is False:
                screen = metric_power.assess_metric_precision(spec, None)
                screen["status"] = "not_assessable_untrusted_ledger"
                comp = {}
            else:
                screen = metric_power.assess_metric_precision(
                    spec, proposal.get("predicted_value"))
                comp = metrics.compute(events, spec) if events else {}
            width = None
            if comp.get("wilson_lo") is not None \
                    and comp.get("wilson_hi") is not None:
                width = comp["wilson_hi"] - comp["wilson_lo"]
            if proposal_view:
                proposal_state = proposal_view.state
            elif ledger_ok is False:
                proposal_state = "untrusted"
            elif ledger_ok is None:
                proposal_state = "no_ledger"
            else:
                proposal_state = "missing"
            result = proposal_view.result if proposal_view else None
            rows.append({
                "venture": vid,
                "ledger_ok": ledger_ok,
                "ledger_chain_ok": chain_ok,
                "ledger_semantic_ok": semantic_ok,
                "ledger_verification_error": verification_error,
                "proposal_state": proposal_state,
                "closed": proposal_state == "closed",
                "has_result": result is not None,
                "result_id": result.get("id") if result else None,
                "result_metric_value": (result.get("metric_value")
                                        if result else None),
                **screen,
                "current_evidence": {
                    "k": comp.get("k"),
                    "n": comp.get("n"),
                    "wilson_width": width,
                    "provisional_not_a_result": True,
                } if ledger_ok is not False else {
                    "k": None,
                    "n": None,
                    "wilson_width": None,
                    "provisional_not_a_result": True,
                    "omitted": "ledger_untrusted",
                },
            })
    counts = {}
    state_counts = {}
    for row in rows:
        counts[row.get("status")] = counts.get(row.get("status"), 0) + 1
        state = row.get("proposal_state")
        state_counts[state] = state_counts.get(state, 0) + 1
    generated = generated_at or datetime.now(timezone.utc).isoformat(
        timespec="seconds")
    out = {
        "schema": SCHEMA,
        "generated_at_utc": generated,
        "generated_at_semantics": "wall_clock_metadata_not_input_evidence",
        "payload_sha256_semantics": "sha256_of_canonical_json_excluding_generated_at_utc_and_payload_sha256",
        "ventures_dir": str(root),
        "mutates": False,
        "authorizes": False,
        "closes_nothing": True,
        "inputs": inputs,
        "rows": rows,
        "unreadable_registries": unreadable,
        "summary": {
            "total": len(rows),
            "by_status": counts,
            "by_proposal_state": state_counts,
            "closed": state_counts.get("closed", 0),
            "open_or_unclosed": sum(v for k, v in state_counts.items()
                                    if k != "closed"),
            "width_exceeds_threshold_span": counts.get(
                "width_exceeds_threshold_span", 0),
            "width_within_threshold_span": counts.get(
                "width_within_threshold_span", 0),
            "not_assessable": sum(v for k, v in counts.items()
                                  if str(k).startswith("not_assessable")),
        },
        "interpretation": metric_power.INTERPRETATION,
    }
    out["payload_sha256"] = _payload_hash(out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--venture", default=None)
    ap.add_argument("--generated-at", default=None,
                    help="optional fixed ISO timestamp for byte-replay")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    out = scan(args.ventures_dir, args.venture,
               generated_at=args.generated_at)
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if args.out:
        tmp = args.out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, args.out)
        print(f"[metric-power-audit] {args.out} rows={len(out['rows'])}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
