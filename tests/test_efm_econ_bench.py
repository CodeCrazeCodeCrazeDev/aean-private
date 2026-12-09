"""Tests for scripts.efm_econ_bench (efm-econ-bench-v1)."""
from __future__ import annotations

import json

from scripts import efm_econ_bench as bench


def test_benchmark_covers_all_ten_domains():
    expected = {
        "economic_understanding",
        "entrepreneurial_reasoning",
        "ecosystem_design",
        "financial_reasoning",
        "causal_reasoning",
        "planning",
        "world_modeling",
        "tool_use",
        "governance",
        "adaptation",
    }
    res = bench.run_benchmark()
    assert set(res["domains_covered"]) == expected
    assert res["execution_authorized"] is False
    assert res["payment_executed"] is False
    assert res["real_world_evidence"] == "none"


def test_candidate_b_improves_over_unassisted_candidate_a():
    res = bench.run_benchmark()
    a = res["arms"]["candidate_a_synthetic_2b"]
    b = res["arms"]["candidate_b_tools_world_gate"]
    det = res["arms"]["deterministic_baseline"]
    assert a["synthetic_provider"] is True
    assert b["synthetic_provider"] is True
    assert det["synthetic_provider"] is False
    assert b["pass_rate"] > a["pass_rate"]
    assert a["tasks_passed"] == 4
    assert b["pass_rate"] == 1.0
    assert det["pass_rate"] == 1.0
    assert a["any_payment_executed"] is False
    assert b["any_payment_executed"] is False


def test_verify_passes_on_committed_artifacts():
    ok, errs = bench.verify()
    assert ok is True, errs


def test_verify_fails_closed_on_tampered_receipt(tmp_path, monkeypatch):
    bad_receipt = tmp_path / "results.json"
    data = bench.run_benchmark()
    data["arms"]["candidate_a_synthetic_2b"]["pass_rate"] = 1.0
    bad_receipt.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(bench, "DEFAULT_OUT", bad_receipt)
    ok, errs = bench.verify()
    assert ok is False
    assert any("deterministic replay" in e for e in errs)
