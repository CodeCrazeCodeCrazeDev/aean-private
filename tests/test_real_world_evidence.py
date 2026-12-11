"""Tests for real-world evidence registry and corpus validation."""
import copy

from ops.real_world_evidence import load_registry, validate_corpus_payload, \
    validate_registry


def _row(record_id="r1", venture_id="v1", source_row="s1"):
    return {
        "record_id": record_id,
        "venture_id": venture_id,
        "decision_timestamp": "2024-01-01T00:00:00Z",
        "action_description": "contact a customer segment",
        "decision_basis": "reported_by_source",
        "outcome_timestamp": "2024-02-01T00:00:00Z",
        "outcome_description": "customer replied",
        "outcome_basis": "reported_by_source",
        "source_id": "causee-qut-2012",
        "source_row_id": source_row,
        "license_id": "causee-public-domain-claim",
        "privacy_status": "deidentified",
    }


def _payload(rows):
    return {"schema": "real-world-decision-corpus-v1", "rows": rows,
            "counting_review": {}}


def test_registry_is_valid_and_does_not_overclaim():
    registry = load_registry()
    assert validate_registry(registry) == []
    assert registry["audit_result"][
        "any_source_currently_counts_toward_frozen_gate"] is False


def test_valid_row_is_counted_as_valid_but_not_gate_counted_without_reviews():
    out = validate_corpus_payload(_payload([_row()]))
    assert out["rows_valid"] is True
    assert out["valid_row_count"] == 1
    assert out["counts_toward_frozen_gate"] is False
    assert out["missing_counting_reviews"]


def test_inferred_simulated_proxy_and_ordering_rows_rejected():
    rows = [_row("r1", source_row="a"), _row("r2", source_row="b"),
            _row("r3", source_row="c"), _row("r4", source_row="d")]
    rows[0]["decision_basis"] = "inferred"
    rows[1]["outcome_basis"] = "simulated"
    rows[2]["outcome_timestamp"] = "2023-01-01T00:00:00Z"
    rows[3]["outcome_basis"] = "proxy"
    out = validate_corpus_payload(_payload(rows))
    assert out["valid_row_count"] == 0
    assert out["rejected_row_count"] == 4
    assert out["rows_valid"] is False


def test_duplicate_rows_rejected():
    rows = [_row("r1", source_row="same"), _row("r2", source_row="same")]
    out = validate_corpus_payload(_payload(rows))
    assert out["valid_row_count"] == 1
    assert out["rejected_row_count"] == 1


def test_unknown_source_is_error():
    row = _row()
    row["source_id"] = "unknown-source"
    out = validate_corpus_payload(_payload([row]))
    assert out["rows_valid"] is False
    assert any("unknown registry" in e for e in out["errors"])


def test_registry_gate_constants_cannot_drift():
    registry = copy.deepcopy(load_registry())
    registry["frozen_gate"]["required_decisions_with_outcomes"] = 10
    assert any("gate constants" in e for e in validate_registry(registry))
