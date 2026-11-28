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
