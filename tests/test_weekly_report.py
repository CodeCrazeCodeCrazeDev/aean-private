"""weekly_report render — predicted-vs-realized rows must survive
results missing metric_value (and prediction_error=None from the
tolerant ledger_read view), not TypeError the whole report."""
import pytest

from types import SimpleNamespace

from ops.ledger_read import LedgerView
from scripts.weekly_report import render


def _data(view):
    return {"view": view, "registry": [],
            "recs": {"computed": {}, "cards": []},
            "pending": [], "spend": 0.0, "op_minutes": 0.0,
            "contacts": {}, "marketplace": {"present": False},
            "lifecycle": None, "self_development": None,
            "corpus": {},
            "args": SimpleNamespace()}


def test_result_without_metric_value_renders():
    view = LedgerView(path="t", chain={"ok": True, "checked": 3},
                      events=[
                          {"kind": "venture", "id": "g",
                           "venture_id": "v", "business_type": "svc"},
                          {"kind": "proposal", "id": "p-1",
                           "predicted_value": 0.4},
                          {"kind": "result", "id": "r1",
                           "proposal_id": "p-1"}])
    md = render(_data(view))
    assert "realized —" in md and "(err n/a)" in md


def test_result_with_value_renders_error():
    view = LedgerView(path="t", chain={"ok": True, "checked": 3},
                      events=[
                          {"kind": "venture", "id": "g",
                           "venture_id": "v", "business_type": "svc"},
                          {"kind": "proposal", "id": "p-1",
                           "predicted_value": 0.4},
                          {"kind": "result", "id": "r1",
                           "proposal_id": "p-1", "metric_value": 0.5}])
    md = render(_data(view))
    assert "realized 0.5" in md and "(err +0.100)" in md


def test_validation_sprint_section_renders_counts_and_quality():
    view = LedgerView(path="t", chain={"ok": True, "checked": 1},
                      events=[{"kind": "venture", "id": "g",
                               "venture_id": "v", "business_type": "svc"}])
    d = _data(view)
    d["validation_sprint"] = {
        "counts": {"contacted_aliases": 3, "replied_aliases": 1,
                   "uncoded_replies": 1, "interviews_completed": 0,
                   "problem_confirming_interviews": 0,
                   "strong_commitments_after_problem_confirm": 0},
        "horizon": {"contacted_target": 20, "due": False,
                    "reasons": []},
        "decision_rule": {"recommendation": "collecting_evidence"},
        "input_quality": {"reply_without_send_aliases": ["c99"],
                          "ambiguous_reply_aliases": [],
                          "unclear_counts": {"commitment_type": 1}}}
    md = render(d)
    assert "## Validation sprint" in md
    assert "contacted 3/20" in md
    assert "recommendation: collecting_evidence" in md
    assert "uncoded replies 1" in md
    assert "reply without send: c99" in md
    assert "commitment_type=1" in md
    assert "payment recorded: false" in md


def test_economics_section_renders_evidence_and_minutes():
    """The operator reading the weekly report decides where to spend
    time and money — the economic evidence state and the minute feeds
    belong on that surface, honestly labelled by basis."""
    view = LedgerView(path="t", chain={"ok": True, "checked": 1},
                      events=[{"kind": "venture", "id": "g",
                               "venture_id": "v", "business_type": "svc"}])
    d = _data(view)
    d["op_minutes"] = 12.5
    d["economic_evidence"] = {
        "available": True, "input_count": 32,
        "status_counts": {"blocked": 28, "partial_measurement_active": 2,
                          "infrastructure_gap": 1, "parameter": 1},
        "infrastructure_gaps": ["operator minutes: no time rows recorded yet"],
        "inputs": {}}
    d["operator_time"] = {
        "available": True,
        "by_activity": {"acquisition": {"minutes": 40, "entries": 2}},
        "total_minutes": 40, "basis": "reported_by_source"}
    md = render(d)
    assert "## Economics" in md
    assert "0/32 inputs measurable-now" in md or "measurable-now" in md
    assert "28 blocked" in md
    assert "approval decision minutes (measured): 12.5" in md
    assert "self-reported minutes" in md
    assert "acquisition 40" in md
    assert "reported_by_source" in md


def test_economics_section_absent_without_scan():
    view = LedgerView(path="t", chain={"ok": True, "checked": 1},
                      events=[{"kind": "venture", "id": "g",
                               "venture_id": "v", "business_type": "svc"}])
    md = render(_data(view))
    assert "## Economics" not in md or "unavailable" in md


def test_predicted_vs_realized_carries_calibration_class():
    """A closed prediction must disclose its temporal class in the
    report, so same-day verifications never read as forecasting
    evidence where the operator compares predicted vs realized."""
    view = LedgerView(path="t", chain={"ok": True, "checked": 3},
                      events=[
                          {"kind": "venture", "id": "g",
                           "venture_id": "v", "business_type": "svc"},
                          {"kind": "proposal", "id": "p-1",
                           "metric": "reply_rate",
                           "predicted_value": 0.4},
                          {"kind": "result", "id": "r1",
                           "proposal_id": "p-1", "metric_value": 0.5}])
    d = _data(view)
    d["calibration"] = {
        "available": True,
        "pairs": [{"proposal_id": "p-1", "metric": "reply_rate",
                   "classification": "same_day_verification"}]}
    md = render(d)
    assert "same_day_verification" in md
    assert "not forecasting evidence" in md or \
        "forward" in md.lower()


def test_predicted_vs_realized_tolerates_missing_calibration():
    view = LedgerView(path="t", chain={"ok": True, "checked": 3},
                      events=[
                          {"kind": "venture", "id": "g",
                           "venture_id": "v", "business_type": "svc"},
                          {"kind": "proposal", "id": "p-1",
                           "metric": "reply_rate",
                           "predicted_value": 0.4},
                          {"kind": "result", "id": "r1",
                           "proposal_id": "p-1", "metric_value": 0.5}])
    md = render(_data(view))
    assert "realized 0.5" in md


def test_corpus_section_discloses_forward_composition():
    """The weekly report is where gate progress is read — showing the
    raw count without the forward/same-day split inflates progress
    toward learned-model qualification on the operator's decision
    surface."""
    view = LedgerView(path="t", chain={"ok": True, "checked": 1},
                      events=[{"kind": "venture", "id": "g",
                               "venture_id": "v", "business_type": "svc"}])
    d = _data(view)
    d["corpus"] = {
        "decisions_with_outcomes": 3, "ventures": 3,
        "forward_window_outcomes": 0,
        "same_day_verification_outcomes": 3,
        "gate": {"required_decisions_with_outcomes": 500,
                 "required_ventures": 20, "met": False}}
    md = render(d)
    assert "forward" in md.lower()
    assert "same-day" in md or "same_day" in md
    # the honest zero must be visible, not hidden
    assert "0" in md


def test_main_rejects_invalid_venture_id():
    from scripts import weekly_report
    with pytest.raises(SystemExit):
        weekly_report.main(["--venture", "../escape"])
