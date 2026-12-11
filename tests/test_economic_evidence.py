"""Tests for economic-evidence-v1 — the scan measures what evidence
exists; it never rewrites inputs, receipts or stores."""
import json
import sqlite3

from aean.memory import VentureWorkspace
from ops.economic_evidence import INPUT_RULES, scan, render
from ops.economic_model import NUMERIC_INPUTS


MODEL = "data/economics/software_selection_economic_model_v1.json"


def _write_model(tmp_path):
    """Minimal valid-shaped economic input with provenance for all 32."""
    path = tmp_path / "model.json"
    path.write_text(json.dumps({
        "shared_provenance": [{
            "basis": "assumed", "source_id": "test", "as_of": "2026-01-01",
            "inputs": list(NUMERIC_INPUTS)}],
    }), encoding="utf-8")
    return path


def _kernel(tmp_path, *, rows=()):
    db = tmp_path / "k.sqlite"
    con = sqlite3.connect(str(db))
    con.executescript(
        "CREATE TABLE llm_calls(venture_id INTEGER, cost_usd REAL);"
        "CREATE TABLE tool_receipts(actual_cost REAL);"
        "CREATE TABLE customer_events(id INTEGER);")
    for vid, cost in rows:
        con.execute("INSERT INTO llm_calls VALUES(?,?)", (vid, cost))
    con.commit()
    con.close()
    return db


def _ledger(tmp_path, events):
    vdir = tmp_path / "ventures"
    vdir.mkdir(exist_ok=True)
    ws = VentureWorkspace(str(vdir / "v1.jsonl"), "v1",
                          business_type="svc")
    for idx, fields in enumerate(events):
        ws.add_evidence(
            f"evidence {idx}", f"src:{idx}", "2026-11-01", "2026-11-01",
            "observed", fields={
                k: {"value": v, "basis": "observed",
                    "known_at": "2026-11-01",
                    "source_id": f"src:{idx}"}
                for k, v in fields.items()})
    return vdir


def test_rules_cover_every_material_input():
    """A missing rule must be impossible to hide — the enum and the
    model's input list cannot drift apart silently."""
    assert set(INPUT_RULES) == set(NUMERIC_INPUTS)


def test_empty_world_reports_blocked_not_invented(tmp_path):
    model = _write_model(tmp_path)
    out = scan(model, kernel_db=None, ventures_dir=tmp_path / "nope")
    assert out["available"] is True
    assert out["mutates"] is False and out["authorizes"] is False
    counts = out["status_counts"]
    assert counts.get("measurable_now", 0) == 0
    assert counts["blocked"] > 0
    assert counts["parameter"] == 1  # horizon_months only
    assert out["live_evidence"]["kernel"]["available"] is False
    assert out["live_evidence"]["ledgers"]["ledgers_scanned"] == 0


def test_missing_rule_is_scan_error_not_silent_skip(tmp_path):
    path = tmp_path / "model.json"
    path.write_text(json.dumps({"shared_provenance": [{
        "basis": "assumed", "source_id": "t", "as_of": "2026-01-01",
        "inputs": ["a_made_up_input"]}]}), encoding="utf-8")
    out = scan(path, kernel_db=None, ventures_dir=tmp_path)
    assert out["available"] is False
    assert "a_made_up_input" in out["reason"]


def test_unattributed_llm_cost_is_infrastructure_gap(tmp_path):
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(None, 2.0), (None, 1.5)])
    out = scan(model, kernel_db=db, ventures_dir=tmp_path)
    assert any("venture_id NULL" in g
               for g in out["infrastructure_gaps"])


def test_acquisition_spend_numerator_partial_before_customers(tmp_path):
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(1, 3.5)])
    vdir = _ledger(tmp_path, [
        {"send_completed": "sent", "to_alias": "contact-001"}])
    out = scan(model, kernel_db=db, ventures_dir=vdir)
    cac = out["inputs"]["cash_acquisition_cost_per_customer"]
    assert cac["status"] == "partial_measurement_active"
    assert cac["measurement"]["acquisition_spend_to_date_usd"] == 3.5
    assert cac["measurement"]["customer_denominator"] == 0
    # demand inputs stay honestly blocked with funnel counts disclosed
    assert "1 sends, 0 replies" in \
        out["inputs"]["forecast_orders_per_month"]["blocked_on"]


def test_payment_evidence_flips_funnel_inputs_to_measurable(tmp_path):
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(1, 1.0)])
    vdir = _ledger(tmp_path, [
        {"send_completed": "sent", "to_alias": "contact-001"},
        {"payment_received": True, "to_alias": "contact-001"}])
    out = scan(model, kernel_db=db, ventures_dir=vdir)
    assert out["inputs"]["forecast_orders_per_month"]["status"] == \
        "measurable_now"
    # transaction-rate inputs remain blocked: one payment is not a rate
    assert out["inputs"]["refund_rate"]["status"] == "blocked"


def test_operator_minute_gap_always_visible(tmp_path):
    model = _write_model(tmp_path)
    out = scan(model, kernel_db=None, ventures_dir=tmp_path)
    assert any("operator minutes" in g
               for g in out["infrastructure_gaps"])
    assert out["inputs"]["acquisition_minutes_per_customer"]["status"] == \
        "infrastructure_gap"


def test_non_venture_jsonl_not_counted(tmp_path):
    model = _write_model(tmp_path)
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    (vdir / "random.jsonl").write_text(json.dumps(
        {"kind": "evidence", "fields": {
            "payment_received": {"value": True}}}), encoding="utf-8")
    out = scan(model, kernel_db=None, ventures_dir=vdir)
    assert out["live_evidence"]["ledgers"]["payments"] == 0
    assert out["live_evidence"]["ledgers"]["ledgers_scanned"] == 0


def test_untrusted_ledger_rows_do_not_count_as_economic_evidence(tmp_path):
    model = _write_model(tmp_path)
    vdir = _ledger(tmp_path, [
        {"send_completed": "sent", "to_alias": "contact-001"},
        {"payment_received": True, "to_alias": "contact-001"}])
    with open(vdir / "v1.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": "evidence", "fields": []}) + "\n")

    out = scan(model, kernel_db=None, ventures_dir=vdir)
    ledgers = out["live_evidence"]["ledgers"]
    assert ledgers["ledgers_seen"] == 1
    assert ledgers["ledgers_scanned"] == 0
    assert ledgers["send_receipts"] == 0
    assert ledgers["payments"] == 0
    assert ledgers["untrusted_ledgers"][0]["chain_ok"] is False
    assert ledgers["untrusted_ledgers"][0]["semantic_ok"] is False


def test_render_is_compact_and_honest(tmp_path):
    model = _write_model(tmp_path)
    out = scan(model, kernel_db=None, ventures_dir=tmp_path)
    text = render(out)
    assert "read-only" in text
    assert "operator decisions" in text
    assert "infrastructure gaps" in text


def test_scan_is_read_only_on_kernel(tmp_path):
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(None, 0.0)])
    before = db.read_bytes()
    scan(model, kernel_db=db, ventures_dir=tmp_path)
    assert db.read_bytes() == before


def test_zero_cost_rows_are_not_cost_attribution_gap(tmp_path):
    """After the brain_jobs/bench isolation fix, the old gap message
    conflated two different things: a missing attribution PATH (fixed)
    and zero-cost bench artifacts (harmless to economics at $0). The
    economics-relevant defect is COSTLY rows without attribution."""
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(None, 0.0), (None, 0.0), (None, 0.0)])
    out = scan(model, kernel_db=db, ventures_dir=tmp_path)
    assert not any("venture_id NULL" in g and "cost" in g.lower()
                   for g in out["infrastructure_gaps"])


def test_costly_unattributed_rows_are_the_real_gap(tmp_path):
    model = _write_model(tmp_path)
    db = _kernel(tmp_path, rows=[(None, 4.25), (1, 1.0)])
    out = scan(model, kernel_db=db, ventures_dir=tmp_path)
    assert any("venture_id NULL" in g for g in out["infrastructure_gaps"])
    # and the attributed portion is disclosed as measurement-active
    fixed = out["inputs"]["fixed_cost_per_month"]
    assert fixed["measurement"]["kernel_recorded_spend_usd"] == 5.25
