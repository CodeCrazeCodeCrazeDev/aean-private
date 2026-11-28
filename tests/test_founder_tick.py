"""founder-tick-v1: the card layer must survive malformed ledger
shapes — a result missing metric_value, a non-dict reply_class
field, an id-less proposal — same render-don't-crash contract as
ops/ledger_read."""
from ops.founder_tick import tick
from ops.ledger_read import LedgerView

GENESIS = {"kind": "venture", "id": "g0", "venture_id": "v",
           "business_type": "svc"}


def _view(events):
    return LedgerView(path="t", events=[GENESIS] + events,
                      chain={"ok": True, "checked": len(events) + 1})


def _spec(pid="p-1"):
    return {"id": "reply_rate", "proposal_id": pid,
            "numerator": {"field": "reply_class", "value": "human"},
            "weaken_below": 0.05, "support_above": 0.30,
            "min_n": 10, "stop_after": "2099-01-01"}


def test_result_missing_metric_value_no_crash():
    """A closed result lacking metric_value is legal (same class as
    the ledger_read/decision_spine fix) — no KeyError, no card."""
    view = _view([
        {"kind": "proposal", "id": "p-1", "predicted_value": 0.4},
        {"kind": "review", "id": "r1", "proposal_id": "p-1",
         "approved": True},
        {"kind": "result", "id": "res1", "proposal_id": "p-1"},
    ])
    out = tick({"ledger": view, "registry": [_spec()],
                "today": "2026-01-01"})
    kinds = [c["kind"] for c in out["cards"]]
    assert "iterate_or_pivot" not in kinds


def test_result_string_metric_value_no_typeerror():
    """A non-numeric metric_value must not TypeError the comparison."""
    view = _view([
        {"kind": "proposal", "id": "p-1", "predicted_value": 0.4},
        {"kind": "result", "id": "res1", "proposal_id": "p-1",
         "metric_value": "unclear"},
    ])
    out = tick({"ledger": view, "registry": [_spec()],
                "today": "2026-01-01"})
    assert isinstance(out["cards"], list)


def test_non_dict_reply_class_field_no_crash():
    """fields.reply_class as a bare string must not AttributeError
    the opt-out scan."""
    view = _view([
        {"kind": "evidence", "id": "e1",
         "fields": {"reply_class": "opt_out"}},
        {"kind": "evidence", "id": "e2",
         "fields": {"reply_class": "opt_out"}},
    ])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01"})
    # string fields are NOT counted as opt-outs either
    assert "pause_sends" not in [c["kind"] for c in out["cards"]]


def test_real_opt_outs_still_pause():
    view = _view([
        {"kind": "evidence", "id": "e1",
         "fields": {"reply_class": {"value": "opt_out"}}},
        {"kind": "evidence", "id": "e2",
         "fields": {"reply_class": {"value": "opt_out"}}},
    ])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01"})
    card = next(c for c in out["cards"] if c["kind"] == "pause_sends")
    assert card["evidence_ids"] == ["e1", "e2"]


def test_idless_proposal_matches_nothing():
    """proposals() must not crash on an id-less event, and must not
    attach an event missing proposal_id to it (None == None)."""
    view = _view([
        {"kind": "proposal", "text": "no id"},
        {"kind": "review", "id": "r1", "approved": True},
        {"kind": "result", "id": "res1", "metric_value": 0.9},
    ])
    props = view.proposals()
    assert len(props) == 1 and props[0].state == "drafted"
    assert props[0].review is None and props[0].result is None
    out = tick({"ledger": view, "registry": [_spec("p-x")],
                "today": "2026-01-01"})
    assert any(c["kind"] == "registry_gap" for c in out["cards"])


def _sprint(**kw):
    doc = {
        "counts": {"contacted_aliases": 1, "replied_aliases": 1,
                   "uncoded_replies": 0, "interviews_completed": 0,
                   "problem_confirming_interviews": 0,
                   "strong_commitments_after_problem_confirm": 0},
        "input_quality": {"uncoded_reply_aliases": [],
                          "reply_without_send_aliases": [],
                          "ambiguous_reply_aliases": [],
                          "ignored_send_evidence_ids": [],
                          "ignored_reply_evidence_ids": [],
                          "unclear_counts": {}},
        "horizon": {"due": False, "contacted_target": 20,
                    "reasons": []},
        "decision_rule": {"recommendation": "collecting_evidence",
                          "triggered_stop_screens": []},
    }
    for key, value in kw.items():
        doc[key].update(value)
    return doc


def test_validation_uncoded_reply_card_is_operator_action_not_inference():
    view = _view([])
    sprint = _sprint(counts={"uncoded_replies": 1},
                     input_quality={"uncoded_reply_aliases": ["c01"]})
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "validation_sprint": sprint})
    card = next(c for c in out["cards"]
                if c["kind"] == "validation_uncoded")
    assert card["priority"] == 1
    assert card["aliases"] == ["c01"]
    assert "does not infer customer content" in card["detail"]


def test_validation_input_quality_card_surfaces_orphans_and_ambiguity():
    view = _view([])
    sprint = _sprint(
        input_quality={"reply_without_send_aliases": ["c99"],
                       "ambiguous_reply_aliases": ["c01"],
                       "ignored_send_evidence_ids": ["s1"]})
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "validation_sprint": sprint})
    card = next(c for c in out["cards"]
                if c["kind"] == "validation_input_quality")
    assert card["priority"] == 2
    assert "c99" in card["detail"] and "c01" in card["detail"]
    assert "missing a usable alias" in card["detail"]
    assert "does not edit or delete history" in card["detail"]


def test_validation_horizon_card_is_measurement_not_decision():
    view = _view([])
    sprint = _sprint(
        counts={"contacted_aliases": 20, "interviews_completed": 2,
                "problem_confirming_interviews": 1},
        horizon={"due": True, "contacted_target": 20,
                 "reasons": ["20 contacted"]},
        decision_rule={"recommendation": "stop_or_change_segment",
                       "triggered_stop_screens": ["weak_access_or_weak_pain"]},
        input_quality={"unclear_counts": {"commitment_type": 2}})
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "validation_sprint": sprint})
    card = next(c for c in out["cards"]
                if c["kind"] == "validation_horizon")
    assert card["priority"] == 1
    assert "20/20" in card["detail"]
    assert "weak_access_or_weak_pain" in card["detail"]
    assert "commitment_type=2" in card["detail"]
    assert "not permission" in card["detail"]


def test_validation_sprint_collecting_without_quality_issues_emits_no_card():
    view = _view([])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "validation_sprint": _sprint()})
    assert not [c for c in out["cards"]
                if c["kind"].startswith("validation_")]
