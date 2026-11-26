"""weekly_report venture-lifecycle section — render-level coverage."""
from types import SimpleNamespace

from scripts.weekly_report import render


def _data(lifecycle):
    view = SimpleNamespace(
        summary=lambda: {"venture_id": "v", "chain_ok": True,
                         "chain_checked": 1, "unknown_bases": []},
        proposals=lambda: [], warnings=[])
    return {"view": view, "registry": [],
            "recs": {"computed": {}, "cards": []},
            "pending": [], "spend": 0.0, "op_minutes": 0.0,
            "contacts": {}, "marketplace": {"present": False},
            "lifecycle": lifecycle,
            "args": SimpleNamespace()}


def _lc():
    return {"position": "validate",
            "next_step": "validate exit gate (operator-verified): g",
            "stages": {s: {"coverage": "records_present"} for s in
                       ("discover", "create", "validate")}
            | {"operate": {"coverage": "no_kernel_view"},
               "manage": {"coverage": "no_records"}},
            "contract_errors": []}


def test_lifecycle_section_renders_position_and_stages():
    md = render(_data(_lc()))
    assert "## Venture lifecycle" in md
    assert "position: **validate**" in md
    assert "next: validate exit gate" in md
    assert "- discover: records_present" in md
    assert "- operate: no_kernel_view" in md
    assert "- manage: no_records" in md


def test_lifecycle_section_absent_projection():
    md = render(_data(None))
    assert "## Venture lifecycle" in md
    assert "- projection unavailable" in md


def test_self_development_section_renders():
    d = _data(None)
    d["self_development"] = {"agenda": [
        {"id": "x", "priority": "p1", "summary": "top item",
         "what_would_change_it": "do the thing"}]}
    md = render(d)
    assert "## Self-development" in md
    assert "[p1] top item" in md
    assert "do the thing" in md


def test_self_development_section_empty():
    d = _data(None)
    md = render(d)
    assert "## Self-development" in md
    assert "no agenda items" in md
