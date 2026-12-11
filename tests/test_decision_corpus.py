import json
from datetime import date

from aean.memory import VentureWorkspace
from ops.decision_corpus import check_time_split, collect, validate_jsonl_stream, validate_rows


def valid_row(record_id="r1", source_row="row-1", venture="v1"):
    return {
        "record_id": record_id,
        "source_id": "test-source",
        "source_version": "v1",
        "source_row_id": source_row,
        "venture_id": venture,
        "decision_id": f"d-{record_id}",
        "decision_timestamp": "2020-01-10T00:00:00Z",
        "pre_decision_state": [{
            "name": "cash_balance",
            "value": 1000,
            "observed_at": "2020-01-01",
            "known_at": "2020-01-05",
            "basis": "observed",
        }],
        "decision_actor": "founder",
        "assignment_type": "observational",
        "action": {
            "description": "reduce monthly advertising spend",
            "type": "marketing_spend",
            "parameters": {"new_monthly_spend": 200},
            "basis": "reported_by_source",
        },
        "outcome_timestamp": "2020-02-10T00:00:00Z",
        "outcome": {
            "description": "cash balance one month later",
            "measurement_method": "bank ledger",
            "basis": "observed",
            "metrics": [{
                "name": "cash_balance",
                "value": 1300,
                "unit": "usd",
                "measurement_method": "bank ledger",
                "basis": "observed",
            }],
        },
        "missing_data": [],
        "evidence_provenance": {"document_refs": ["wave-1:q42"], "evidence_urls": ["https://example.test/doc"]},
        "license": {"license_id": "test-license", "restrictions": ["research only"]},
        "privacy_status": "deidentified",
        "independent_review_status": "passed",
    }


def statuses(rows):
    return validate_rows(rows)["row_counts"]


def test_valid_explicit_operator_decision_accepted():
    report = validate_rows([valid_row()])
    assert report["row_counts"] == {"accepted": 1, "rejected": 0, "pending": 0}
    assert report["venture_counts"]["accepted"] == 1


def test_missing_independent_review_is_pending_not_counted():
    row = valid_row()
    row["independent_review_status"] = "pending"
    report = validate_rows([row])
    assert report["row_counts"]["pending"] == 1
    assert report["row_counts"]["accepted"] == 0
    assert "independent review not passed" in report["qualification_ledger_examples"][0]["pending_reasons"]


def test_randomized_assignment_not_operator_decision():
    row = valid_row()
    row["decision_actor"] = "experimenter"
    row["assignment_type"] = "randomized_treatment"
    report = validate_rows([row])
    assert report["row_counts"]["rejected"] == 1
    assert any("randomized assignment" in e for e in report["qualification_ledger_examples"][0]["errors"])


def test_future_information_in_pre_decision_state_is_leakage():
    row = valid_row()
    row["pre_decision_state"][0]["known_at"] = "2020-01-20"
    report = validate_rows([row])
    assert report["row_counts"]["rejected"] == 1
    assert any("leakage" in e for e in report["qualification_ledger_examples"][0]["errors"])


def test_duplicate_venture_level_outcome_does_not_inflate_count():
    first = valid_row("r1", "row-1", "v1")
    second = valid_row("r2", "row-2", "v1")
    second["decision_id"] = "d-r2"
    second["action"]["description"] = "hire a salesperson"
    report = validate_rows([first, second])
    assert report["row_counts"]["accepted"] == 1
    assert report["row_counts"]["rejected"] == 1
    assert any("duplicate venture-level outcome" in e for e in report["qualification_ledger_examples"][1]["errors"])


def test_duplicate_canonical_decision_rejected():
    first = valid_row("r1", "row-1", "v1")
    second = valid_row("r2", "row-2", "v1")
    report = validate_rows([first, second])
    assert report["row_counts"]["accepted"] == 1
    assert report["row_counts"]["rejected"] == 1
    assert any("duplicate canonical" in e for e in report["qualification_ledger_examples"][1]["errors"])


def test_documented_interval_is_pending_for_temporal_precision_review():
    row = valid_row()
    del row["decision_timestamp"]
    row["decision_interval"] = {"start": "2020-01-01", "end": "2020-01-31"}
    report = validate_rows([row])
    assert report["row_counts"]["pending"] == 1
    assert any("temporal precision" in p for p in report["qualification_ledger_examples"][0]["pending_reasons"])


def test_inferred_or_outcome_named_predictor_rejected():
    row = valid_row()
    row["pre_decision_state"].append({
        "name": "future_outcome_cash",
        "value": 1300,
        "observed_at": "2020-01-01",
        "known_at": "2020-01-05",
        "basis": "inferred",
    })
    report = validate_rows([row])
    assert report["row_counts"]["rejected"] == 1
    errors = report["qualification_ledger_examples"][0]["errors"]
    assert any("post-decision/outcome-named" in e for e in errors)
    assert any("banned evidence basis" in e or "basis not observed" in e for e in errors)


def test_time_split_detects_entity_overlap_and_outcome_leakage():
    train = valid_row("r1", "row-1", "v-shared")
    train["decision_timestamp"] = "2020-01-01T00:00:00Z"
    train["outcome_timestamp"] = "2020-02-02T00:00:00Z"
    eval_row = valid_row("r2", "row-2", "v-shared")
    eval_row["decision_timestamp"] = "2020-03-01T00:00:00Z"
    eval_row["outcome_timestamp"] = "2020-04-01T00:00:00Z"
    result = check_time_split([train, eval_row], "2020-02-01")
    assert result["entity_overlap_ventures"] == ["v-shared"]
    assert result["train_rows_with_outcome_after_split"] == ["r1"]
    assert result["leakage_detected"] is True


def test_jsonl_stream_validation_handles_malformed_rows(tmp_path):
    path = tmp_path / "corpus.jsonl"
    path.write_text(json.dumps(valid_row()) + "\n{malformed\n", encoding="utf-8")
    report, ledger = validate_jsonl_stream(path, registry_sources={"test-source"})
    assert report["total_rows"] == 2
    assert report["row_counts"]["accepted"] == 1
    assert report["row_counts"]["rejected"] == 1
    assert len(ledger) == 2


def test_unknown_registry_source_rejected(tmp_path):
    path = tmp_path / "corpus.jsonl"
    path.write_text(json.dumps(valid_row()) + "\n", encoding="utf-8")
    report, _ledger = validate_jsonl_stream(path, registry_sources={"other-source"})
    assert report["row_counts"]["accepted"] == 0
    assert report["row_counts"]["rejected"] == 1
    assert report["unknown_registry_sources"] == ["test-source"]


def test_legacy_venture_ledger_collect_api_preserved(tmp_path):
    path = tmp_path / "venture-a.jsonl"
    ws = VentureWorkspace(str(path), "venture-a", "test-business")
    ev = ws.add_evidence("cash observed", "test-source", "2020-01-01", "2020-01-01", "observed")
    prop = ws.draft_experiment(
        "hypothesis", "metric", 0.5, 0.0, "stop", ["none"], [ev["id"]],
        what_would_change="new evidence", failure_modes=["measurement failure"],
        permissions_needed=[])
    ws.review_experiment(prop["id"], "operator", True, 0.0)
    today = date.today().isoformat()
    ws.record_result(prop["id"], 0.5, "test-source", today, today)
    report = collect(tmp_path)
    assert report["decisions"] == 1
    assert report["decisions_with_outcomes"] == 1
    assert report["ventures"] == 1
    assert report["untrusted_ledgers"] == []


def test_date_only_timestamp_is_not_treated_as_exact_midnight():
    row = valid_row()
    row["decision_timestamp"] = "2020-01-10"
    report = validate_rows([row])
    assert report["row_counts"]["accepted"] == 0
    assert report["row_counts"]["pending"] == 1
    assert any("temporal precision" in p for p in report["qualification_ledger_examples"][0]["pending_reasons"])


def test_unknown_registry_source_rejects_pending_rows_too():
    row = valid_row()
    row["independent_review_status"] = "pending"
    report = validate_rows([row], registry_sources={"other-source"})
    assert report["row_counts"]["rejected"] == 1
    assert report["row_counts"]["pending"] == 0
    assert any("source_id not present" in e for e in report["qualification_ledger_examples"][0]["errors"])
