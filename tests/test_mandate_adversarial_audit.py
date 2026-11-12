"""Executable checks for mandate-adversarial-review-v1."""

import copy

from scripts.mandate_adversarial_audit import (ROOT, load_review,
                                                verify_review)


def test_current_review_is_complete_but_blocks_scale():
    result = verify_review(load_review(), ROOT)
    assert result["valid"] is True
    assert result["finding_count"] == 20
    assert result["severity_counts"]["critical"] == 4
    assert result["scale_ready"] is False
    assert {"AR-001", "AR-002", "AR-003", "AR-004"}.issubset(
        result["blocking_findings"])
    assert result["decision"]["autonomy_ceiling"] == "level_1_decision_advisor"


def test_open_blockers_cannot_be_paired_with_scale_pass():
    review = copy.deepcopy(load_review())
    review["decision"]["scale_gate"] = "pass"
    result = verify_review(review, ROOT)
    assert result["valid"] is False
    assert any("scale_gate must fail" in error for error in result["errors"])


def test_missing_lens_and_deliverable_coverage_are_rejected():
    review = copy.deepcopy(load_review())
    review["lenses"].remove("legal")
    del review["deliverable_coverage"]["D15"]
    result = verify_review(review, ROOT)
    assert result["valid"] is False
    assert any("six required review lenses" in error for error in result["errors"])
    assert any("exactly D01-D15" in error for error in result["errors"])


def test_duplicate_id_and_missing_or_escaping_evidence_are_rejected():
    review = copy.deepcopy(load_review())
    review["findings"][1]["id"] = review["findings"][0]["id"]
    review["findings"][0]["evidence"] = ["docs/does-not-exist.md", "../secret"]
    result = verify_review(review, ROOT)
    assert result["valid"] is False
    assert any("duplicate finding ids" in error for error in result["errors"])
    assert any("evidence missing" in error for error in result["errors"])
    assert any("evidence escapes repository" in error for error in result["errors"])
