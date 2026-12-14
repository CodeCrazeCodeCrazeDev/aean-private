"""metric-power-audit-v1: precision screening is read-only, explicit about
its limits, and never rewrites preregistered live metric designs."""
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from ops import metrics
from ops.learning_readiness import scan as readiness_scan
from ops.metric_power import INTERPRETATION, assess_metric_precision
from scripts.venture_metric_power_audit import scan


def _spec(**kw):
    spec = {
        "id": "reply_rate",
        "proposal_id": "p1",
        "numerator": {"field": "reply_class", "value": "human"},
        "denominator": {"field": "send_completed", "value": "sent"},
        "support_above": 0.30,
        "weaken_below": 0.05,
        "min_n": 10,
        "stop_after": "2099-01-01",
    }
    spec.update(kw)
    return spec


def test_precision_screen_flags_width_exceeding_threshold_span():
    out = assess_metric_precision(_spec(), 0.2)
    assert out["status"] == "width_exceeds_threshold_span"
    assert out["min_n_semantics"] == \
        "registered_minimum_count_not_derived_power"
    assert out["threshold_span"] == pytest.approx(0.25)
    assert out["wilson_width_at_min_n"] > out["threshold_span"]
    assert out["width_to_threshold_span_ratio"] > 1
    assert out["n_for_wilson_width_lte_threshold_span"] > 10
    assert "not power" in out["interpretation"]


def test_precision_screen_can_pass_lenient_width_floor():
    out = assess_metric_precision(_spec(min_n=100), 0.2)
    assert out["status"] == "width_within_threshold_span"
    assert out["wilson_width_at_min_n"] <= out["threshold_span"]
    assert "neither necessary nor sufficient" in INTERPRETATION
    assert out["halfwidth_within_nearest_threshold_distance"] is True
    assert out["n_for_halfwidth_lte_nearest_threshold_distance"] <= out["min_n"]


def test_missing_denominator_is_not_assessable_but_preserves_design_fields():
    out = assess_metric_precision(_spec(denominator=None), 0.1)
    assert out["status"] == "not_assessable_no_rate_denominator"
    assert out["denominator_missing"] is True
    assert out["min_n"] == 10
    assert out["support_above"] == pytest.approx(0.30)
    assert out["predicted_value"] == pytest.approx(0.1)


def test_invalid_or_missing_inputs_are_not_exceptions():
    assert assess_metric_precision(
        _spec(support_above=0.05, weaken_below=0.3), 0.1
    )["status"] == "invalid_threshold_order"
    assert assess_metric_precision(
        _spec(min_n=0), 0.1)["status"] == "not_assessable_invalid_min_n"
    assert assess_metric_precision(
        _spec(), None)["status"] == "not_assessable_no_valid_prediction"
    assert assess_metric_precision(
        _spec(support_above=None), 0.1
    )["status"] == "not_assessable_thresholds_missing"
    assert assess_metric_precision(None, 0.1)["status"] == \
        "not_assessable_invalid_spec"


def test_live_registry_audit_read_only_and_expected_legacy_screen():
    registry = Path("data/ventures/aean-beta-metrics.json")
    ledger = Path("data/ventures/aean-beta.jsonl")
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (registry, ledger)}
    out = scan("data/ventures", "aean-beta")
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in (registry, ledger)}
    assert before == after
    assert out["schema"] == "venture-metric-power-audit-v1"
    assert out["mutates"] is False and out["authorizes"] is False
    assert out["summary"]["total"] == len(out["rows"]) >= 4
    rows = {r["metric"]: r for r in out["rows"]}
    assert rows["reply_rate"]["status"] == "width_exceeds_threshold_span"
    assert rows["reply_rate"]["proposal_state"] == "closed"
    assert rows["reply_rate"]["closed"] is True
    assert rows["reply_rate"]["has_result"] is True
    assert rows["reply_rate"]["result_metric_value"] == pytest.approx(0.0)
    assert rows["problem_confirm_rate"]["closed"] is False
    assert rows["problem_confirm_rate"]["proposal_state"] == "approved_pending"
    assert rows["problem_confirm_rate"]["status"] == \
        "width_exceeds_threshold_span"
    assert rows["pilot_optin_rate"]["status"] == \
        "width_exceeds_threshold_span"
    assert rows["signup_rate"]["status"] == \
        "not_assessable_no_rate_denominator"
    assert rows["reply_rate"]["n_for_wilson_width_lte_threshold_span"] == 38
    assert out["summary"]["width_exceeds_threshold_span"] == 3
    assert out["summary"]["width_within_threshold_span"] == 0
    assert out["summary"]["not_assessable"] == 1
    assert out["summary"]["closed"] == 1
    inputs = {i["venture"]: i for i in out["inputs"]}
    assert inputs["aean-beta"]["registry_sha256"] == before[registry]
    assert inputs["aean-beta"]["ledger_sha256"] == before[ledger]
    assert len(out["payload_sha256"]) == 64


def test_metric_power_audit_fixed_timestamp_is_byte_reproducible():
    a = scan("data/ventures", "aean-beta",
             generated_at="2026-12-14T00:00:00+00:00")
    b = scan("data/ventures", "aean-beta",
             generated_at="2026-12-14T00:00:00+00:00")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["payload_sha256"] == b["payload_sha256"]


def test_untrusted_ledger_predictions_are_not_consumed(tmp_path):
    shutil.copy("data/ventures/aean-beta-metrics.json",
                tmp_path / "aean-beta-metrics.json")
    ledger = shutil.copy("data/ventures/aean-beta.jsonl",
                         tmp_path / "aean-beta.jsonl")
    with open(ledger, "a", encoding="utf-8") as f:
        f.write('{"kind":"proposal"\n')  # malformed tail: chain untrusted
    out = scan(str(tmp_path), "aean-beta",
               generated_at="2026-12-14T00:00:00+00:00")
    assert out["rows"]
    for row in out["rows"]:
        assert row["ledger_ok"] is False
        assert row["proposal_state"] == "untrusted"
        assert row["status"] == "not_assessable_untrusted_ledger"
        assert "predicted_value" not in row
        assert row["current_evidence"]["omitted"] == "ledger_untrusted"


def test_readiness_rows_carry_compact_precision_screen():
    """Readiness consumers must see that min_n is only a registered minimum
    count; legacy registry behavior remains unchanged."""
    out = readiness_scan("data/ventures", "aean-beta", today="2026-12-14")
    row = next(r for r in out["metrics"]
               if r["metric"] == "problem_confirm_rate")
    assert row["n_short_of_power"] == row["n_short_of_registered_minimum"]
    assert row["min_n_semantics"] == \
        "registered_minimum_count_not_derived_power"
    screen = row["precision_screen"]
    assert screen["contract"] == "metric-power-audit-v1"
    assert screen["status"] == "width_exceeds_threshold_span"
    assert screen["threshold_span"] == pytest.approx(0.35)
    assert "interpretation" not in screen  # compact embedding, not omitted in audit


def test_legacy_registry_validation_and_compute_are_unchanged():
    specs = metrics.load_registry("data/ventures/aean-beta-metrics.json")
    assert len(specs) == 4
    assert all("power_analysis" not in s for s in specs)


def test_decision_report_power_lines_render_caveated_table(tmp_path):
    from scripts.venture_decision_report import metric_power_lines
    lines = metric_power_lines("aean-beta")
    text = "\n".join(lines)
    assert "## Statistical adequacy screen" in text
    assert "not derived statistical power" in text
    assert "not power" in text
    assert "width_exceeds_threshold_span" in text
    assert "`signup_rate`" in text
    assert metric_power_lines("no-such-venture", str(tmp_path)) == []
