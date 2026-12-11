import csv
import json

from ops.causee_schema import make_interval, scan_causee_csv


def write_csv(path, rows):
    fields = sorted({key for row in rows for key in row})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_scan_counts_unique_action_and_conservative_outcome_link(tmp_path):
    path = tmp_path / "causee-mini.csv"
    write_csv(path, [{
        "ID": "v1",
        "Filter_NFW1": "1",
        "Q117#": "1",
        "Q412#": "6",
        "Q413#": "2007",
        "W2_INT_DAY": "1",
        "W2_INT_MONTH": "9",
        "W2_INT_YEAR": "2008",
        "W2_C85": "1000",
        "W2_C86": "100",
        "W2_C87": "0",
    }])
    report = scan_causee_csv(path)
    action = report["nascent_action_audit"]["per_action"]["business_registration"]
    assert report["file_structure"]["rows_total"] == 1
    assert report["file_structure"]["duplicate_id_rows"] == 0
    assert action["unique_venture_actions_with_timing"] == 1
    assert action["with_any_certainly_later_numeric_outcome"] == 1
    assert report["temporal_action_outcome_linkage"]["unique_venture_action_instances_with_any_later_numeric_outcome"] == 1
    assert report["frozen_gate_assessment"]["verified_eligible_decisions"] == 0
    assert "\"v1\"" not in json.dumps(report)


def test_missing_codes_and_duplicate_ids_are_not_counted_as_valid(tmp_path):
    path = tmp_path / "causee-mini.csv"
    row = {
        "ID": "v1",
        "Filter_NFW1": "1",
        "Q117#": "1",
        "Q412#": "99",
        "Q413#": "9999",
        "W2_INT_DAY": "1",
        "W2_INT_MONTH": "9",
        "W2_INT_YEAR": "2008",
        "W2_C85": "888888888",
    }
    write_csv(path, [row, dict(row)])
    report = scan_causee_csv(path)
    action = report["nascent_action_audit"]["per_action"]["business_registration"]
    assert report["file_structure"]["duplicate_id_rows"] == 1
    assert action["unique_venture_actions_with_timing"] == 0
    assert action["positive_but_missing_valid_timing"] == 1
    assert report["outcome_availability"]["venture_wave_rows_with_any_numeric_sales_profit_or_loss"] == {}


def test_intervals_do_not_fabricate_exact_dates():
    start, end, precision = make_interval(2008, 6)
    assert precision == "month"
    assert (start.isoformat(), end.isoformat()) == ("2008-06-01", "2008-06-30")
    start, end, precision = make_interval(2008)
    assert precision == "year"
    assert (start.isoformat(), end.isoformat()) == ("2008-01-01", "2008-12-31")


def test_overlapping_imprecise_action_is_not_certainly_linked(tmp_path):
    path = tmp_path / "causee-mini.csv"
    write_csv(path, [{
        "ID": "v1",
        "Filter_NFW1": "1",
        "Q117#": "1",
        "Q412#": "99",
        "Q413#": "2008",
        "W2_INT_DAY": "1",
        "W2_INT_MONTH": "9",
        "W2_INT_YEAR": "2008",
        "W2_C85": "1000",
    }])
    report = scan_causee_csv(path)
    linkage = report["temporal_action_outcome_linkage"]
    assert linkage["unique_venture_action_instances_with_any_later_numeric_outcome"] == 0
    assert linkage["pairs_with_unresolved_order_due_to_precision_or_overlap"] >= 1
