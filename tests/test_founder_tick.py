"""founder-tick-v1: the card layer must survive malformed ledger
shapes — a result missing metric_value, a non-dict reply_class
field, an id-less proposal — same render-don't-crash contract as
ops/ledger_read."""
import pytest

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


def test_non_dict_fields_container_no_crash():
    """Malformed `fields` values are diagnostic rows, not trusted
    evidence for the opt-out scan."""
    view = _view([
        {"kind": "evidence", "id": "e1", "fields": []},
        {"kind": "evidence", "id": "e2", "fields": []},
    ])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01"})
    assert "pause_sends" not in [c["kind"] for c in out["cards"]]


def test_untrusted_ledger_suppresses_ledger_derived_cards():
    view = _view([
        {"kind": "proposal", "id": "p-1", "predicted_value": 0.4},
        {"kind": "evidence", "id": "e1",
         "fields": {"reply_class": {"value": "opt_out"}}},
        {"kind": "evidence", "id": "e2",
         "fields": {"reply_class": {"value": "opt_out"}}},
    ])
    view.semantic_verified = False
    view.verification_error = "result missing proposal"

    out = tick({"ledger": view, "registry": [_spec()],
                "contacts": {"eligible": 3}, "today": "2026-01-01"})
    kinds = [c["kind"] for c in out["cards"]]
    assert kinds == ["ledger_untrusted"]
    assert out["cards"][0]["verification_error"] == \
        "result missing proposal"
    assert out["computed"] == {}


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


def _readiness(metric_state, **kw):
    m = {"metric": "reply_rate", "state": metric_state, "n": 8,
         "min_n": 10, "days_to_stop": 5, "predicted_value": 0.2,
         "n_short_of_registered_minimum": 2, "stop_after": "2026-01-06",
         "provisional_value": 0.0, "provisional_error": -0.2}
    m.update(kw)
    return {"available": True, "metrics": [m],
            "nearest_learning_event": m,
            "summary": {"total": 1, "closed": 0}}


def test_learning_card_when_metric_closable():
    """A metric that is due + reviewed + has a denominator is a learning
    event one operator command away — the operator should see that at
    the same priority as other action-ready measurement."""
    view = _view([])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "learning_readiness": _readiness("closable_awaiting_operator")})
    card = next((c for c in out["cards"]
                 if c["kind"] == "learning_closable"), None)
    assert card is not None
    assert card["priority"] == 1
    assert "reply_rate" in card["title"]
    assert "venture_metric_close" in card["detail"]
    assert "never a result" in card["detail"] or "provisional" in card["detail"]


def test_learning_early_warning_when_stop_approaching_underpowered():
    view = _view([])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "learning_readiness": _readiness("maturing")})
    card = next((c for c in out["cards"]
                 if c["kind"] == "learning_window"), None)
    assert card is not None
    assert card["priority"] == 2
    assert "5" in card["detail"]  # days to stop


def test_no_learning_card_for_unreviewed_proposals():
    """blocked_unreviewed is already covered by the review_experiment
    card — duplicating it as a learning card would be noise."""
    view = _view([])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "learning_readiness": _readiness("blocked_unreviewed_proposal")})
    assert not any(c["kind"].startswith("learning")
                   for c in out["cards"])


def test_no_learning_card_when_maturing_with_time():
    view = _view([])
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "learning_readiness": _readiness("maturing", days_to_stop=30)})
    assert not any(c["kind"] == "learning_window" for c in out["cards"])


def test_main_rejects_invalid_venture_id():
    from scripts import founder_tick
    with pytest.raises(SystemExit):
        founder_tick.main(["--venture", "../escape"])


def test_learning_window_closed_dependency_caveat_is_bounded():
    view = _view([])
    dep = {"feeding_evidence_count": 0,
           "shared_with": [{"metric": "reply_rate", "state": "closed"}]}
    readiness = _readiness("maturing", metric="problem_confirm_rate",
                           dependency=dep)
    out = tick({"ledger": view, "registry": [], "today": "2026-01-01",
                "learning_readiness": readiness})
    card = next(c for c in out["cards"] if c["kind"] == "learning_window")
    assert "closed metric(s) reply_rate" in card["detail"]
    assert "does not prevent future evidence" in card["detail"]
    assert "separately approval-gated" in card["detail"]
    assert "denominator_starved" not in card["detail"]


def test_continue_experiment_closed_dependency_does_not_recommend_more_action():
    view = _view([
        {"kind": "proposal", "id": "p-cond", "metric": "problem_confirm_rate",
         "predicted_value": 0.5},
        {"kind": "review", "id": "r-cond", "proposal_id": "p-cond",
         "approved": True},
    ])
    spec = _spec("p-cond")
    spec["id"] = "problem_confirm_rate"
    dep = {"feeding_evidence_count": 0,
           "shared_with": [{"metric": "reply_rate", "state": "closed"}]}
    readiness = _readiness("maturing", metric="problem_confirm_rate",
                           dependency=dep)
    out = tick({"ledger": view, "registry": [spec], "today": "2026-01-01",
                "learning_readiness": readiness})
    card = next(c for c in out["cards"] if c["kind"] == "continue_experiment")
    assert "next VoI-positive move" not in card["detail"]
    assert "passive waiting does not create new evidence" in card["detail"]
    assert "separately approving upstream evidence collection" in card["detail"]
    assert "this card does none of those" in card["detail"]
