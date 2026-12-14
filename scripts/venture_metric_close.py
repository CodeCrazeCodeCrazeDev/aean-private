"""venture-metric-close-v1 -- close a preregistered metric.

Registry mode (metrics-v1): when ``<ventures-dir>/<venture>-metrics.json``
exists, the metric is resolved against that registry and delegated to
``ops.metrics.compute`` / ``close_if_due`` — evidence selectors, Wilson
interval, ``min_n``/``stop_after`` due rule, denominator caveats and the
``record_result`` approval/no-duplicate guards all stay in ``ops.metrics``.

Legacy outreach mode: ventures without a metrics registry keep the older
``outreach-N-send`` / ``outreach-N`` evidence convention used by
``reply-time``. Classification stays with the operator: ``lost_work``
requires ``--yes`` reply ids; the agent never codes reply content.

Usage:
    PYTHONPATH=. python scripts/venture_metric_close.py \
        --venture aean-beta --metric reply_rate \
        --observed-at YYYY-MM-DD --known-at YYYY-MM-DD [--dry-run]

    PYTHONPATH=. python scripts/venture_metric_close.py \
        --venture reply-time --metric reply_rate --dry-run
    PYTHONPATH=. python scripts/venture_metric_close.py \
        --venture reply-time --metric lost_work_self_report_rate \
        --yes outreach-3 outreach-7 --observed-at ... --known-at ...
"""

import argparse
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aean.memory import VentureWorkspace  # noqa: E402
from ops import ledger_read, metrics  # noqa: E402
from ops.metrics import record_close  # noqa: E402

SEND_RE = re.compile(r"^outreach-(\d+)-send$")
REPLY_RE = re.compile(r"^outreach-(\d+)(?:-reply)?$")
LEGACY_METRICS = {"reply_rate", "lost_work_self_report_rate"}
CLOSED_STATUSES = {"closed", "already", "not_due"}


def _load_events(path: str) -> list[dict]:
    """Canonical trusted event rows for callers inspecting a close."""
    view = ledger_read.load(path)
    return view.events if view.ok else []


def _untrusted(path: str, view=None, error: str | None = None) -> dict:
    chain = getattr(view, "chain", None) or {}
    return {"error": "venture ledger untrusted",
            "venture": getattr(view, "venture_id", None) or
            os.path.splitext(os.path.basename(path))[0],
            "path": path,
            "chain_ok": bool(chain.get("ok")),
            "semantic_ok": bool(getattr(view, "semantic_verified", False)),
            "verification_error":
                error or getattr(view, "verification_error", None) or
                "ledger could not be verified"}


def _write_workspace(path: str, venture: str,
                     expected: list[dict]) -> VentureWorkspace:
    try:
        ws = VentureWorkspace(path, venture_id=venture)
    except (OSError, PermissionError, ValueError) as exc:
        raise ValueError(
            f"trusted ledger could not be reopened for close: {exc}") from exc
    if ws.events != expected:
        raise ValueError("ledger changed between verification and close")
    return ws


def _registry_path(ventures_dir: str, venture: str) -> str:
    return os.path.join(ventures_dir, f"{venture}-metrics.json")


def _find_registry_spec(recs: list[dict], specs: list[dict],
                        metric: str) -> dict | None:
    proposals = {e.get("id"): e for e in recs if e.get("kind") == "proposal"}
    matches = []
    for spec in specs:
        proposal = proposals.get(spec.get("proposal_id"))
        if spec.get("id") == metric or (
                proposal is not None and proposal.get("metric") == metric):
            matches.append(spec)
    if len(matches) > 1:
        raise ValueError(f"multiple registry metrics match {metric!r}")
    return matches[0] if matches else None


def _already_closed(recs: list[dict], proposal_id: str) -> bool:
    return any(e.get("kind") == "result" and e.get("proposal_id") == proposal_id
               for e in recs)


def _close_registry(args, path: str, recs: list[dict],
                    registry_path: str) -> int:
    specs = metrics.load_registry(registry_path)
    spec = _find_registry_spec(recs, specs, args.metric)
    if spec is None:
        print(json.dumps({
            "error": f"no registry metric {args.metric!r} for "
                     f"{args.venture}", "registry": registry_path},
            indent=1, sort_keys=True))
        return 1
    comp = metrics.compute(recs, spec, as_of=args.observed_at)
    due = metrics.due(spec, comp, args.observed_at)
    payload = {
        "mode": "registry", "venture": args.venture,
        "metric": args.metric, "spec_id": spec.get("id"),
        "proposal_id": spec.get("proposal_id"),
        "k": comp["k"], "n": comp["n"], "value": comp["value"],
        "wilson_lo": comp["wilson_lo"], "wilson_hi": comp["wilson_hi"],
        "underpowered": comp["underpowered"],
        "denominator_missing": comp["denominator_missing"],
        "due": due, "already_closed": _already_closed(
            recs, spec["proposal_id"]),
        "observed_at": args.observed_at, "known_at": args.known_at,
        "evidence_as_of": comp.get("evidence_as_of"),
        "censored_ledger_evidence_count": comp.get(
            "censored_ledger_evidence_count"),
        "evidence_censoring_scope": comp.get("evidence_censoring_scope"),
        "evidence_censoring_basis": (
            "close_observed_at_not_preregistered_stop_rule"),
        "dry_run": args.dry_run,
    }
    if args.dry_run:
        payload["status"] = "dry_run"
        print(json.dumps(payload, indent=1, sort_keys=True))
        return 0
    ws = _write_workspace(path, args.venture, recs)
    close = metrics.close_if_due(ws, spec, comp, args.observed_at,
                                 args.known_at)
    payload["status"] = close.get("status")
    payload["close"] = close
    print(json.dumps(payload, indent=1, sort_keys=True))
    return 0 if close.get("status") in CLOSED_STATUSES else 1


def outreach_events(recs):
    sends, replies = {}, {}
    for r in recs:
        if r["kind"] != "evidence":
            continue
        sid = r.get("source_id", "")
        m = SEND_RE.match(sid)
        if m:
            sends[m.group(1)] = r
        else:
            m = REPLY_RE.match(sid)
            if m:
                replies[m.group(1)] = r
    return sends, replies


def _close_outreach(args, path: str, recs: list[dict]) -> int:
    if args.metric not in LEGACY_METRICS:
        print(json.dumps({
            "error": f"unsupported outreach metric {args.metric!r}; "
                     f"{args.venture} has no metrics registry"},
            indent=1, sort_keys=True))
        return 1
    prop = next((r for r in recs
                 if r["kind"] == "proposal"
                 and r["metric"] == args.metric), None)
    if not prop:
        print(json.dumps({"error": f"no proposal with metric "
                                   f"{args.metric}"}, indent=1))
        return 1
    if _already_closed(recs, prop["id"]):
        print(json.dumps({"error": f"result already recorded for "
                                   f"{prop['id']}"}, indent=1))
        return 1

    measurement_recs, censored_count = metrics.events_known_by(
        recs, args.observed_at)
    sends, replies = outreach_events(measurement_recs)
    if args.metric == "reply_rate":
        if not sends:
            print(json.dumps({"error": "no outreach-N-send evidence "
                                       "records found"}, indent=1))
            return 1
        replied = sorted(set(replies) & set(sends), key=int)
        orphans = sorted(set(replies) - set(sends), key=int)
        k, n = len(replied), len(sends)
        provenance = (f"{k} replies / {n} sends from ledger "
                      f"outreach-* records: sends "
                      f"{sorted(sends, key=int)}, replies "
                      f"{replied}")
        if orphans:
            provenance += (f"; excluded {len(orphans)} reply record(s) "
                           f"with no matching send: {orphans}")
    else:
        if not replies:
            print(json.dumps({"error": "no outreach-N reply records "
                                       "found"}, indent=1))
            return 1
        yes = set(i.split("-", 1)[-1] for i in args.yes)
        bad = yes - set(replies)
        if bad:
            print(json.dumps({"error": "--yes ids not found among "
                                       "replies", "missing": sorted(bad)},
                             indent=1, sort_keys=True))
            return 1
        k, n = len(yes), len(replies)
        provenance = (f"operator-coded {k}/{n} replies as "
                      f"lost-work self-reports: yes "
                      f"{sorted(yes, key=int)} of replies "
                      f"{sorted(replies, key=int)}")

    value = k / n
    pred = prop.get("predicted_value")
    payload = {
        "mode": "outreach", "venture": args.venture,
        "metric": args.metric, "proposal": prop["id"],
        "k": k, "n": n, "value": value,
        "preregistered_prediction": pred,
        "abs_error": abs(value - pred) if pred is not None else None,
        "provenance": provenance,
        "evidence_as_of": args.observed_at,
        "censored_ledger_evidence_count": censored_count,
        "evidence_censoring_scope": (
            "evidence_rows_only_not_lifecycle_reconstruction"),
        "evidence_censoring_basis": (
            "close_observed_at_not_preregistered_stop_rule"),
        "dry_run": args.dry_run,
    }
    if args.dry_run:
        payload["status"] = "dry_run"
        print(json.dumps(payload, indent=1, sort_keys=True))
        return 0
    ws = _write_workspace(path, args.venture, recs)
    out = record_close(ws, prop["id"], value,
                       source_id="metric-close:" + provenance[:180],
                       observed_at=args.observed_at,
                       known_at=args.known_at)
    payload["status"] = out.get("status")
    payload["close"] = out
    print(json.dumps(payload, indent=1, sort_keys=True))
    return 0 if out.get("status") == "closed" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True)
    ap.add_argument("--metric", required=True,
                    help="registry spec id or proposal metric")
    ap.add_argument("--yes", nargs="*", default=[],
                    help="reply ids (outreach-N) the operator codes as "
                         "self-reporting lost work")
    ap.add_argument("--observed-at", default=str(date.today()))
    ap.add_argument("--known-at", default=str(date.today()))
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    try:
        observed_day = date.fromisoformat(args.observed_at)
        known_day = date.fromisoformat(args.known_at)
    except (TypeError, ValueError) as exc:
        print(json.dumps({"error": f"invalid close date: {exc}"},
                         indent=1, sort_keys=True))
        return 1
    if observed_day > known_day or known_day > date.today():
        print(json.dumps({
            "error": "close dates must satisfy observed_at <= known_at <= today",
            "observed_at": args.observed_at,
            "known_at": args.known_at}, indent=1, sort_keys=True))
        return 1

    try:
        path = ledger_read.workspace_for(args.ventures_dir, args.venture)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, indent=1))
        return 1
    if not os.path.exists(path):
        print(json.dumps({"error": f"venture ledger missing: {path}"},
                         indent=1))
        return 1
    try:
        view = ledger_read.load(path)
    except (OSError, UnicodeError) as exc:
        print(json.dumps(_untrusted(
            path, error=f"ledger unreadable: {exc}"), indent=1,
            sort_keys=True))
        return 1
    if not view.ok:
        print(json.dumps(_untrusted(path, view), indent=1,
                         sort_keys=True))
        return 1
    if view.venture_id != args.venture:
        print(json.dumps({
            "error": "venture ledger identity mismatch",
            "venture": args.venture,
            "ledger_venture": view.venture_id,
            "path": path}, indent=1, sort_keys=True))
        return 1
    recs = view.events
    registry = _registry_path(args.ventures_dir, args.venture)
    try:
        if os.path.exists(registry):
            return _close_registry(args, path, recs, registry)
        return _close_outreach(args, path, recs)
    except (OSError, PermissionError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, indent=1))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
