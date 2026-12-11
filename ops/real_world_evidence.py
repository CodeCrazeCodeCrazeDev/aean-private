"""Validation for real-world economic decision-evidence corpora.

The validator is deliberately stricter than dataset marketing language: a row
only counts as a decision-outcome pair when the decision and outcome are both
observed or reported by an identifiable source, temporally linked,
nonduplicated, non-inferred and privacy-safe. Registry candidates do not count
toward the frozen neural gate until license, privacy, schema and independent
reviews are explicitly marked complete in the corpus envelope.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

REGISTRY_PATH = Path("NEURAL_ARCHITECTURE_RESEARCH") / \
    "REAL_WORLD_EVIDENCE_REGISTRY.json"
CORPUS_SCHEMA = "real-world-decision-corpus-v1"
REGISTRY_SCHEMA = "real-world-evidence-registry-v1"
ALLOWED_BASES = {"observed", "reported_by_source"}
BANNED_BASIS_WORDS = {"inferred", "simulated", "counterfactual", "proxy",
                      "missing", "synthetic"}
ALLOWED_PRIVACY = {"deidentified", "public_nonpersonal", "aggregate"}
REQUIRED_SOURCE_FIELDS = [
    "source_id", "title", "categories", "publisher", "license_or_terms",
    "license_status", "access_status", "temporal_coverage",
    "scale_metadata", "decision_linkage_metadata",
    "outcome_linkage_metadata", "gate_assessment",
    "current_qualification_status", "not_counted_reasons",
    "privacy_notes", "evidence_urls",
]
REQUIRED_REVIEW_KEYS = [
    "license_review_passed", "privacy_review_passed",
    "schema_review_passed", "independent_review_passed",
]


def load_json_or_jsonl(path: str | Path):
    text = Path(path).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        return {"schema": CORPUS_SCHEMA, "rows": rows}


def load_registry(path: str | Path = REGISTRY_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_registry(registry: dict) -> list[str]:
    errors: list[str] = []
    if registry.get("registry_id") != REGISTRY_SCHEMA:
        errors.append("unexpected registry_id")
    gate = registry.get("frozen_gate", {})
    if gate.get("required_decisions_with_outcomes") != 500 or \
            gate.get("required_ventures") != 20:
        errors.append("frozen gate constants changed")
    schema = registry.get("corpus_record_schema", {})
    if schema.get("schema") != CORPUS_SCHEMA:
        errors.append("corpus schema mismatch")
    ids = []
    for source in registry.get("sources", []):
        sid = source.get("source_id", "<missing>")
        ids.append(sid)
        for field in REQUIRED_SOURCE_FIELDS:
            if field not in source or source.get(field) in (None, "", []):
                errors.append(f"{sid}: missing required field {field}")
        if not isinstance(source.get("categories"), list):
            errors.append(f"{sid}: categories must be a list")
        if not isinstance(source.get("evidence_urls"), list):
            errors.append(f"{sid}: evidence_urls must be a list")
    if len(ids) != len(set(ids)):
        errors.append("duplicate source_id")
    audit = registry.get("audit_result", {})
    for sid in audit.get("strongest_public_candidates", []):
        if sid not in ids:
            errors.append(f"audit strongest candidate unknown source {sid}")
    if audit.get("any_source_currently_counts_toward_frozen_gate") is not False:
        errors.append("registry overclaims a currently qualifying source")
    if not audit.get("precise_evidence_gap"):
        errors.append("missing precise evidence gap")
    return errors


def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if "T" not in text and len(text) >= 10:
            return datetime.fromisoformat(text[:10]).replace(
                tzinfo=timezone.utc)
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _rows_from_payload(payload) -> tuple[list[dict], list[str]]:
    errors = []
    if isinstance(payload, list):
        return payload, errors
    if not isinstance(payload, dict):
        return [], ["corpus payload must be an object or row list"]
    if payload.get("schema") not in (None, CORPUS_SCHEMA):
        errors.append("unexpected corpus schema")
    rows = payload.get("rows")
    if not isinstance(rows, list):
        errors.append("corpus rows missing or not a list")
        rows = []
    return rows, errors


def corpus_required_fields(registry: dict) -> list[str]:
    return list(registry.get("corpus_record_schema", {}).get(
        "required_fields", []))


def validate_corpus_payload(payload, registry: dict | None = None) -> dict:
    registry = registry or load_registry()
    rows, errors = _rows_from_payload(payload)
    required = corpus_required_fields(registry)
    seen_record = set()
    seen_source_rows = set()
    valid_rows = []
    rejected_rows = []

    for index, row in enumerate(rows):
        row_errors = []
        if not isinstance(row, dict):
            rejected_rows.append({"index": index, "errors": ["row not object"]})
            continue
        for field in required:
            if row.get(field) in (None, "", []):
                row_errors.append(f"missing {field}")
        rid = row.get("record_id")
        if rid in seen_record:
            row_errors.append("duplicate record_id")
        elif rid:
            seen_record.add(rid)
        source_key = (row.get("source_id"), row.get("source_row_id"))
        if all(source_key):
            if source_key in seen_source_rows:
                row_errors.append("duplicated source row")
            seen_source_rows.add(source_key)
        if row.get("decision_basis") not in ALLOWED_BASES:
            row_errors.append("decision_basis not observed/reported_by_source")
        if row.get("outcome_basis") not in ALLOWED_BASES:
            row_errors.append("outcome_basis not observed/reported_by_source")
        if row.get("privacy_status") not in ALLOWED_PRIVACY:
            row_errors.append("privacy_status not allowed")
        for key, value in row.items():
            if isinstance(value, str) and value.lower() in BANNED_BASIS_WORDS:
                row_errors.append(f"banned basis value in {key}")
        if row.get("synthetic") is True or row.get("inferred") is True or \
                row.get("duplicated") is True:
            row_errors.append("synthetic/inferred/duplicated flag true")
        decision_time = _parse_time(row.get("decision_timestamp"))
        outcome_time = _parse_time(row.get("outcome_timestamp"))
        if decision_time is None:
            row_errors.append("invalid decision_timestamp")
        if outcome_time is None:
            row_errors.append("invalid outcome_timestamp")
        if decision_time is not None and outcome_time is not None and \
                outcome_time < decision_time:
            row_errors.append("outcome precedes decision")
        if row_errors:
            rejected_rows.append({"index": index,
                                  "record_id": rid,
                                  "errors": row_errors})
        else:
            valid_rows.append(row)

    review = payload.get("counting_review", {}) if isinstance(payload, dict) \
        else {}
    missing_reviews = [key for key in REQUIRED_REVIEW_KEYS
                       if review.get(key) is not True]
    source_ids = sorted({r.get("source_id") for r in valid_rows})
    registry_sources = {s.get("source_id") for s in registry.get("sources", [])}
    unknown_sources = sorted(x for x in source_ids if x not in registry_sources)
    if unknown_sources:
        errors.append("valid rows reference unknown registry sources: " +
                      ",".join(unknown_sources))

    decisions = len(valid_rows)
    ventures = len({r.get("venture_id") for r in valid_rows})
    times = []
    for row in valid_rows:
        times.append(_parse_time(row["decision_timestamp"]))
        times.append(_parse_time(row["outcome_timestamp"]))
    span_days = None
    if times:
        span_days = round((max(times) - min(times)).total_seconds() / 86400.0,
                          3)
    gate_met = decisions >= 500 and ventures >= 20 and not missing_reviews \
        and not errors and not rejected_rows
    return {
        "schema": "real-world-decision-corpus-validation-v1",
        "valid_row_count": decisions,
        "rejected_row_count": len(rejected_rows),
        "venture_count": ventures,
        "source_ids": source_ids,
        "time_span_days": span_days,
        "rows_valid": not rejected_rows and not errors,
        "errors": errors,
        "rejected_rows": rejected_rows,
        "counting_review": review,
        "missing_counting_reviews": missing_reviews,
        "counts_toward_frozen_gate": bool(gate_met),
        "gate": {
            "required_decisions_with_outcomes": 500,
            "required_ventures": 20,
            "met": bool(gate_met),
        },
    }


def validate_corpus_file(path: str | Path,
                         registry_path: str | Path = REGISTRY_PATH) -> dict:
    return validate_corpus_payload(load_json_or_jsonl(path),
                                   load_registry(registry_path))
