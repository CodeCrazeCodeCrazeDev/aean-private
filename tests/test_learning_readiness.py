"""learning-readiness-v1: distance-to-learning is measured per metric;
provisional values never become results; closure stays operator-gated."""
import json
import time
from datetime import date, timedelta

from aean.memory import VentureWorkspace
from ops.learning_readiness import scan

DAY = "2026-11-27"


def _field(value, source_id="src", day=DAY):
    return {"value": value, "basis": "observed", "known_at": day,
            "source_id": source_id}


def _specs(pid, min_n=2, stop="2026-12-15"):
    return [{
        "id": "reply_rate", "proposal_id": pid, "min_n": min_n,
        "stop_after": stop,
        "numerator": {"kind": "evidence",
                      "field": "reply_class", "value": "human"},
        "denominator": {"kind": "evidence",
                        "field": "send_completed", "value": "sent"},
    }]


def _send(ws, alias, status="sent"):
    return ws.add_evidence(
        f"send {alias}", f"send:{alias}", DAY, DAY,
        "reported_by_source",
        fields={"send_completed": _field(status, f"send:{alias}"),
                "to_alias": _field(alias, f"send:{alias}")})


def _reply(ws, alias, reply_class="human"):
    return ws.add_evidence(
        f"reply {alias}", f"reply:{alias}", DAY, DAY,
        "reported_by_source",
        fields={"reply_class": _field(reply_class, f"reply:{alias}"),
                "to_alias": _field(alias, f"reply:{alias}")})


def _workspace(tmp_path, sends=0, replies=0, review=False, result=False,
               stop_rule="stop after 20 sends"):
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    ws = VentureWorkspace(str(vdir / "v1.jsonl"), "v1",
                          business_type="svc")
    premise = ws.add_evidence(
        "owners report missed follow-up", "premise:1", "2026-10-01",
        "2026-10-01", "observed")
    proposal = ws.draft_experiment(
        "callbacks cut no-shows", "reply_rate", 0.2, 10.0,
        stop_rule, ["do nothing"], [premise["id"]],
        what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    for i in range(sends):
        _send(ws, f"c{i}")
    for i in range(replies):
        _reply(ws, f"c{i}")
    if review or result:
        ws.review_experiment(proposal["id"], "operator", approve=True,
                             approved_budget=10.0)
    if result:
        today = date.today().isoformat()
        ws.record_result(proposal["id"], 0.1, source_id="operator:close",
                         observed_at=today, known_at=today)
    return vdir, proposal["id"], ws


def _write_registry(vdir, specs):
    (vdir / "v1-metrics.json").write_text(
        json.dumps(specs), encoding="utf-8")


def test_maturing_metric_reports_distance_and_provisional(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, sends=1)
    _write_registry(vdir, _specs(pid))
    out = scan(vdir, "v1", today="2026-11-28")
    assert out["available"] and out["closes_nothing"] is True
    assert out["ledger"]["ok"] is True
    m = out["metrics"][0]
    assert m["state"] == "blocked_unreviewed_proposal" or \
        m["state"] == "maturing"
    assert m["n"] == 1
    assert m["n_short_of_power"] == 1
    assert m["days_to_stop"] == 17
    assert m["provisional_value"] == 0.0
    assert m["provisional_error"] == -0.2
    # provisional is not a result
    assert not any(e.get("kind") == "result" for e in
                   [json.loads(l) for l in
                    (vdir / "v1.jsonl").read_text().splitlines()])


def test_unreviewed_proposal_blocks_even_when_due(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, sends=3)
    _write_registry(vdir, _specs(pid))
    out = scan(vdir, "v1", today="2026-11-28")
    m = out["metrics"][0]
    assert m["due"] is True            # n=3 >= min_n=2
    assert m["state"] == "blocked_unreviewed_proposal"


def test_reviewed_and_due_is_closable_awaiting_operator(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, sends=3, review=True)
    _write_registry(vdir, _specs(pid))
    out = scan(vdir, "v1", today="2026-11-28")
    m = out["metrics"][0]
    assert m["state"] == "closable_awaiting_operator"
    assert out["nearest_learning_event"]["metric"] == "reply_rate"


def test_closed_metric_reports_closed(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, sends=3, result=True)
    _write_registry(vdir, _specs(pid))
    out = scan(vdir, "v1", today="2026-11-28")
    assert out["metrics"][0]["state"] == "closed"
    assert out["summary"]["closed"] == 1


def test_closed_metric_reports_close_time_reachable_denominator(
        tmp_path, monkeypatch):
    """A closed metric remains immutable, but readers still need the
    denominator interpretation as of the close: hard bounces are
    unreachable exposure, and evidence learned after the close must not
    rewrite the historical denominator display."""
    import aean.memory as memory

    real_today = date.today()
    fake_today = [real_today]

    class FakeDate(date):
        @classmethod
        def today(cls):
            return fake_today[0]

    def advance(day):
        fake_today[0] = day

    # Patch only the imported date class in aean.memory. Patching
    # memory.time.time would mutate the shared stdlib time module for the
    # whole test process; real append timestamps are already monotonic.
    monkeypatch.setattr(memory, "date", FakeDate)

    vdir, pid, ws = _workspace(tmp_path, sends=4, review=True)
    _reply(ws, "c3", reply_class="bounce")
    close_day = real_today
    post_close_day = real_today + timedelta(days=1)
    advance(close_day)
    ws.record_result(pid, 0.0, source_id="operator:close",
                     observed_at=close_day.isoformat(),
                     known_at=close_day.isoformat())
    # Post-close evidence must not rewrite the closed row's denominator.
    advance(post_close_day)
    post_day = post_close_day.isoformat()
    ws.add_evidence(
        "late send", "send:late", post_day, post_day,
        "reported_by_source",
        fields={"send_completed": _field("sent", "send:late", post_day),
                "to_alias": _field("late", "send:late", post_day)})
    ws.add_evidence(
        "late bounce", "reply:late-bounce", post_day, post_day,
        "reported_by_source",
        fields={"reply_class": _field("bounce", "reply:late-bounce", post_day),
                "to_alias": _field("c2", "reply:late-bounce", post_day)})
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    # Ledger verification also guards observed/known timestamps against
    # the real clock. Patch the clock only for the scan, rather than for
    # the whole test, so pytest/locking timing behavior is not distorted.
    scan_clock = time.time() + 3 * 86400
    with monkeypatch.context() as scan_patch:
        scan_patch.setattr(memory.time, "time", lambda: scan_clock)
        out = scan(str(vdir), "v1", today=post_day)
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["state"] == "closed"
    assert row["n"] == 4
    assert row["denominator_unreachable"] == 1
    assert row["denominator_reachable"] == 3
    assert row["close_censoring_applied"] is True
    assert row["close_evidence_as_of"] == close_day.isoformat()
    assert row["result_metric_value"] == 0.0
    assert ("dependency context remains present-tense"
            in row["temporal_basis_note"])


def test_no_denominator_state(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, review=True)
    specs = _specs(pid)
    specs[0]["denominator"] = {"kind": "evidence",
                               "field": "page_deploy", "value": "live"}
    _write_registry(vdir, specs)
    out = scan(vdir, "v1", today="2027-01-01")  # past stop_after
    m = out["metrics"][0]
    assert m["due"] is True
    assert m["state"] in ("blocked_no_denominator", "maturing") or \
        m["provisional_value"] is None


def test_missing_stores_report_unavailable(tmp_path):
    out = scan(tmp_path / "nope", "v1", today="2026-11-28")
    assert out["available"] is False
    assert out["mutates"] is False


def test_bounced_denominator_is_disclosed_not_rewritten(tmp_path):
    """Send receipts that later hard-bounced never reached a person.
    The preregistered denominator must stand unchanged — but the
    close-time interpretation needs the reachable count disclosed,
    or a diluted rate will be misread as customer indifference."""
    vdir, pid, ws = _workspace(tmp_path, sends=4, review=True)
    _reply(ws, "c3", reply_class="bounce")
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["n"] == 4  # preregistered denominator unchanged
    assert row["denominator_unreachable"] == 1
    assert row["denominator_reachable"] == 3
    assert "preregistered" in row.get("denominator_note", "")


def test_denominator_context_ignores_idless_malformed_evidence():
    """The reachability denominator must use the same id-bearing active
    evidence population as metrics.compute; otherwise malformed rows can
    make reachable negative."""
    from ops.learning_readiness import delivery_denominator_context
    spec = {"join_on": "to_alias",
            "denominator": {"field": "send_completed", "value": "sent"}}
    idless_send = {"kind": "evidence", "fields": {
        "send_completed": _field("sent"), "to_alias": _field("c1")}}
    bounce = {"kind": "evidence", "id": "bounce-1", "fields": {
        "reply_class": _field("bounce"), "to_alias": _field("c1")}}
    out = delivery_denominator_context([idless_send, bounce], spec, 1)
    assert out["denominator_unreachable"] == 0
    assert out["denominator_reachable"] == 1


def test_superseded_denominator_row_not_counted_unreachable(tmp_path):
    """Reachability context must describe the same active denominator
    that metrics.compute counted. A superseded send receipt cannot make
    the visible reachable denominator smaller than the registered n."""
    vdir, pid, ws = _workspace(tmp_path, sends=4, review=True)
    superseded_send = next(
        e for e in ws.events
        if e.get("kind") == "evidence"
        and (e.get("fields") or {}).get("to_alias", {}).get("value") == "c3")
    ws.add_evidence(
        "send c3 superseded", "correction:send:c3", DAY, DAY,
        "reported_by_source",
        fields={"supersedes": _field(superseded_send["id"],
                                     "correction:send:c3")})
    _reply(ws, "c3", reply_class="bounce")
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["n"] == 3
    assert row["denominator_unreachable"] == 0
    assert row["denominator_reachable"] == 3


def test_dry_run_send_receipts_do_not_count_in_denominator(tmp_path):
    """Selector regression guard: dry-run evidence carries the same field
    name as real sends but must never count as customer exposure."""
    vdir, pid, ws = _workspace(tmp_path, sends=2, review=True)
    _send(ws, "dry-run-contact", status="dry_run")
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["n"] == 2
    assert row["denominator_reachable"] == 2


def test_no_bounces_discloses_zero_not_absence(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, sends=3, review=True)
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["denominator_unreachable"] == 0
    assert row["denominator_reachable"] == 3


def test_malformed_join_fields_do_not_crash_bounce_context(tmp_path):
    vdir, pid, ws = _workspace(tmp_path, sends=3, review=True)
    # A malformed evidence row cannot be appended through the public
    # API; use an internal signed row so the chain stays intact while
    # canonical lifecycle verification marks the ledger untrusted.
    ws._append("result", proposal_id="missing", metric_value=0.5,
               source_id="bad", observed_at=date.today().isoformat(),
               known_at=date.today().isoformat())
    specs = _specs(pid)
    specs[0]["join_on"] = "to_alias"
    _write_registry(vdir, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    assert out["available"] is True
    assert out["ledger_untrusted"] is True
    assert out["ledger"]["chain_ok"] is True
    assert out["ledger"]["semantic_ok"] is False
    assert out["metrics"] == []
    assert out["summary"]["total"] == 0


def test_stop_rule_text_and_evidence_recency_disclosed(tmp_path):
    """The registry due() rule (power/stop date) is not the proposal's
    preregistered stop rule. Closing early is the operator's call —
    but only if they can SEE the literal stop rule text and how fresh
    the evidence is, so a protocol deviation is made knowingly."""
    vdir, pid, _ = _workspace(
        tmp_path, sends=3, review=True,
        stop_rule="stop after 20 delivered sends or 14 days after last send")
    _write_registry(vdir, _specs(pid))
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["stop_rule"] == \
        "stop after 20 delivered sends or 14 days after last send"
    assert "days_since_last_denominator_evidence" in row


def test_uninstrumented_predictions_are_visible_not_hidden(tmp_path):
    """A ledger with open reviewed predictions but no metrics registry
    is a measurement gap, not an absence of predictions. The scan must
    disclose them as uninstrumented — invisible predictions can't
    close, so they are learning debt."""
    vdir, pid, _ = _workspace(tmp_path, review=True)
    # deliberately NO v1-metrics.json
    out = scan(str(vdir), "v1", today="2026-11-28")
    assert out["available"] is True
    rows = [r for r in out["metrics"] if r.get("state") == "uninstrumented"]
    assert len(rows) == 1
    assert rows[0]["proposal_id"] == pid
    assert rows[0]["predicted_value"] == 0.2


def test_closed_proposals_not_reported_uninstrumented(tmp_path):
    vdir, pid, _ = _workspace(tmp_path, result=True)
    out = scan(str(vdir), "v1", today="2026-11-28")
    assert not [r for r in out["metrics"]
                if r.get("state") == "uninstrumented"]
    assert out["ledger"]["ok"] is True


def test_scan_rejects_invalid_venture_id(tmp_path):
    """`--venture` builds registry/ledger paths; separators must not
    escape the ventures dir."""
    from ops.learning_readiness import scan
    for bad in ("../escape", "..\\escape", "a/b", "x" * 65, "UPPER"):
        out = scan(str(tmp_path), bad)
        assert out["available"] is False
        assert "invalid venture id" in out["reason"]
        assert out["metrics"] == []


def _dependency_workspace(tmp_path, *, close_upstream=True,
                          mismatch=False):
    """Two-metric fixture: downstream denominator is exactly the
    upstream metric's numerator selector (or a nonmatching selector
    when mismatch=True)."""
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    ws = VentureWorkspace(str(vdir / "v1.jsonl"), "v1",
                          business_type="svc")
    premise = ws.add_evidence(
        "owners report missed follow-up", "premise:1", "2026-10-01",
        "2026-10-01", "observed")
    upstream = ws.draft_experiment(
        "callbacks produce replies", "reply_rate", 0.2, 10.0,
        "stop after 10 sends", ["do nothing"], [premise["id"]],
        what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    downstream = ws.draft_experiment(
        "human replies confirm the problem", "problem_confirm_rate", 0.5,
        10.0, "stop after 5 human replies", ["do nothing"],
        [premise["id"]],
        what_would_change="confirmation below 0.15",
        failure_modes=["few replies"],
        permissions_needed=[])
    _send(ws, "c0")
    for proposal in (upstream, downstream):
        ws.review_experiment(proposal["id"], "operator", approve=True,
                             approved_budget=10.0)
    if close_upstream:
        today = date.today().isoformat()
        ws.record_result(upstream["id"], 0.0, source_id="operator:close",
                         observed_at=today, known_at=today)
    shared_selector = {"kind": "evidence", "field": "reply_class",
                       "value": "human"}
    downstream_denominator = ({"kind": "evidence", "field": "reply_class",
                               "value": "autoresponder"}
                              if mismatch else dict(shared_selector))
    specs = [
        {"id": "reply_rate", "proposal_id": upstream["id"], "min_n": 1,
         "stop_after": "2026-12-20",
         "numerator": dict(shared_selector),
         "denominator": {"kind": "evidence", "field": "send_completed",
                         "value": "sent"},
         "join_on": "to_alias"},
        {"id": "problem_confirm_rate", "proposal_id": downstream["id"],
         "min_n": 2, "stop_after": "2026-12-25",
         "numerator": {"kind": "evidence", "field": "problem_confirmed",
                       "value": True},
         "denominator": downstream_denominator,
         "join_on": "to_alias"},
    ]
    _write_registry(vdir, specs)
    return vdir, upstream, downstream, ws


def test_dependency_discloses_closed_shared_selector_without_state_change(
        tmp_path):
    vdir, upstream, _downstream, _ws = _dependency_workspace(tmp_path)
    out = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in out["metrics"]
               if r["metric"] == "problem_confirm_rate")
    dep = row["dependency"]
    assert row["state"] == "maturing"
    assert row["n"] == 0
    assert dep["feeding_evidence_count"] == 0
    shared = dep["shared_with"]
    assert len(shared) == 1
    assert shared[0]["metric"] == "reply_rate"
    assert shared[0]["state"] == "closed"
    assert shared[0]["proposal_id"] == upstream["id"]
    assert shared[0]["k"] == 0
    assert shared[0]["selector_event_count"] == 0
    assert shared[0]["result_metric_value"] == 0.0
    assert "not a prediction of unattainability" in dep["note"]
    # The dependency contract is descriptive only: lifecycle state and
    # nearest-learning selection are unchanged by this context.
    assert "denominator_starved" not in row
    assert row["state"] != "denominator_starved"


def test_dependency_feeding_count_is_recomputed_when_late_reply_arrives(
        tmp_path):
    vdir, _upstream, _downstream, ws = _dependency_workspace(tmp_path)
    before = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in before["metrics"]
               if r["metric"] == "problem_confirm_rate")
    assert row["dependency"]["feeding_evidence_count"] == 0
    _reply(ws, "c0", reply_class="human")
    after = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in after["metrics"]
               if r["metric"] == "problem_confirm_rate")
    assert row["n"] == 1
    assert row["dependency"]["feeding_evidence_count"] == 1
    shared = row["dependency"]["shared_with"][0]
    assert shared["selector_event_count"] == 1
    assert shared["state"] == "closed"  # closure is historical, not a feed ban


def test_dependency_open_upstream_has_no_closed_upstream_claim(tmp_path):
    vdir, _upstream, _downstream, _ws = _dependency_workspace(
        tmp_path, close_upstream=False)
    out = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in out["metrics"]
               if r["metric"] == "problem_confirm_rate")
    shared = row["dependency"]["shared_with"][0]
    assert shared["state"] == "approved_pending"
    assert shared["result_metric_value"] is None


def test_dependency_selector_mismatch_has_empty_shared_with(tmp_path):
    vdir, _upstream, _downstream, _ws = _dependency_workspace(
        tmp_path, mismatch=True)
    out = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in out["metrics"]
               if r["metric"] == "problem_confirm_rate")
    assert row["dependency"]["shared_with"] == []
    assert row["dependency"]["feeding_evidence_count"] == 0
    assert "no other registry numerator" in row["dependency"]["note"]


def test_dependency_excludes_superseded_selector_evidence(tmp_path):
    vdir, _upstream, _downstream, ws = _dependency_workspace(tmp_path)
    reply = _reply(ws, "c0", reply_class="human")
    # Append-only correction: the replacement evidence supersedes the
    # original, so the original no longer counts for either selector.
    ws.add_evidence(
        "reply recoded as autoresponder", "reply:c0", DAY, DAY,
        "reported_by_source",
        fields={"reply_class": _field("autoresponder", "reply:c0"),
                "to_alias": _field("c0", "reply:c0"),
                "supersedes": _field(reply["id"], "operator:correction")})
    out = scan(str(vdir), "v1", today="2026-12-14")
    row = next(r for r in out["metrics"]
               if r["metric"] == "problem_confirm_rate")
    assert row["n"] == 0
    assert row["dependency"]["feeding_evidence_count"] == 0
    assert row["dependency"]["shared_with"][0]["selector_event_count"] == 0


def test_decision_report_dependency_disposition_is_bounded(tmp_path):
    from scripts.venture_decision_report import (
        metric_dependency_context, report)

    vdir, _upstream, _downstream, ws = _dependency_workspace(tmp_path)
    context = metric_dependency_context("v1", str(vdir))
    assert "problem_confirm_rate" in context
    md = report(ws.events, True, "v1", dependency_context=context)
    assert "denominator currently has 0 feeding events" in md
    assert "closed upstream metric(s) `reply_rate`" in md
    assert "does not authorize outreach" in md
    assert "waiting for late replies within the preregistered stop rule" in md
    assert "does not close or rewrite" in md
    assert "denominator_starved" not in md
    assert "separately approving a new upstream evidence-collection" in md


def test_decision_report_open_dependency_uses_original_recommendation(
        tmp_path):
    from scripts.venture_decision_report import (
        metric_dependency_context, report)

    vdir, _upstream, _downstream, ws = _dependency_workspace(
        tmp_path, close_upstream=False)
    context = metric_dependency_context("v1", str(vdir))
    md = report(ws.events, True, "v1", dependency_context=context)
    assert "denominator currently has 0 feeding events" not in md
    assert "operator executes approved problem_confirm_rate experiment" in md


def test_dependency_context_scan_failure_is_explicit_not_empty_proof(
        tmp_path):
    from scripts.venture_decision_report import metric_dependency_context

    context = metric_dependency_context("v1", str(tmp_path))
    assert "_scan_error" in context
    assert context != {}
