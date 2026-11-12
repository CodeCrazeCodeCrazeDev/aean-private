"""weekly_report marketplace section — render-level coverage."""
from types import SimpleNamespace

from scripts.weekly_report import render


def _data(marketplace):
    view = SimpleNamespace(
        summary=lambda: {"venture_id": "v", "chain_ok": True,
                         "chain_checked": 1, "unknown_bases": []},
        proposals=lambda: [], warnings=[])
    return {"view": view, "registry": [],
            "recs": {"computed": {}, "cards": []},
            "pending": [], "spend": 0.0, "op_minutes": 0.0,
            "contacts": {}, "marketplace": marketplace,
            "args": SimpleNamespace()}


def test_marketplace_section_renders_health():
    md = render(_data({
        "present": True,
        "packages_by_state": {"draft": 1, "listed": 2},
        "claims_invalidating": 3,
        "listed_with_stale_deps": [{"package": "pkg-a@v1"}],
        "work_orders_by_state": {"quoted": 1},
        "quotes_by_status": {"issued": 2},
        "disputes": {"open": 1}}))
    assert "## Marketplace" in md
    assert "draft 1" in md and "listed 2" in md
    assert "3 invalidating claims" in md
    assert "pkg-a@v1" in md and "quoted 1" in md
    assert "issued 2" in md and "open disputes: 1" in md


def test_marketplace_section_absent_catalog():
    md = render(_data({"present": False, "skipped": "x"}))
    assert "## Marketplace" in md and "- no catalog" in md
