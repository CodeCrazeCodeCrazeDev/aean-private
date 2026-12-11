"""calibration-v1 — predicted-vs-realized pairs, classified by whether
any forward window existed at all.

The decision corpus counts decisions with outcomes. But a prediction
closed two minutes after it was written is not a forecast — it is a
measurement verification: the discipline of writing an expectation
before looking, which is good practice and ZERO evidence of forecasting
skill. If the machine learning-to-measure-itself counts those as
calibration evidence, it will fool itself with its own bookkeeping.

This scan pairs every proposal/result across venture ledgers and
classifies each pair:

- forward_window: result observed >= 24h after the prediction was
  written — a forward window exists (caveat: evidence feeding the
  result may still predate the prediction; the scan cannot rule that
  out, only the 24h floor is verifiable)
- same_day_verification: closed within 24h — no verifiable forward
  window; these measure process agreement, not forecasting
- unverifiable_order: timestamps missing or unparsable

Error statistics are reported per class separately and NEVER merged;
a class with no pairs reports None, never an invented number.
Read-only: no writes, no verdicts about skill at small n.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

from . import ledger_read

CONTRACT = "calibration-v1"
FORWARD_WINDOW_HOURS = 24.0


def _parse_ts(value):
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _hours(a, b):
    if a is None or b is None:
        return None
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    if b.tzinfo is None:
        b = b.replace(tzinfo=timezone.utc)
    return (b - a).total_seconds() / 3600.0


def scan(ventures_dir) -> dict:
    root = Path(ventures_dir)
    out = {"contract": CONTRACT, "available": False, "mutates": False,
           "authorizes": False, "pairs": [], "summary": {},
           "ledgers_seen": 0, "ledgers_scanned": 0,
           "untrusted_ledgers": []}
    if not root.is_dir():
        out["reason"] = "ventures dir missing"
        return out
    pairs = []
    for path in sorted(root.glob("*.jsonl")):
        try:
            view = ledger_read.load(str(path))
        except OSError as exc:
            out["ledgers_seen"] += 1
            out["untrusted_ledgers"].append({
                "venture": path.stem, "path": path.name,
                "chain_ok": False, "semantic_ok": False,
                "verification_error": f"ledger unreadable: {exc}"})
            continue
        if view.venture is None:
            continue
        out["ledgers_seen"] += 1
        if not view.ok:
            out["untrusted_ledgers"].append({
                "venture": view.venture_id or path.stem,
                "path": path.name,
                "chain_ok": view.chain["ok"],
                "semantic_ok": view.semantic_verified,
                "verification_error": view.verification_error})
            continue
        out["ledgers_scanned"] += 1
        venture = view.venture_id or path.stem
        proposals = {r.get("id"): r for r in view.events
                     if r.get("kind") == "proposal"
                     and r.get("id") is not None}
        for res in view.events:
            if res.get("kind") != "result":
                continue
            prop = proposals.get(res.get("proposal_id"))
            if prop is None:
                continue
            pred = prop.get("predicted_value")
            real = res.get("metric_value")
            pred_ts = _parse_ts(prop.get("created_at"))
            # observed_at is the honest outcome anchor, but canonical
            # ledgers store it day-granular. If that lower bound precedes
            # the timestamped proposal on the same day, the result's
            # created_at is the only usable closure timestamp.
            observed_ts = _parse_ts(res.get("observed_at"))
            created_ts = _parse_ts(res.get("created_at"))
            if observed_ts is not None and \
                    _hours(pred_ts, observed_ts) is not None and \
                    _hours(pred_ts, observed_ts) >= 0:
                res_ts = observed_ts
            else:
                res_ts = created_ts
            sep = _hours(pred_ts, res_ts)
            if sep is None:
                cls = "unverifiable_order"
            elif sep >= FORWARD_WINDOW_HOURS:
                cls = "forward_window"
            else:
                cls = "same_day_verification"
            pair = {"venture": venture, "proposal_id": res.get("proposal_id"),
                    "metric": prop.get("metric"),
                    "predicted": pred, "realized": real,
                    "proposal_created": prop.get("created_at"),
                    "result_observed_at": res.get("observed_at"),
                    "result_created_at": res.get("created_at"),
                    "separation_hours": (round(sep, 2)
                                         if sep is not None else None),
                    "classification": cls}
            if isinstance(pred, (int, float)) and not isinstance(pred, bool) \
                    and math.isfinite(pred) \
                    and isinstance(real, (int, float)) \
                    and not isinstance(real, bool) \
                    and math.isfinite(real):
                pair["signed_error"] = round(real - pred, 4)
                pair["abs_error"] = round(abs(real - pred), 4)
            pairs.append(pair)
    out["available"] = True
    out["pairs"] = pairs
    summary = {"total": len(pairs)}
    for cls in ("forward_window", "same_day_verification",
                "unverifiable_order"):
        rows = [p for p in pairs if p["classification"] == cls]
        summary[cls] = len(rows)
        errs = [p["abs_error"] for p in rows if "abs_error" in p]
        summary[f"mae_{cls}"] = (round(sum(errs) / len(errs), 4)
                                 if errs else None)
    summary["note"] = (
        "error statistics are never merged across classes; "
        "forward_window means only that a >=24h window is verifiable — "
        "evidence predating the prediction cannot be ruled out; "
        "n is far too small for any skill verdict")
    out["summary"] = summary
    return out
