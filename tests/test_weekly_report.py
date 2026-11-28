"""weekly_report render — predicted-vs-realized rows must survive
results missing metric_value (and prediction_error=None from the
tolerant ledger_read view), not TypeError the whole report."""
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
