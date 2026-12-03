"""calibration-v1: same-day verification must never merge with
forward-window prediction when the machine assesses itself."""
import json

from aean.memory import VentureWorkspace
from ops.calibration import scan


def _write(tmp_path, venture, rows):
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    (vdir / f"{venture}.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return vdir


def _event(kind, created, previous=None, **kw):
    event = {"kind": kind, "created_at": created,
             "previous_hash": previous, **kw}
    body = {k: v for k, v in event.items()
            if k not in ("id", "hash")}
    event["id"] = VentureWorkspace._hash(body)[:16]
    event["hash"] = VentureWorkspace._hash(
        {k: v for k, v in event.items() if k != "hash"})
    return event


def _pair(venture="v1", pred=0.5, real=0.6,
          created="2026-11-01T10:00:00+00:00",
          observed="2026-11-01T10:05:00+00:00"):
    observed_day = observed[:10]
    rows = [_event("venture", created, venture_id=venture,
                   business_type="svc", basis="operator_input")]
    evidence = _event(
        "evidence", created, rows[-1]["hash"], claim="observed demand",
        source_id="src", basis="observed", observed_at="2026-10-01",
        known_at="2026-10-01", fields={})
    proposal = _event(
        "proposal", created, evidence["hash"], hypothesis="metric moves",
        metric="m1", stop_rule="stop", predicted_value=pred,
        cost_cap=0.0, evidence_ids=[evidence["id"]],
        alternatives=["defer"], basis="draft",
        permissions_needed=["manual_operator_execution"])
    review = _event(
        "review", created, proposal["hash"],
        proposal_id=proposal["id"], reviewer="operator", approved=True,
        approved_budget=0.0, basis="operator_input")
    result = _event(
        "result", observed, review["hash"], proposal_id=proposal["id"],
        metric="m1", metric_value=real, source_id="src",
        basis="observed", observed_at=observed_day,
        known_at=observed_day)
    return rows + [evidence, proposal, review, result]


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


def test_forward_window_requires_verifiable_observation_day(tmp_path):
    """Canonical observed_at is day-granular: a next-day result is only
    a same-day verification bound; two clear days makes the >=24h floor
    verifiable."""
    vdir = _write(tmp_path, "v1", _pair(
        created="2026-11-01T10:00:00+00:00",
        observed="2026-11-02T10:00:00+00:00"))
    out = scan(vdir)
    assert out["pairs"][0]["classification"] == "same_day_verification"
    vdir2 = _write(tmp_path, "v2", _pair(
        venture="v2",
        created="2026-11-01T10:00:00+00:00",
        observed="2026-11-03T10:00:00+00:00"))
    out2 = scan(vdir2)
    classes = {p["venture"]: p["classification"] for p in out2["pairs"]}
    assert classes["v2"] == "forward_window"


def test_missing_timestamps_make_ledger_untrusted(tmp_path):
    rows = _pair()
    del rows[1]["created_at"]
    vdir = _write(tmp_path, "v1", rows)
    out = scan(vdir)
    assert out["pairs"] == []
    assert out["ledgers_seen"] == 1
    assert out["ledgers_scanned"] == 0
    assert out["untrusted_ledgers"][0]["semantic_ok"] is False


def test_classes_never_merge_statistics(tmp_path):
    _write(tmp_path, "v1", _pair(pred=0.5, real=1.0))   # same-day, err .5
    vdir = _write(tmp_path, "v2", _pair(
        venture="v2", pred=0.5, real=0.5,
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


def test_nonfinite_pairs_make_ledgers_untrusted(tmp_path):
    bad_pred = _pair()
    bad_pred[2]["predicted_value"] = float("nan")
    _write(tmp_path, "v1", bad_pred)
    bad_real = _pair(venture="v2")
    bad_real[4]["metric_value"] = float("inf")
    _write(tmp_path, "v2", bad_real)
    _write(tmp_path, "v3", _pair(venture="v3", pred=0.5, real=0.9))
    out = scan(tmp_path / "ventures")
    s = out["summary"]
    assert len(out["pairs"]) == 1
    assert out["pairs"][0]["venture"] == "v3"
    assert out["pairs"][0]["abs_error"] == 0.4
    assert out["ledgers_seen"] == 3
    assert out["ledgers_scanned"] == 1
    assert len(out["untrusted_ledgers"]) == 2
    assert s["mae_same_day_verification"] == 0.4  # v3 only, not NaN
    import math as _m
    for k, v in s.items():
        if k.startswith("mae_") and v is not None:
            assert _m.isfinite(v)
