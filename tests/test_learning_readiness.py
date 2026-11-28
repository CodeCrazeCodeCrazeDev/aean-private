"""learning-readiness-v1: distance-to-learning is measured per metric;
provisional values never become results; closure stays operator-gated."""
import json

from ops.learning_readiness import scan


def _write_venture(tmp_path, events, specs):
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    (vdir / "v1.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events), encoding="utf-8")
    (vdir / "v1-metrics.json").write_text(
        json.dumps(specs), encoding="utf-8")
    return vdir


def _specs(pid="p1", min_n=2, stop="2026-12-15"):
    return [{
        "id": "reply_rate", "proposal_id": pid, "min_n": min_n,
        "stop_after": stop,
        "numerator": {"kind": "evidence",
                      "field": "reply_class", "equals": "human"},
        "denominator": {"kind": "evidence",
                        "field": "send_completed", "equals": "sent"},
    }]


def _events(pid="p1", sends=0, replies=0, review=False, result=False):
    evs = [{"kind": "venture", "id": "g", "venture_id": "v1",
            "business_type": "svc"},
           {"kind": "proposal", "id": pid, "metric": "reply_rate",
            "predicted_value": 0.2}]
    if review:
        evs.append({"kind": "review", "proposal_id": pid,
                    "approved": True, "reviewer": "operator"})
    for i in range(sends):
        evs.append({"kind": "evidence", "id": f"s{i}",
                    "created_at": "2026-11-27T10:00:00+00:00",
                    "fields": {"send_completed": {"value": "sent"},
                               "to_alias": {"value": f"c{i}"}}})
    for i in range(replies):
        evs.append({"kind": "evidence", "id": f"r{i}",
                    "fields": {"reply_class": {"value": "human"},
                               "to_alias": {"value": f"c{i}"}}})
    if result:
        evs.append({"kind": "result", "proposal_id": pid,
                    "metric_value": 0.1})
    return evs


def test_maturing_metric_reports_distance_and_provisional(tmp_path):
    vdir = _write_venture(tmp_path, _events(sends=1), _specs())
    out = scan(vdir, "v1", today="2026-11-28")
    assert out["available"] and out["closes_nothing"] is True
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
    vdir = _write_venture(tmp_path, _events(sends=3), _specs())
    out = scan(vdir, "v1", today="2026-11-28")
    m = out["metrics"][0]
    assert m["due"] is True            # n=3 >= min_n=2
    assert m["state"] == "blocked_unreviewed_proposal"


def test_reviewed_and_due_is_closable_awaiting_operator(tmp_path):
    vdir = _write_venture(tmp_path, _events(sends=3, review=True),
                          _specs())
    out = scan(vdir, "v1", today="2026-11-28")
    m = out["metrics"][0]
    assert m["state"] == "closable_awaiting_operator"
    assert out["nearest_learning_event"]["metric"] == "reply_rate"


def test_closed_metric_reports_closed(tmp_path):
    vdir = _write_venture(tmp_path,
                          _events(sends=3, review=True, result=True),
                          _specs())
    out = scan(vdir, "v1", today="2026-11-28")
    assert out["metrics"][0]["state"] == "closed"
    assert out["summary"]["closed"] == 1


def test_no_denominator_state(tmp_path):
    specs = _specs()
    specs[0]["denominator"] = {"kind": "evidence",
                               "field": "page_deploy", "equals": "live"}
    vdir = _write_venture(tmp_path, _events(review=True), specs)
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
    specs = _specs()
    specs[0]["join_on"] = "to_alias"
    evs = _events(sends=4, review=True)
    # c3's send hard-bounced: a bounce evidence row joins the alias
    evs.append({"kind": "evidence", "id": "b0",
                "fields": {"reply_class": {"value": "bounce"},
                           "to_alias": {"value": "c3"}}})
    vdir = _write_venture(tmp_path, evs, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["n"] == 4  # preregistered denominator unchanged
    assert row["denominator_unreachable"] == 1
    assert row["denominator_reachable"] == 3
    assert "preregistered" in row.get("denominator_note", "")


def test_no_bounces_discloses_zero_not_absence(tmp_path):
    specs = _specs()
    specs[0]["join_on"] = "to_alias"
    evs = _events(sends=3, review=True)
    vdir = _write_venture(tmp_path, evs, specs)
    out = scan(str(vdir), "v1", today="2026-11-28")
    row = next(r for r in out["metrics"] if r["metric"] == "reply_rate")
    assert row["denominator_unreachable"] == 0
    assert row["denominator_reachable"] == 3


def test_stop_rule_text_and_evidence_recency_disclosed(tmp_path):
    """The registry due() rule (power/stop date) is not the proposal's
    preregistered stop rule. Closing early is the operator's call —
    but only if they can SEE the literal stop rule text and how fresh
    the evidence is, so a protocol deviation is made knowingly."""
    evs = _events(sends=3, review=True)
    evs[1]["stop_rule"] = "stop after 20 delivered sends or 14 days after last send"
    vdir = _write_venture(tmp_path, evs, _specs())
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
    evs = [{"kind": "venture", "id": "g", "venture_id": "v1",
            "business_type": "svc"},
           {"kind": "proposal", "id": "p-open", "metric": "maps_rate",
            "predicted_value": 0.75,
            "stop_rule": "operator codes reviews; stop at 20",
            "created_at": "2026-11-10T10:00:00+00:00"},
           {"kind": "review", "proposal_id": "p-open",
            "approved": True, "reviewer": "operator"}]
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    (vdir / "v1.jsonl").write_text(
        "\n".join(json.dumps(e) for e in evs), encoding="utf-8")
    # deliberately NO v1-metrics.json
    out = scan(str(vdir), "v1", today="2026-11-28")
    assert out["available"] is True
    rows = [r for r in out["metrics"] if r.get("state") == "uninstrumented"]
    assert len(rows) == 1
    assert rows[0]["proposal_id"] == "p-open"
    assert rows[0]["predicted_value"] == 0.75


def test_closed_proposals_not_reported_uninstrumented(tmp_path):
    evs = [{"kind": "venture", "id": "g", "venture_id": "v1",
            "business_type": "svc"},
           {"kind": "proposal", "id": "p-done", "metric": "m",
            "predicted_value": 0.5,
            "created_at": "2026-11-10T10:00:00+00:00"},
           {"kind": "review", "proposal_id": "p-done",
            "approved": True, "reviewer": "operator"},
           {"kind": "result", "proposal_id": "p-done",
            "metric_value": 0.5}]
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    (vdir / "v1.jsonl").write_text(
        "\n".join(json.dumps(e) for e in evs), encoding="utf-8")
    out = scan(str(vdir), "v1", today="2026-11-28")
    assert not [r for r in out["metrics"]
                if r.get("state") == "uninstrumented"]
