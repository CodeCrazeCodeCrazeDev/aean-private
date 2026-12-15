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
- ``dependency`` is metric-denominator-dependency-v1: exact present-tense
  selector equality between a denominator and another registry metric's
  numerator. It does not change lifecycle state, infer unattainability,
  recommend outreach, close anything, or rewrite preregistrations.

Never closes a metric, never writes a result, never counts a simulated
or provisional value as an outcome.
"""

from __future__ import annotations

import json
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


def _selector_key(selector) -> str | None:
    if not isinstance(selector, dict):
        return None
    try:
        return json.dumps(selector, sort_keys=True, separators=(",", ":"),
                          allow_nan=False)
    except (TypeError, ValueError):
        return None


def _selector_event_count(comp: dict) -> int:
    """Raw evidence count matching a numerator selector before join
    filtering. ``matched_evidence`` plus ``orphaned_numerator`` is the
    selector class; downstream denominators are still counted directly."""
    return (len(comp.get("matched_evidence") or [])
            + len(comp.get("orphaned_numerator") or []))


def denominator_dependency(spec: dict, index: int, specs: list[dict],
                           comps: list[dict], proposal_views: dict,
                           results_by_pid: dict) -> dict | None:
    """Present-tense denominator evidence-supply context.

    The only structural relation inferred here is exact selector equality:
    this metric's denominator selector is also used as another registry
    metric's numerator selector. No attainability forecast is made: an
    upstream metric closing does not prevent later evidence from arriving,
    and downstream n is always counted directly rather than copied from the
    upstream metric.
    """
    denom = spec.get("denominator") if isinstance(spec, dict) else None
    if denom is None:
        return None
    key = _selector_key(denom)
    shared = []
    if key is not None:
        for other_index, other in enumerate(specs):
            if other_index == index:
                continue
            if _selector_key(other.get("numerator")) != key:
                continue
            other_comp = comps[other_index]
            other_pid = other.get("proposal_id")
            proposal_view = proposal_views.get(other_pid)
            result = results_by_pid.get(other_pid)
            shared.append({
                "metric": other.get("id"),
                "role": "numerator",
                "proposal_id": other_pid,
                "state": (proposal_view.state if proposal_view else "missing"),
                "k": other_comp.get("k"),
                "n": other_comp.get("n"),
                "selector_event_count": _selector_event_count(other_comp),
                "result_metric_value": (result.get("metric_value")
                                        if result else None),
            })
    feeding = comps[index].get("n")
    note = ("no other registry numerator uses this denominator selector"
            if not shared else
            "denominator shares an evidence selector with the listed "
            "metric numerator(s); feeding_evidence_count is this metric's "
            "current denominator count. Upstream closure does not prevent "
            "future evidence; this is a present-tense observation, not a "
            "prediction of unattainability")
    return {"contract": "metric-denominator-dependency-v1",
            "denominator_selector": denom,
            "shared_with": shared,
            "feeding_evidence_count": feeding,
            "note": note}


def delivery_denominator_context(events: list[dict], spec: dict,
                                 n: int | None) -> dict:
    """Hard-bounce reachability context for a denominator snapshot.

    The registered denominator itself is never rewritten. When a join key
    is declared, receipts whose key has hard-bounce evidence are disclosed
    as unreachable exposure at that snapshot; absence of bounce evidence is
    not proof of delivery. metrics-v1 uses the single ``reply_class`` value
    ``bounce`` for permanent hard bounces. ``events`` must already be
    censored to the snapshot date the caller is describing.
    """
    join_on = spec.get("join_on")
    if not join_on or not n:
        return {}

    def _field_value(event, name):
        value = metrics._event_fields(event).get(name)
        return value.get("value") if isinstance(value, dict) else None

    superseded = metrics.superseded_ids(events)
    active = [event for event in events
              if event.get("kind") == "evidence"
              and isinstance(event.get("id"), str) and event.get("id")
              and event.get("id") not in superseded]
    bounced = {_field_value(event, join_on)
               for event in active
               if _field_value(event, "reply_class") == "bounce"}
    bounced.discard(None)
    denom_sel = spec.get("denominator")
    if denom_sel is not None and bounced:
        denom_keys = [
            _field_value(event, join_on) for event in active
            if metrics.match(event, denom_sel)]
        unreachable = sum(1 for key in denom_keys if key in bounced)
    else:
        unreachable = 0
    return {
        "denominator_unreachable": unreachable,
        "denominator_reachable": n - unreachable,
        "denominator_note": (
            "preregistered denominator counts send receipts as "
            "registered; reachable means not known hard-bounced at the "
            "stated evidence as-of and is not proof of delivery — "
            "interpretation context, not a metric change")}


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
    results_by_pid = {e.get("proposal_id"): e for e in events
                      if e.get("kind") == "result"
                      and isinstance(e.get("proposal_id"), str)}
    proposal_views = {p.event.get("id"): p for p in view.proposals()
                      if isinstance(p.event.get("id"), str)}
    comps = [metrics.compute(events, spec) for spec in specs]
    out["available"] = True

    rows = []
    for spec_index, spec in enumerate(specs):
        pid = spec.get("proposal_id")
        proposal = proposals.get(pid)
        comp = comps[spec_index]
        dependency = denominator_dependency(
            spec, spec_index, specs, comps, proposal_views, results_by_pid)
        row = {"metric": spec.get("id"), "proposal_id": pid,
               "min_n": spec.get("min_n"),
               "stop_after": spec.get("stop_after"),
               "n": comp.get("n"), "k": comp.get("k"),
               "denominator_missing": comp.get("denominator_missing")}
        if dependency is not None:
            row["dependency"] = dependency
        if pid in results:
            result = results_by_pid.get(pid) or {}
            close_day = result.get("known_at") or result.get("observed_at")
            close_comp = comp
            close_events = events
            row["close_censoring_applied"] = False
            if close_day is not None:
                try:
                    close_day = date.fromisoformat(
                        str(close_day)[:10]).isoformat()
                except ValueError:
                    close_day = None
            if close_day is not None:
                close_comp = metrics.compute(events, spec,
                                             as_of=close_day)
                close_events, _ = metrics.events_known_by(events,
                                                          close_day)
                row["close_censoring_applied"] = True
                row["close_evidence_as_of"] = close_day
                row["close_censored_ledger_evidence_count"] = close_comp.get(
                    "censored_ledger_evidence_count")
                row["close_evidence_censoring_scope"] = close_comp.get(
                    "evidence_censoring_scope")
            row["n"] = close_comp.get("n")
            row["k"] = close_comp.get("k")
            row["denominator_missing"] = close_comp.get(
                "denominator_missing")
            row["result_id"] = result.get("id")
            row["result_metric_value"] = result.get("metric_value")
            row["result_source_id"] = result.get("source_id")
            row["temporal_basis_note"] = (
                "closed metric counts and reachability are as of result "
                "known_at when censoring applies; dependency context "
                "remains present-tense by contract")
            row.update(delivery_denominator_context(
                close_events, spec, close_comp.get("n")))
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
        row.update(delivery_denominator_context(events, spec, comp.get("n")))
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
