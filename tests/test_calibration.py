"""calibration-v1: same-day verification must never merge with
forward-window prediction when the machine assesses itself."""
import json

from ops.calibration import scan


def _write(tmp_path, venture, rows):
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    (vdir / f"{venture}.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return vdir


def _pair(pid="p1", pred=0.5, real=0.6, created="2026-11-01T10:00:00+00:00",
          observed="2026-11-01T10:05:00+00:00"):
    return [
        {"kind": "venture", "id": "g", "venture_id": "v",
         "business_type": "svc"},
        {"kind": "proposal", "id": pid, "metric": "m1",
         "predicted_value": pred, "created_at": created},
        {"kind": "result", "proposal_id": pid, "metric_value": real,
         "observed_at": observed,
         "created_at": observed},
    ]


def test_same_minute_closure_is_verification_not_forecast(tmp_path):
    vdir = _write(tmp_path, "v1", _pair())
    out = scan(vdir)
    assert out["available"] and out["mutates"] is False
    p = out["pairs"][0]
    assert p["classification"] == "same_day_verification"
    assert p["signed_error"] == 0.1
    assert out["summary"]["forward_window"] == 0
    assert out["summary"]["mae_forward_window"] is None  # never invented
    assert out["summary"]["mae_same_day_verification"] == 0.1


def test_multiweek_separation_is_forward_window(tmp_path):
    vdir = _write(tmp_path, "v1", _pair(
        created="2026-11-01T10:00:00+00:00",
        observed="2026-11-20T10:00:00+00:00"))
    out = scan(vdir)
    assert out["pairs"][0]["classification"] == "forward_window"
    assert out["summary"]["mae_forward_window"] == 0.1


def test_boundary_at_24h(tmp_path):
    vdir = _write(tmp_path, "v1", _pair(
        created="2026-11-01T10:00:00+00:00",
        observed="2026-11-02T09:59:00+00:00"))
    out = scan(vdir)
    assert out["pairs"][0]["classification"] == "same_day_verification"
    vdir2 = _write(tmp_path, "v2", _pair(
        pid="p2", created="2026-11-01T10:00:00+00:00",
        observed="2026-11-02T10:00:00+00:00"))
    out2 = scan(vdir2)
    classes = {p["venture"]: p["classification"] for p in out2["pairs"]}
    assert classes["v2"] == "forward_window"


def test_missing_timestamps_unverifiable(tmp_path):
    rows = _pair()
    del rows[1]["created_at"]
    vdir = _write(tmp_path, "v1", rows)
    out = scan(vdir)
    assert out["pairs"][0]["classification"] == "unverifiable_order"


def test_classes_never_merge_statistics(tmp_path):
    _write(tmp_path, "v1", _pair(pred=0.5, real=1.0))   # same-day, err .5
    vdir = _write(tmp_path, "v2", _pair(
        pid="p2", pred=0.5, real=0.5,
        created="2026-11-01T10:00:00+00:00",
        observed="2026-11-05T10:00:00+00:00"))            # forward, err 0
    out = scan(vdir)
    s = out["summary"]
    assert s["mae_same_day_verification"] == 0.5
    assert s["mae_forward_window"] == 0.0
    # a merged statistic would read 0.25 — must not exist anywhere
    assert "mae" not in s


def test_empty_dir_reports_unavailable_or_empty(tmp_path):
    out = scan(tmp_path / "nope")
    assert out["available"] is False
    assert out["mutates"] is False


def test_nonfinite_pairs_excluded_from_error_stats(tmp_path):
    _write(tmp_path, "v1", _pair(pred=float("nan"), real=0.6))
    _write(tmp_path, "v2", _pair(pid="p2", pred=0.5,
                                 real=float("inf")))
    _write(tmp_path, "v3", _pair(pid="p3", pred=0.5, real=0.9))
    out = scan(tmp_path / "ventures")
    s = out["summary"]
    # non-finite values carry no error — excluded, never averaged in
    for p in out["pairs"]:
        assert ("abs_error" in p) == (p["proposal_id"] == "p3")
    assert s["mae_same_day_verification"] == 0.4  # v3 only, not NaN
    import math as _m
    for k, v in s.items():
        if k.startswith("mae_") and v is not None:
            assert _m.isfinite(v)
