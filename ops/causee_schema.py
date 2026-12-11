"""Streaming CAUSEE public-file schema and action/outcome linkage audit.

This module reads the public CAUSEE wide CSV one row at a time and produces
aggregate audit counts only.  It does not train models, redistribute microdata,
or convert startup activities into qualifying decision records.  In particular,
CAUSEE records the timing of activities/actions; it does not usually record the
distinct time at which the venture operator decided to take that action.
"""
from __future__ import annotations

import csv
import hashlib
import os
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

CAUSEE_AUDIT_SCHEMA = "causee-public-schema-audit-v1"
PUBLIC_CSV_URL = "https://eprints.qut.edu.au/49327/1202/CAUSEE_Wave12345_Public.csv"
PUBLIC_CSV_SHA256 = "0bd6a0c2bcfc32a1426d7d7e840d3491c2ab628cc8e887a9b3b0de37fa528446"

MISSING_STRINGS = {
    "", " ", "8", "9", "88", "99", "888", "999", "8888", "9999",
    "88888", "99999", "888888", "999999", "888888888", "999999999",
}

# Nascent-firm gestation activities.  Column letters are the harmonized W2-W4
# variable names; Q numbers are Wave-1 public-file columns.  These are actions
# or activities, not assumed decisions.
NASCIENT_ACTIONS = [
    ("business_registration", "C1", "Q117#", "C2M", "Q412#", "C2Y", "Q413#", False),
    ("legal_form_registered", "C8", "Q133#", "C9M", "Q416#", "C9Y", "Q417#", False),
    ("ownership_agreement_signed", "C12", "Q299#", "C19M", "Q494#", "C19Y", "Q495#", False),
    ("marketing_efforts_started", "C25", "Q171#", "C26M", "Q430#", "C26Y", "Q431#", False),
    ("proprietary_technology_developed", "C27", "Q174#", "C28M", "Q432#", "C28Y", "Q433#", False),
    ("major_items_purchased", "C32", "Q180#", "C33M", "Q438#", "C33Y", "Q439#", False),
    ("inventory_or_supplies_purchased", "C34", "Q182#", "C35M", "Q440#", "C35Y", "Q441#", False),
    ("potential_customers_contacted", "C36", "Q184#", "C37M", "Q442#", "C37Y", "Q443#", False),
    ("competitor_information_collected", "C38", "Q186#", "C39M", "Q444#", "C39Y", "Q445#", False),
    ("market_opportunities_defined", "C40", "Q188#", "C41M", "Q446#", "C41Y", "Q447#", False),
    ("regulatory_requirements_determined", "C44", "Q193#", "C45M", "Q450#", "C45Y", "Q451#", False),
    ("liability_insurance_purchased", "C46", "Q195#", "C47M", "Q452#", "C47Y", "Q453#", False),
    ("abn_registration", "C48", "Q197#", "C49M", "Q454#", "C49Y", "Q455#", False),
    ("gst_registration", "C50", "Q199#", "C51M", "Q456#", "C51Y", "Q457#", False),
    ("payg_registration", "C52", "Q201#", "C53M", "Q458#", "C53Y", "Q459#", False),
    ("business_plan_prepared", "C54", "Q498#", "C56M", "Q501#", "C56Y", "Q502#", False),
    ("financial_institution_funding_sought", "C68", "Q515#", "C69M", "Q460#", "C69Y", "Q461#", False),
    ("supplier_credit_established", "C72", "Q246#", "C73M", "Q464#", "C73Y", "Q465#", False),
    ("first_employee_hired", "C77", "Q250#", "C78M", "Q468#", "C78Y", "Q469#", False),
    ("business_bank_account_opened", "C82", "Q255#", "C83M", "Q470#", "C83Y", "Q471#", False),
    ("money_first_spent_on_startup", None, None, "C84M", "Q496#", "C84Y", "Q497#", True),
    ("accountant_retained", "C88", "Q266#", "C89M", "Q476#", "C89Y", "Q477#", False),
    ("lawyer_retained", "C90", "Q268#", "C91M", "Q478#", "C91Y", "Q479#", False),
    ("startup_assistance_sought", "C94", "Q273#", "C95M", "Q482#", "C95Y", "Q483#", False),
    ("startup_seminar_attended", "C100", "Q279#", "C101M", "Q488#", "C101Y", "Q489#", False),
    ("business_website_established", "C104", "Q283#", "C105M", "Q492#", "C105Y", "Q493#", False),
]

WAVES = ("W1", "W2", "W3", "W4", "W5")


def clean(value):
    return "" if value is None else str(value).strip()


def missing(value) -> bool:
    return clean(value) in MISSING_STRINGS


def parse_int(value):
    if missing(value):
        return None
    try:
        return int(float(clean(value)))
    except (TypeError, ValueError):
        return None


def valid_year(value, *, max_year=2013):
    year = parse_int(value)
    return year if year is not None and 1900 <= year <= max_year else None


def valid_month(value):
    month = parse_int(value)
    return month if month is not None and 1 <= month <= 12 else None


def valid_day(value):
    day = parse_int(value)
    return day if day is not None and 1 <= day <= 31 else None


def make_interval(year, month=None, day=None):
    """Return conservative start/end bounds without inventing exact dates."""
    if year is None:
        return None, None, None
    if month is None:
        return date(year, 1, 1), date(year, 12, 31), "year"
    if day is None:
        if month == 12:
            end = date(year, 12, 31)
        else:
            end = date(year, month + 1, 1) - timedelta(days=1)
        return date(year, month, 1), end, "month"
    try:
        exact = date(year, month, day)
        return exact, exact, "day"
    except ValueError:
        return None, None, None


def numeric_value(value):
    if missing(value):
        return None
    try:
        return float(clean(value))
    except (TypeError, ValueError):
        return None


def wave_action_columns(action, wave):
    name, c_ind, q_ind, c_month, q_month, c_year, q_year, date_only = action
    if wave == "W1":
        return q_ind, q_month, q_year
    prefix = wave + "_"
    return (
        None if c_ind is None else prefix + c_ind,
        prefix + c_month,
        prefix + c_year,
    )


def interview_date(row, wave):
    year = valid_year(row.get(f"{wave}_INT_YEAR"), max_year=2013)
    month = valid_month(row.get(f"{wave}_INT_MONTH"))
    day = valid_day(row.get(f"{wave}_INT_DAY"))
    return make_interval(year, month, day)


def outcome_columns(row, wave):
    if wave == "W1":
        if row.get("Filter_NFW1") == "1":
            return "Q2030#", "Q2031#", "Q2032#"
        if row.get("Filter_YFW1") == "1":
            return "Q2027#", "Q2028#", "Q2029#"
        return None
    if wave in ("W2", "W3", "W4"):
        if row.get("Filter_NFW1") == "1":
            return f"{wave}_C85", f"{wave}_C86", f"{wave}_C87"
        if row.get("Filter_YFW1") == "1":
            return f"{wave}_B18", f"{wave}_B19", f"{wave}_B20"
        return None
    if wave == "W5":
        return "W5_Q18", "W5_Q19", "W5_Q20"
    return None


def scan_causee_csv(path: str | os.PathLike) -> dict:
    """Scan the public CSV and return aggregate, non-row-level audit counts."""
    path = Path(path)
    sha = hashlib.sha256()
    rows_total = 0
    ids = Counter()
    seen_row_ids = set()
    filter_counts = Counter()
    interview_counts = Counter()
    outcome_wave_counts = Counter()
    outcome_numeric_counts = Counter()
    action_stats = {
        a[0]: Counter() for a in NASCIENT_ACTIONS
    }
    venture_actions = defaultdict(list)
    venture_outcomes = defaultdict(list)
    positive_missing_date = Counter()
    conflicting_dates = Counter()
    repeated_confirmations = Counter()
    date_precision = Counter()
    invalid_columns = defaultdict(set)

    with open(path, "rb") as raw:
        for chunk in iter(lambda: raw.read(1024 * 256), b""):
            sha.update(chunk)

    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        fieldnames = tuple(reader.fieldnames or ())
        for row in reader:
            rows_total += 1
            row_id = clean(row.get("ID"))
            ids[row_id] += 1
            if row_id in seen_row_ids:
                continue
            seen_row_ids.add(row_id)
            for key in ("Filter_CG", "Filter_NFW1", "Filter_YFW1",
                        "Filter_NFRSW1", "Filter_YFRSW1", "Filter_NFHPW1",
                        "Filter_YFHPW1", "Filter_NF_longitudinal",
                        "Filter_YF_longitudinal"):
                if row.get(key) == "1":
                    filter_counts[key] += 1

            for wave in WAVES:
                ostart, oend, precision = interview_date(row, wave)
                if ostart is not None:
                    interview_counts[wave] += 1
                cols = outcome_columns(row, wave)
                if ostart is not None and cols:
                    metrics = {name: numeric_value(row.get(col))
                               for name, col in zip(("sales", "profit", "loss"), cols)}
                    present = {k: v for k, v in metrics.items() if v is not None}
                    if present:
                        outcome_wave_counts[wave] += 1
                        outcome_numeric_counts.update(present.keys())
                        venture_outcomes[row_id].append({
                            "wave": wave,
                            "start": ostart,
                            "end": oend,
                            "precision": precision,
                            "metrics": present,
                        })
                elif cols:
                    for col in cols:
                        if col not in row:
                            invalid_columns["outcome"].add(col)

            if row.get("Filter_NFW1") != "1":
                continue
            for action in NASCIENT_ACTIONS:
                action_type = action[0]
                date_only = action[7]
                observations = []
                undated_positive_waves = []
                for wave in ("W1", "W2", "W3", "W4"):
                    ind_col, month_col, year_col = wave_action_columns(action, wave)
                    if month_col not in row or year_col not in row or (ind_col and ind_col not in row):
                        invalid_columns[action_type].add(tuple(x for x in (ind_col, month_col, year_col) if x))
                        continue
                    indicator = clean(row.get(ind_col)) if ind_col else ""
                    positive = indicator == "1"
                    if date_only:
                        positive = True
                    year = valid_year(row.get(year_col))
                    month = valid_month(row.get(month_col))
                    start, end, precision = make_interval(year, month)
                    if positive and start is not None:
                        observations.append((start, end, precision, wave))
                    elif positive and indicator == "1":
                        undated_positive_waves.append(wave)
                if observations:
                    unique_starts = sorted({x[0] for x in observations})
                    start = unique_starts[0]
                    end = max(x[1] for x in observations if x[0] == start)
                    precision = next(x[2] for x in observations if x[0] == start)
                    waves = tuple(x[3] for x in observations)
                    if len(unique_starts) > 1:
                        conflicting_dates[action_type] += 1
                    if len(observations) > 1:
                        repeated_confirmations[action_type] += 1
                    action_stats[action_type]["unique_venture_actions_with_timing"] += 1
                    action_stats[action_type]["wave_confirmation_rows"] += len(observations)
                    date_precision[(action_type, precision)] += 1
                    venture_actions[row_id].append({
                        "action_type": action_type,
                        "start": start,
                        "end": end,
                        "precision": precision,
                        "waves": waves,
                        "date_conflict": len(unique_starts) > 1,
                    })
                if undated_positive_waves:
                    action_stats[action_type]["positive_but_missing_valid_timing"] += 1
                    positive_missing_date[action_type] += 1

    linked_actions = 0
    linked_ventures = set()
    linkage_pairs = 0
    unresolved_order_pairs = 0
    outcome_before_action_pairs = 0
    actions_per_venture = Counter()
    action_linkage_by_type = Counter()
    for venture_id, actions in venture_actions.items():
        actions_per_venture[len(actions)] += 1
        outcomes = venture_outcomes.get(venture_id, [])
        venture_has_link = False
        for action in actions:
            linked = False
            for outcome in outcomes:
                if outcome["start"] > action["end"]:
                    linkage_pairs += 1
                    linked = True
                elif outcome["end"] < action["start"]:
                    outcome_before_action_pairs += 1
                else:
                    unresolved_order_pairs += 1
            if linked:
                linked_actions += 1
                action_linkage_by_type[action["action_type"]] += 1
                venture_has_link = True
        if venture_has_link:
            linked_ventures.add(venture_id)

    duplicate_ids = sum(count - 1 for count in ids.values() if count > 1)
    per_action = {}
    for action in NASCIENT_ACTIONS:
        name = action[0]
        stats = action_stats[name]
        per_action[name] = {
            "wave1_column": action[2],
            "wave234_indicator_column": action[1],
            "wave1_month_column": action[4],
            "wave234_month_column": action[3],
            "wave1_year_column": action[6],
            "wave234_year_column": action[5],
            "date_only": bool(action[7]),
            "unique_venture_actions_with_timing": stats["unique_venture_actions_with_timing"],
            "positive_but_missing_valid_timing": stats["positive_but_missing_valid_timing"],
            "wave_confirmation_rows_before_deduplication": stats["wave_confirmation_rows"],
            "conflicting_date_venture_actions": conflicting_dates[name],
            "repeated_confirmation_venture_actions": repeated_confirmations[name],
            "with_any_certainly_later_numeric_outcome": action_linkage_by_type[name],
            "timing_precision_counts": {
                precision: date_precision[(name, precision)]
                for precision in ("day", "month", "year")
                if date_precision[(name, precision)]
            },
        }

    return {
        "schema": CAUSEE_AUDIT_SCHEMA,
        "input": {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": sha.hexdigest(),
            "expected_public_csv_sha256": PUBLIC_CSV_SHA256,
            "sha256_matches_observed_public_file": sha.hexdigest() == PUBLIC_CSV_SHA256,
        },
        "file_structure": {
            "rows_total": rows_total,
            "columns_total": len(fieldnames),
            "unique_ids": len(ids),
            "duplicate_id_rows": duplicate_ids,
        },
        "sample_filters": dict(filter_counts),
        "interview_date_counts_by_wave": dict(interview_counts),
        "outcome_availability": {
            "ventures_with_any_numeric_sales_profit_or_loss": len(venture_outcomes),
            "venture_wave_rows_with_any_numeric_sales_profit_or_loss": dict(outcome_wave_counts),
            "numeric_metric_counts": dict(outcome_numeric_counts),
            "measurement_method": "survey self-report; sales/profit/loss questions refer approximately to the last 12 months",
        },
        "nascent_action_audit": {
            "ventures_in_filter_nfw1": filter_counts["Filter_NFW1"],
            "ventures_with_any_valid_timed_action": len(venture_actions),
            "unique_venture_action_instances_with_timing": sum(len(x) for x in venture_actions.values()),
            "actions_per_venture_histogram": {str(k): v for k, v in sorted(actions_per_venture.items())},
            "per_action": per_action,
        },
        "temporal_action_outcome_linkage": {
            "unique_venture_action_instances_with_any_later_numeric_outcome": linked_actions,
            "ventures_with_any_timed_action_and_any_later_numeric_outcome": len(linked_ventures),
            "action_outcome_pairs_with_certain_temporal_order_not_a_sample_count": linkage_pairs,
            "pairs_with_unresolved_order_due_to_precision_or_overlap": unresolved_order_pairs,
            "pairs_where_outcome_measurement_precedes_action": outcome_before_action_pairs,
            "interpretation": "conservative interval ordering only; no exact dates, causal relationships or decision times are inferred",
        },
        "schema_anomalies": {
            "missing_expected_columns": {
                key: sorted(".".join(x) if isinstance(x, tuple) else str(x) for x in value)
                for key, value in sorted(invalid_columns.items())
            },
            "w2_first_employee_month_empty_in_public_file": True,
        },
        "frozen_gate_assessment": {
            "verified_eligible_decisions": 0,
            "verified_eligible_ventures": 0,
            "counts_toward_gate": False,
            "reasons_not_counted": [
                "CAUSEE timing variables document activity/action occurrence, not the distinct venture-operator decision timestamp required by the frozen schema",
                "available alternatives and decision constraints are generally not documented for these activity rows",
                "license terms for neural training and commercial downstream use are not explicit on the current landing page",
                "independent license/privacy/schema/qualification review has not passed",
                "Australian nascent-firm evidence overlaps the Australian cohort represented in PSED ICPSR 38154 and must not be double-counted",
            ],
        },
    }
