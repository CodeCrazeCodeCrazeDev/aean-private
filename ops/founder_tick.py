"""Founder tick (founder-tick-v1): deterministic rules+VoI policy.

Reads ledger state + metric computations + queue state, emits
**recommendation cards only** — a card never executes anything and
never writes to the ledger. This is the honest "AI entrepreneur
brain" for beta: per the canonical verdict, rules plus
value-of-information beat every learned ranker measured so far.

Card kinds, in priority order:
  pause_sends        harm signal (≥2 opt-outs or a complaint) — p0
  operator_decision  pending approvals are waiting — p1
  close_metric       metric reached its registered minimum count or
                     passed stop_after — p1
  followup_due       pilot 14/30-day follow-up checkpoint passed with
                     no recorded outcome — p1
  iterate_or_pivot   closed result below weaken_below — p1
  design_partner     problem-confirm + pilot-opt-in ≥ support — p2
  review_experiment  drafted proposal awaiting operator — p2
  continue_experiment approved metric still below its registered
                     minimum count — p3
  begin_outreach     no sends yet, eligible contacts exist — p3
  advance_lifecycle  venture position + next stage gate — p2
                     (emitted only when ctx["lifecycle"] is supplied)
  self_development   top item of the self-development-v1 agenda —
                     p1 when the top band is p0, else p2
                     (emitted only when ctx["self_development"] is
                     supplied)
  validation_uncoded operator-coded reply evidence is missing — p1
                     (emitted only when ctx["validation_sprint"] is
                     supplied)
  validation_input_quality ambiguous/orphaned validation evidence — p2
  validation_horizon the validation sprint horizon is due — p1;
                     measurement for the operator's stop/continue
                     decision, never the decision itself
"""
from __future__ import annotations

import math

from . import metrics as _metrics

VERSION = "founder-tick-v1"


def _card(kind: str, priority: int, title: str, detail: str,
          **kw) -> dict:
    return {"kind": kind, "priority": priority, "title": title,
            "detail": detail, "basis": VERSION, **kw}


def _closed_dependency_note(row: dict | None) -> str:
    """Careful present-tense caveat for a denominator whose only current
    feed class is also a closed upstream numerator. This neither closes
    the downstream metric nor predicts that evidence can never arrive."""
    dep = (row or {}).get("dependency") or {}
    if dep.get("feeding_evidence_count") != 0:
        return ""
    closed = [s for s in dep.get("shared_with") or []
              if s.get("state") == "closed"]
    if not closed:
        return ""
    names = ", ".join(str(s.get("metric")) for s in closed)
    return (" Denominator feeding evidence is currently 0 and shares an "
            f"evidence selector with closed metric(s) {names}. Closure "
            "does not prevent future evidence, but passive waiting does not "
            "create new evidence; any new upstream outreach remains "
            "separately approval-gated.")


def tick(ctx: dict) -> dict:
    """ctx keys:
      ledger       - ops.ledger_read.LedgerView
      registry     - metric specs (ops.metrics.load_registry)
      today        - ISO date (default: now)
      pending      - pending approval items (optional list)
      opt_outs     - count of opt-out evidence events (computed if
                     not given)
      contacts     - {"eligible": n} summary (optional)
      send_state   - send_guard.cap_status() dict (optional)
      lifecycle    - venture-lifecycle-v1 projection dict (optional);
                     when present emits one advance_lifecycle card
      self_development - self-development-v1 scan dict (optional);
                     when present emits one self_development card
                     for the top agenda item
      selection_followups - ops.selection_closeout.followups_due()
                     output (optional); non-empty emits one
                     followup_due card
      validation_sprint - validation-sprint-v1 report dict (optional);
                     emits measurement-quality and horizon cards
    """
    import time
    ledger = ctx["ledger"]
    specs = ctx.get("registry") or []
    today = ctx.get("today") or time.strftime("%Y-%m-%d",
                                              time.gmtime())
    pending = ctx.get("pending")
    cards: list[dict] = []
    computed = {}
    trusted = bool(getattr(ledger, "ok", False))
    if not trusted:
        cards.append(_card(
            "ledger_untrusted", 0, "Repair venture ledger before acting",
            "The venture history failed integrity or lifecycle validation "
            f"(chain {ledger.chain.get('ok')}, semantics "
            f"{ledger.semantic_verified}). Diagnostic rows are not "
            "trusted evidence for recommendations.",
            verification_error=ledger.verification_error))

    props = ({p.event.get("id"): p for p in ledger.proposals()}
             if trusted else {})

    def _is_opt_out(e):
        rc = _metrics._event_fields(e).get("reply_class")
        return isinstance(rc, dict) and rc.get("value") == "opt_out"

    # --- harm signal first: opt-outs recorded as ledger evidence ---
    opt_outs = ctx.get("opt_outs")
    if opt_outs is None:
        opt_outs = sum(1 for e in ledger.by_kind("evidence")
                       if _is_opt_out(e)) if trusted else 0
    if opt_outs >= 2:
        cards.append(_card(
            "pause_sends", 0, "Pause outreach — harm signal",
            f"{opt_outs} opt-outs recorded in the ledger. Stop "
            "requesting sends until the operator reviews copy and "
            "audience.", suggested_action="pause",
            evidence_ids=[e.get("id") for e
                          in ledger.by_kind("evidence")
                          if _is_opt_out(e)]))

    if pending:
        cards.append(_card(
            "operator_decision", 1,
            f"{len(pending)} approval(s) waiting",
            "Every external action needs your explicit approve or "
            "reject — decide or let them expire.",
            items=[p.get("id") for p in pending]))

    # --- pilot follow-up obligations (selection-closeout-v1) ---
    followups = ctx.get("selection_followups") or []
    if followups:
        cards.append(_card(
            "followup_due", 1,
            f"Pilot follow-up due: {len(followups)} case(s)",
            "; ".join(
                f"{f['case_id']} (day-{c['day']} checkpoint)"
                for f in followups
                for c in f.get("due_checkpoints", []))
            + ". The frozen pilot protocol measures onboarding, "
            "cancellation, complaint and utility at days 14 and 30 "
            "after delivery. Record each window with "
            "ops.selection_closeout.record_outcome, then run "
            "closeout_report.",
            cases=[f["case_id"] for f in followups],
            anchor="review_approved_at"))

    # --- experiment state machine ---
    rates = {}
    for spec in specs if trusted else []:
        comp = _metrics.compute(ledger.events, spec)
        computed[spec["id"]] = comp
        rates[spec["id"]] = (comp, spec)
        pv = props.get(spec["proposal_id"])
        if pv is None:
            cards.append(_card(
                "registry_gap", 1,
                f"Metric {spec['id']} names a missing proposal",
                f"Registry points at {spec['proposal_id']} which is "
                "not in this ledger — fix the registry before "
                "closing."))
            continue
        if pv.state == "drafted":
            cards.append(_card(
                "review_experiment", 2,
                f"Review experiment: {spec['id']}",
                f"Predicted {pv.event.get('predicted_value')}, "
                f"cost cap {pv.event.get('cost_cap')}, stop rule: "
                f"{pv.event.get('stop_rule')}. Approve or reject in "
                "the decisions view.",
                proposal_id=spec["proposal_id"]))
            continue
        if pv.state == "rejected":
            continue
        if pv.result is not None:
            val = pv.result.get("metric_value")
            corrupt = (isinstance(val, float)
                       and not math.isfinite(val))
            weak = (isinstance(val, (int, float))
                    and not isinstance(val, bool)
                    and (corrupt or val < spec.get("weaken_below", -1)))
            if weak:
                why = ("unreadable — a non-finite metric is corrupted "
                       "evidence, not a clean closure" if corrupt else
                       f"below weaken_below {spec.get('weaken_below')}")
                cards.append(_card(
                    "iterate_or_pivot", 1,
                    f"{spec['id']} closed at {val} — {why}",
                    "The preregistered threshold says this evidence "
                    "weakens the premise. Options: new offer framing, "
                    "different segment, or stop this venture line.",
                    proposal_id=spec["proposal_id"],
                    observed=val, predicted=pv.event.get(
                        "predicted_value")))
            continue
        if _metrics.due(spec, comp, today):
            cards.append(_card(
                "close_metric", 1, f"Close metric: {spec['id']}",
                (f"{comp['k']}/{comp['n']} "
                 f"(value {comp['value']})"
                 if comp["value"] is not None else
                 f"{comp['k']} counted — denominator caveat: "
                 "report count, not a rate")
                + f" vs prediction "
                  f"{pv.event.get('predicted_value')}. "
                  "Dry-run `PYTHONPATH=. python scripts/"
                  "venture_metric_close.py --venture "
                  f"{getattr(ledger, 'venture_id', None) or '<venture>'}"
                  f" --metric {spec['id']} --dry-run`; close without "
                  "--dry-run to lock prediction-vs-outcome.",
                proposal_id=spec["proposal_id"], computed=comp))
        elif pv.state == "approved_pending":
            readiness_row = next(
                (m for m in (ctx.get("learning_readiness") or {})
                 .get("metrics") or []
                 if m.get("metric") == spec.get("id")), None)
            dependency_note = _closed_dependency_note(readiness_row)
            base_detail = (
                "Approved but not enough denominator evidence yet — the "
                "registered minimum is a count floor, not statistical power")
            if dependency_note:
                detail = (base_detail + "." + dependency_note +
                          " Operator choices include waiting for late "
                          "replies within the preregistered stop rule, "
                          "separately approving upstream evidence collection, "
                          "or explicitly dispositioning this metric; this "
                          "card does none of those.")
            else:
                detail = (base_detail +
                          "; the next VoI-positive move is more of the "
                          "approved action, not a new idea.")
            cards.append(_card(
                "continue_experiment", 3,
                f"{spec['id']} below registered minimum ({comp['n'] or 0}/"
                f"{spec.get('min_n')})",
                detail,
                proposal_id=spec["proposal_id"]))

    # --- design-partner gate: both demand signals over support ---
    def supported(mid):
        comp, spec = rates.get(mid, (None, None))
        if comp is None:
            return False
        pv = props.get(spec["proposal_id"])
        val = (pv.result.get("metric_value") if pv and pv.result
               else comp["value"])
        return (isinstance(val, (int, float))
                and not isinstance(val, bool)
                and math.isfinite(val)
                and val >= spec.get("support_above", 1)
                and (comp["n"] or 0) >= spec.get("min_n", 0))
    if (supported("problem_confirm_rate")
            and supported("pilot_optin_rate")):
        cards.append(_card(
            "design_partner", 2, "Design-partner motion is justified",
            "Problem-confirmation and pilot-opt-in both cleared their "
            "preregistered support bars with enough n. Next "
            "recommendation: offer the 3–5 reply-positive contacts a "
            "design-partner slot (still approval-per-send)."))

    # --- cold start ---
    sent = computed.get("reply_rate", {}).get("n")
    if sent == 0 and ctx.get("contacts", {}).get("eligible", 0) > 0:
        cards.append(_card(
            "begin_outreach", 3, "Start the outreach experiment",
            f"{ctx['contacts']['eligible']} eligible warm contacts, "
            "zero sends recorded. E-1 (reply rate) is the cheapest "
            "falsification on the board.",
            suggested_kind="email_send"))

    # --- validation sprint measurement quality / horizon ---
    sprint = ctx.get("validation_sprint") or {}
    if sprint:
        counts = sprint.get("counts") or {}
        quality = sprint.get("input_quality") or {}
        horizon = sprint.get("horizon") or {}
        rule = sprint.get("decision_rule") or {}

        uncoded = counts.get("uncoded_replies") or 0
        if uncoded:
            aliases = quality.get("uncoded_reply_aliases") or []
            cards.append(_card(
                "validation_uncoded", 1,
                f"Code {uncoded} validation reply/replies",
                "Human replies are in the ledger but lack operator-coded "
                "problem/pilot/interview/commitment fields, so the sprint "
                "measurement cannot count them honestly. Code them through "
                "the validation-pack ingest/correction workflow; the system "
                "does not infer customer content."
                + (" Aliases: " + ",".join(aliases) if aliases else ""),
                aliases=aliases))

        anomalies = []
        if quality.get("reply_without_send_aliases"):
            anomalies.append(
                "reply without sent receipt: "
                + ",".join(quality["reply_without_send_aliases"]))
        if quality.get("bounce_without_send_aliases"):
            anomalies.append(
                "bounce without sent receipt: "
                + ",".join(quality["bounce_without_send_aliases"]))
        if quality.get("ambiguous_reply_aliases"):
            anomalies.append(
                "multiple active reply rows: "
                + ",".join(quality["ambiguous_reply_aliases"]))
        ignored = ((quality.get("ignored_send_evidence_ids") or [])
                   + (quality.get("ignored_reply_evidence_ids") or []))
        if ignored:
            anomalies.append(
                f"{len(ignored)} evidence row(s) missing a usable alias")
        if anomalies:
            cards.append(_card(
                "validation_input_quality", 2,
                "Validation evidence needs operator repair",
                "; ".join(anomalies)
                + ". Append-only corrections may supersede bad rows; "
                  "the measurement layer does not edit or delete history."))

        if horizon.get("due"):
            unclear = quality.get("unclear_counts") or {}
            unclear_txt = "; ".join(
                f"{k}={v}" for k, v in sorted(unclear.items()) if v)
            cards.append(_card(
                "validation_horizon", 1,
                "Validation horizon due — operator stop/continue review",
                f"contacted {counts.get('contacted_aliases', 0)}/"
                f"{horizon.get('contacted_target')}; "
                f"{counts.get('interviews_completed', 0)} interviews, "
                f"{counts.get('problem_confirming_interviews', 0)} "
                "problem-positive; recommendation "
                f"{rule.get('recommendation')}; triggered screens: "
                f"{', '.join(rule.get('triggered_stop_screens') or []) or 'none'}"
                + (f"; unclear fields: {unclear_txt}" if unclear_txt else "")
                + ". This is measurement input to the operator's decision, "
                  "not permission to continue, pivot, or claim revenue."))

    # --- learning readiness: metrics approaching closure are
    # learning events in reach. blocked_unreviewed gets NO card — the
    # review_experiment card already covers it; duplicating is noise.
    readiness = ctx.get("learning_readiness") or {}
    if readiness.get("available"):
        for m in readiness.get("metrics") or []:
            state = m.get("state")
            metric = m.get("metric")
            if state == "closable_awaiting_operator":
                err = m.get("provisional_error")
                cards.append(_card(
                    "learning_closable", 1,
                    f"Metric ready to close: {metric}",
                    f"{metric} is due (n {m.get('n')}/{m.get('min_n')}, "
                    f"stop {m.get('stop_after') or 'n/a'}) with a reviewed "
                    "proposal and a denominator — closing it produces a "
                    "preregistered decision-outcome pair. Run "
                    "venture_metric_close.py (it writes the result; this "
                    "card only measures). Provisional error "
                    + (f"{err:+.2f} " if err is not None else "")
                    + "is a projection, never a result.",
                    metric=metric))
            elif state == "maturing" and \
                    m.get("days_to_stop") is not None and \
                    m["days_to_stop"] <= 7 and \
                    (m.get("n_short_of_registered_minimum",
                           m.get("n_short_of_power")) or 0) > 0:
                n_short = m.get("n_short_of_registered_minimum",
                                m.get("n_short_of_power"))
                cards.append(_card(
                    "learning_window", 2,
                    f"Metric window closing: {metric}",
                    f"{metric} stops in {m['days_to_stop']} day(s) but is "
                    f"{n_short} short of the registered "
                    f"minimum count (n {m.get('n')}/{m.get('min_n')}; not "
                    "statistical power) — it will close at "
                    "whatever evidence exists unless the denominator grows. "
                    "Evidence collection is the operator's call; the "
                    "measurement layer only reports the window."
                    + _closed_dependency_note(m),
                    metric=metric))

    # --- lifecycle position: the strategic frame for the cards ---
    lc = ctx.get("lifecycle")
    if lc:
        cards.append(_card(
            "advance_lifecycle", 2,
            f"Lifecycle position: {lc.get('position')}",
            str(lc.get("next_step") or "see lifecycle contract"),
            position=lc.get("position"),
            skipped_stages=lc.get("skipped_stages") or []))

    # --- self-development agenda: the machine's own next-work view ---
    sd = ctx.get("self_development")
    agenda = (sd or {}).get("agenda") or []
    if agenda:
        top = agenda[0]
        cards.append(_card(
            "self_development",
            1 if top.get("priority") == "p0" else 2,
            f"Self-development: {top.get('summary', '')[:80]}",
            str(top.get("what_would_change_it") or "")
            + (f" — {len(agenda) - 1} more agenda item(s) in the "
               "self-development scan" if len(agenda) > 1 else ""),
            agenda_id=top.get("id"),
            agenda_band=top.get("priority"),
            agenda_size=len(agenda)))

    cards.sort(key=lambda c: (c["priority"], c["kind"]))
    return {"version": VERSION, "today": today, "cards": cards,
            "computed": computed}
