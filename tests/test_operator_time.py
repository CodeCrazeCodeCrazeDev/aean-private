"""operator-time-v1: self-reported minutes are append-only, validated,
and honestly labelled — and the economic scan notices the feed."""
import sqlite3

import pytest

from ops.kernel import Operator
from ops.operator_time import record, totals
from ops.economic_evidence import scan
from ops.economic_model import NUMERIC_INPUTS
import json


def test_record_and_totals(tmp_path):
    op = Operator(str(tmp_path / "k.sqlite"))
    rid = record(op, 1, "acquisition", 25, note="coding replies")
    assert isinstance(rid, int)
    record(op, 1, "acquisition", 15)
    record(op, 1, "delivery", 40)
    t = totals(op, 1)
    assert t["available"] is True
    assert t["by_activity"]["acquisition"]["minutes"] == 40
    assert t["by_activity"]["acquisition"]["entries"] == 2
    assert t["total_minutes"] == 80
    assert t["basis"] == "reported_by_source"
    op.db.close()


def test_invalid_inputs_rejected(tmp_path):
    op = Operator(str(tmp_path / "k.sqlite"))
    for bad in (0, -5, float("nan"), float("inf"), True, "25"):
        with pytest.raises((ValueError, TypeError)):
            record(op, 1, "acquisition", bad)
    with pytest.raises(ValueError):
        record(op, 1, "made_up_class", 10)
    # nothing partial was written
    assert totals(op)["total_minutes"] == 0
    op.db.close()


def test_absent_table_reports_unavailable(tmp_path):
    db = tmp_path / "bare.sqlite"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE dummy(x)")
    con.commit()
    con.close()

    class FakeOp:
        pass

    fake = FakeOp()
    fake.db = sqlite3.connect(str(db))
    try:
        out = totals(fake)
        assert out["available"] is False
    finally:
        fake.db.close()


def _write_model(tmp_path):
    path = tmp_path / "model.json"
    path.write_text(json.dumps({
        "shared_provenance": [{
            "basis": "assumed", "source_id": "t", "as_of": "2026-01-01",
            "inputs": list(NUMERIC_INPUTS)}]}), encoding="utf-8")
    return path


def test_scan_flips_minute_input_when_feed_used(tmp_path):
    db = tmp_path / "k.sqlite"
    op = Operator(str(db))
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS llm_calls(venture_id INTEGER, cost_usd REAL)")
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS tool_receipts(actual_cost REAL)")
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS customer_events(id INTEGER)")
    record(op, 1, "acquisition", 30)
    op.db.commit()
    op.db.close()
    model = _write_model(tmp_path)
    out = scan(model, kernel_db=db, ventures_dir=tmp_path)
    entry = out["inputs"]["acquisition_minutes_per_customer"]
    assert entry["status"] == "partial_measurement_active"
    assert entry["measurement"]["acquisition_minutes_to_date"] == 30
    assert entry["measurement"]["customer_denominator"] == 0
    assert "reported_by_source" in entry["measurement"]["basis"]
    # and the infrastructure gap message is gone once the feed has rows
    assert not any("operator minutes" in g
                   for g in out["infrastructure_gaps"])


def test_scan_gap_remains_without_rows(tmp_path):
    db = tmp_path / "k.sqlite"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE llm_calls(venture_id INTEGER, cost_usd REAL)")
    con.commit()
    con.close()
    model = _write_model(tmp_path)
    out = scan(model, kernel_db=db, ventures_dir=tmp_path)
    assert out["inputs"]["acquisition_minutes_per_customer"]["status"] == \
        "infrastructure_gap"
    assert any("operator minutes" in g for g in out["infrastructure_gaps"])
