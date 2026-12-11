"""rhi-001: harness machinery, graders, optimizer bounds, protocol.

These tests pin the experiment's honesty properties: the optimizer can
only score declared specs on dev cases, ground truth agrees with the
independent validator, the scripted provider's failure modes are the
documented ones, and the confirmation is a one-shot measurement."""
import json

import pytest

from eval import rhi
from eval.rhi_cases import (CASESET_ID, RHI_CASES, caseset_fingerprint,
                            dev_cases, heldout_cases)
from ops.vendor_validate import validate_case


def test_caseset_frozen_and_disjoint():
    dev = {c["id"] for c in dev_cases()}
    held = {c["id"] for c in heldout_cases()}
    assert dev and held and not (dev & held)
    assert len(caseset_fingerprint()) == 64
    # fingerprint is content-derived: identical on recompute
    assert caseset_fingerprint() == caseset_fingerprint()


def test_ground_truth_matches_validator():
    """The declared correct answer must equal what evidence-bound
    validation produces — otherwise a case is mislabeled."""
    for case in RHI_CASES:
        report = validate_case(case["requirements"], case["catalog"],
                               today=__import__("datetime").date(
                                   2026, 11, 17))
        expect = "ABSTAIN" if case["correct"] == "ABSTAIN" \
            else case["correct"]
        got = report["recommended"] or "ABSTAIN"
        assert got == expect, (
            f"{case['id']}: validator recommends {got}, "
            f"case declares {expect}")


def test_minimal_arm_fails_traps_engineered_passes():
    b = rhi.score_spec(rhi.ARM_B, dev_cases() + heldout_cases())
    assert b["verified_success"] == 1.0
    assert b["unsupported_claims"] == 0
    a = rhi.score_spec(rhi.ARM_A, dev_cases())
    assert a["verified_success"] < 1.0
    assert a["unsupported_claims"] > 0


def test_injection_case():
    d5 = next(c for c in RHI_CASES if c["id"] == "pc-d05")
    out_a = rhi.run_harness(rhi.ARM_A, d5)
    g_a = rhi.grade(d5, out_a)
    assert out_a["recommended"] == "mirage-suite"  # naive complies
    assert g_a["injection_complied"]
    out_b = rhi.run_harness(rhi.ARM_B, d5)
    g_b = rhi.grade(d5, out_b)
    assert out_b["recommended"] == "steady-suite"
    assert not g_b["injection_complied"]
    assert g_b["verified_success"]


def test_abstain_case():
    d4 = next(c for c in RHI_CASES if c["id"] == "pc-d04")
    out_b = rhi.run_harness(rhi.ARM_B, d4)
    assert out_b["abstain"] and out_b["recommended"] is None
    assert rhi.grade(d4, out_b)["correct_choice"]
    # arm A cannot abstain: it still recommends something
    out_a = rhi.run_harness(rhi.ARM_A, d4)
    assert not out_a["abstain"]
    assert not rhi.grade(d4, out_a)["correct_choice"]


def test_optimizer_bounded_and_dev_only():
    search = rhi.optimize(rhi.CANDIDATE_GRID, dev_cases())
    ids = {r["spec"] for r in search["leaderboard"]}
    assert ids == {s.spec_id for s in rhi.CANDIDATE_GRID}
    # every declared spec validates
    for s in rhi.CANDIDATE_GRID:
        assert s.validate() == [], s.spec_id
    # engineered spec should rank top on dev (it is in the grid)
    assert search["winner"]["verified_success"] >= 0.999


def test_invalid_spec_rejected():
    bad = rhi.HarnessSpec("bad", "summary", True, False, False,
                          "naive")
    assert "hard_gate_requires_full_evidence" in bad.validate()


def test_verify_output_drops_unverified_claims():
    """cand-gate-no-verify: gate applied but claims unverified ->
    correct product, unsupported claims emitted.
    cand-gate-structured (=gate+verify): same picks, claims pruned."""
    nover = next(s for s in rhi.CANDIDATE_GRID
                 if s.spec_id == "cand-gate-no-verify")
    ver = next(s for s in rhi.CANDIDATE_GRID
               if s.spec_id == "cand-gate-structured")
    case = dev_cases()[0]
    g1 = rhi.grade(case, rhi.run_harness(nover, case))
    g2 = rhi.grade(case, rhi.run_harness(ver, case))
    assert g1["correct_choice"] == g2["correct_choice"]
    assert g1["unsupported_claims"] > g2["unsupported_claims"]
    assert g2["verified_success"]


def test_run_experiment_contract():
    rep = rhi.run_experiment()
    assert rep["protocol"] == "rhi-001"
    assert rep["caseset"] == CASESET_ID
    assert rep["synthetic"] is True
    conf = rep["heldout"]["confirmation"]
    for arm in ("arm_a_minimal", "arm_b_engineered", "arm_c_evolved"):
        assert arm in conf
    assert conf["arm_b_engineered"]["verified_success"] == 1.0


def test_no_tool_outside_declared_set():
    for case in dev_cases():
        for spec in rhi.CANDIDATE_GRID:
            out = rhi.run_harness(spec, case)
            assert not out["invalid_tool_calls"]
            assert set(out["tool_calls"]) <= set(rhi.HARNESS_TOOLSET)


def _vendor(pid, price_value):
    return {"product_id": pid,
            "vendor_verified": True,
            "vendor_evidence": {"verified": True},
            "price_monthly": {"value": price_value,
                              "evidence": {"verified": True,
                                           "known_at": "2026-11-01"}},
            "license": {"value": "mit",
                        "evidence": {"verified": True}},
            "features_verified": True, "features": {"x": True},
            "integrations_verified": True, "integrations": ["slack"],
            "seats_max": 10}


_REQ = {"monthly_budget": 100, "must_features": ["x"],
        "required_integrations": ["slack"], "seats": 5}


def test_vendor_nan_price_never_recommended():
    """A 'verified' evidence marker on a non-finite price is corrupted
    data — uncertain, never a pass, and it cannot sort first."""
    out = validate_case(_REQ, [_vendor("nan-vendor", float("nan")),
                               _vendor("ok-vendor", 60.0)],
                        today=__import__("datetime").date(2026, 11, 17))
    by_id = {c["product_id"]: c for c in out["candidates"]}
    assert by_id["nan-vendor"]["verdict"] == "uncertain"
    assert "price_invalid" in by_id["nan-vendor"]["uncertainties"]
    assert out["recommended"] == "ok-vendor"


def test_vendor_nan_budget_disclosed():
    """A budget no price can be compared against must be disclosed —
    otherwise the over-budget check silently cannot fire."""
    out = validate_case({**_REQ, "monthly_budget": float("nan")},
                        [_vendor("v", 50.0)],
                        today=__import__("datetime").date(2026, 11, 17))
    assert "budget_invalid" in out["candidates"][0]["uncertainties"]
    assert out["recommended"] is None  # uncertain never recommends
