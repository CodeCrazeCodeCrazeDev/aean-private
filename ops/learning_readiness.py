"""learning-readiness-v1 — how close is each preregistered prediction to
becoming a decision-outcome pair.

The machine's learning loop (predict -> act -> measure -> compare ->
revise) is blocked at *compare* until metrics close. Closure is
operator-gated by design. What the machine CAN measure read-only is the
distance to learning for every preregistered prediction:

- evidence maturity: n/min_n now, or days until stop_after
- provisional value and prediction error if the metric closed today —
  labelled provisional, never a result
- the blocking chain in order: proposal unreviewed -> not due ->
  no denominator -> closable-but-awaiting-operator

Never closes a metric, never writes a result, never counts a simulated
or provisional value as an outcome.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

from ops import ledger_read, metric_power, metrics

CONTRACT = "learning-readiness-v1"


def _ledger_block(view) -> dict:
    return {"path": str(Path(view.path)),
            "ok": view.ok,
            "chain_ok": view.chain.get("ok"),
            "semantic_ok": view.semantic_verified,
            "verification_error": view.verification_error,
            "warnings": view.warnings}


def scan(ventures_dir, venture: str, *, today: str | None = None) -> dict:
    root = Path(ventures_dir)
    day = date.fromisoformat(str(today)[:10]) if today else date.today()
    out = {"contract": CONTRACT, "venture": venture,
           "as_of": day.isoformat(), "mutates": False,
           "authorizes": False, "closes_nothing": True,
           "available": False, "metrics": []}
    if not ledger_read.VID_RE.match(venture or ""):
        out["reason"] = f"invalid venture id: {venture!r}"
        return out
    registry_path = root / f"{venture}-metrics.json"
    ledger_path = root / f"{venture}.jsonl"
    if not ledger_path.is_file():
        out["reason"] = "registry or ledger missing"
        return out
    view = ledger_read.load(str(ledger_path))
    out["ledger"] = _ledger_block(view)
    if not view.ok:
        out["available"] = True
        out["ledger_untrusted"] = True
        out["reason"] = "ledger failed integrity or lifecycle validation"
        out["summary"] = {"total": 0, "closed": 0,
                          "closable_awaiting_operator": 0,
                          "maturing": 0,
                          "blocked_unreviewed_proposal": 0}
        out["nearest_learning_event"] = None
        return out
    events = view.events
    if not registry_path.is_file():
        # a ledger with open predictions but no registry is not an
        # absence of learning work — it is UNINSTRUMENTED learning
        # debt: preregistered predictions no measurement can see.
        results = {e.get("proposal_id") for e in events
                   if e.get("kind") == "result"}
        out["available"] = True
        out["registry_missing"] = True
        rows = []
        for e in events:
            if e.get("kind") != "proposal":
                continue
            if e.get("id") in results:
                continue  # closed — nothing left to instrument
            rows.append({
                "metric": e.get("metric"), "proposal_id": e.get("id"),
                "predicted_value": e.get("predicted_value"),
                "stop_rule": e.get("stop_rule"),
                "state": "uninstrumented",
                "note": "no metrics registry — this prediction is "
                        "invisible to readiness measurement and can "
                        "never close through the audited path"})
        out["metrics"] = rows
        out["nearest_learning_event"] = None
        return out
    try:
        specs = metrics.load_registry(str(registry_path))
    except Exception as exc:
        out["reason"] = f"registry unreadable: {type(exc).__name__}"
        return out
    proposals = {e.get("id"): e for e in events
                 if e.get("kind") == "proposal"
                 and isinstance(e.get("id"), str)}
    results = {e.get("proposal_id") for e in events
               if e.get("kind") == "result"
               and isinstance(e.get("proposal_id"), str)}
    approved = {e.get("proposal_id") for e in events
                if e.get("kind") == "review"
                and e.get("approved") is True
                and isinstance(e.get("proposal_id"), str)}
    out["available"] = True

    rows = []
    for spec in specs:
        pid = spec.get("proposal_id")
        proposal = proposals.get(pid)
        comp = metrics.compute(events, spec)
        row = {"metric": spec.get("id"), "proposal_id": pid,
               "min_n": spec.get("min_n"),
               "stop_after": spec.get("stop_after"),
               "n": comp.get("n"), "k": comp.get("k"),
               "denominator_missing": comp.get("denominator_missing")}
        if pid in results:
            row["state"] = "closed"
            rows.append(row)
            continue
        if proposal is None:
            row["state"] = "no_proposal"
            rows.append(row)
            continue
        row["predicted_value"] = proposal.get("predicted_value")
        reviewed = pid in approved
        row["proposal_reviewed"] = reviewed
        # evidence maturity
        n = comp.get("n")
        min_n = spec.get("min_n") or 0
        stop = spec.get("stop_after")
        days_to_stop = None
        if stop:
            try:
                days_to_stop = (date.fromisoformat(str(stop)[:10])
                                - day).days
            except ValueError:
                pass
        n_short = (max(0, min_n - n)
                   if n is not None and n < min_n else 0)
        is_due = metrics.due(spec, comp, day.isoformat())
        row["due"] = is_due
        row["n_short_of_power"] = n_short
        row["n_short_of_registered_minimum"] = n_short
        row["min_n_semantics"] = "registered_minimum_count_not_derived_power"
        screen = metric_power.assess_metric_precision(
            spec, row.get("predicted_value"))
        row["precision_screen"] = {
            key: screen.get(key) for key in (
                "contract", "status", "min_n", "predicted_value",
                "support_above", "weaken_below", "threshold_span",
                "wilson_width_at_min_n", "width_to_threshold_span_ratio",
                "n_for_wilson_width_lte_threshold_span",
                "wilson_halfwidth_at_min_n", "nearest_threshold_distance",
                "halfwidth_to_nearest_threshold_ratio",
                "halfwidth_within_nearest_threshold_distance",
                "n_for_halfwidth_lte_nearest_threshold_distance")
            if key in screen}
        row["days_to_stop"] = days_to_stop
        # provisional value — explicitly NOT a result
        value = comp.get("value")
        row["provisional_value"] = value
        if value is not None and isinstance(
                row["predicted_value"], (int, float)) \
                and math.isfinite(row["predicted_value"]):
            row["provisional_error"] = round(
                value - row["predicted_value"], 4)
        # protocol-deviation disclosure: the registry due() rule
        # (power/stop date) is not the proposal's preregistered stop
        # rule. Carry the literal stop-rule text and evidence recency
        # so an early close is a knowing operator decision, never a
        # silent one.
        row["stop_rule"] = proposal.get("stop_rule")
        denom_sel = spec.get("denominator")
        if denom_sel is not None:
            newest = None
            for e in events:
                if e.get("kind") != "evidence":
                    continue
                if not metrics.match(e, denom_sel):
                    continue
                stamp = (e.get("known_at") or
                         str(e.get("created_at") or "")[:10])
                if stamp and (newest is None or str(stamp)[:10] >
                              str(newest)[:10]):
                    newest = str(stamp)[:10]
            if newest:
                try:
                    row["days_since_last_denominator_evidence"] = (
                        day - date.fromisoformat(newest)).days
                except ValueError:
                    pass
        # unreachable-denominator disclosure: send receipts that later
        # hard-bounced never reached a person. The preregistered
        # denominator (n) is NEVER rewritten — the reachable count is
        # close-time interpretation context for the operator only.
        join_on = spec.get("join_on")
        if join_on and comp.get("n"):
            def _field_value(e, name):
                value = metrics._event_fields(e).get(name)
                return value.get("value") if isinstance(value, dict) else None

            def _key(e):
                return _field_value(e, join_on)

            bounced = {_field_value(e, join_on)
                       for e in events
                       if e.get("kind") == "evidence"
                       and _field_value(e, "reply_class") == "bounce"}
            bounced.discard(None)
            denom_sel = spec.get("denominator")
            if denom_sel is not None and bounced:
                denom_keys = [
                    _key(e) for e in events
                    if e.get("kind") == "evidence"
                    and metrics.match(e, denom_sel)]
                unreachable = sum(1 for k in denom_keys
                                  if k in bounced)
            else:
                unreachable = 0
            row["denominator_unreachable"] = unreachable
            row["denominator_reachable"] = comp["n"] - unreachable
            row["denominator_note"] = (
                "preregistered denominator counts send receipts as "
                "registered; reachable excludes receipts that later "
                "hard-bounced — interpretation context, not a metric "
                "change")
        # blocking chain, first blocker first
        if not reviewed:
            row["state"] = "blocked_unreviewed_proposal"
        elif not is_due:
            row["state"] = "maturing"
        elif value is None:
            row["state"] = "blocked_no_denominator"
        else:
            row["state"] = "closable_awaiting_operator"
        rows.append(row)

    order = {"closable_awaiting_operator": 0, "maturing": 1,
             "blocked_no_denominator": 2, "blocked_unreviewed_proposal": 3,
             "no_proposal": 4, "closed": 5}
    rows.sort(key=lambda r: (order.get(r["state"], 9),
                             r.get("days_to_stop") if
                             r.get("days_to_stop") is not None else 9999))
    out["metrics"] = rows
    nearest = next((r for r in rows if r["state"] in
                    ("closable_awaiting_operator", "maturing",
                     "blocked_unreviewed_proposal")), None)
    out["nearest_learning_event"] = nearest
    out["summary"] = {
        "total": len(rows),
        "closed": sum(1 for r in rows if r["state"] == "closed"),
        "closable_awaiting_operator": sum(
            1 for r in rows if r["state"] == "closable_awaiting_operator"),
        "maturing": sum(1 for r in rows if r["state"] == "maturing"),
        "blocked_unreviewed_proposal": sum(
            1 for r in rows if r["state"] == "blocked_unreviewed_proposal"),
    }
    out["note"] = ("provisional values are current-evidence projections, "
                   "not results; closure stays operator-gated")
    return out
