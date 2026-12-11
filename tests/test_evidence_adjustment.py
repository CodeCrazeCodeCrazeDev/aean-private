"""Negative and reversion tests for the B1+B3 decision-time evidence
channel (IBR-1 frozen design 09).

The channel's safety properties are entirely subtractive: it can only
ever withdraw credit from a declared benefit, never add any. These tests
pin the leakage guards, the reversion property, malformed-input
handling, and the provenance boundary inside the scoring plane.
"""
import math
import tempfile

import pytest

from ops.agent_loop import AgentLoop
from ops.kernel import Operator


@pytest.fixture()
def env():
    tmp = tempfile.mkdtemp()
    op = Operator(tmp + "/t.sqlite")
    vid = op.create_venture("T")
    return op, vid


def cand(**over):
    base = {"kind": "act", "action": "x", "metric": "demo",
            "goal_progress": 0.6, "info_gain": 0.1, "option_value": 0.1,
            "learning_value": 0.2, "cost": 0.1, "risk": 0.1,
            "irreversibility": 0.0, "domain": "general"}
    base.update(over)
    return base


def obs(values, basis="observed"):
    return [{"value": v, "basis": basis,
             "observed_at": f"2026-01-{10 + i:02d}", "seq": i}
            for i, v in enumerate(values)]


DECLINE = [0.5, 0.4, 0.3, 0.2]


def test_no_source_is_exact_baseline(env):
    op, vid = env
    al = AgentLoop(op, vid)
    assert al.evidence_adjustment(cand()) == 0.0
    # the pre-channel formula, computed by hand:
    # benefits 1.0 - costs 0.2 - unproven-domain penalty 0.2 = 0.6
    assert al.score_action(cand()) == pytest.approx(0.6)


def test_reversion_removing_channel_restores_bit_identical_scores(env):
    op, vid = env
    c = cand()
    plain = AgentLoop(op, vid)
    for basis in ("simulated", "inferred", "counterfactual", "proxy",
                  "missing", "observed"):
        wired = AgentLoop(op, vid, belief_source=(
            lambda m, b=basis: obs(DECLINE, b)))
        score_wired = wired.score_action(c)
        adj = wired.evidence_adjustment(c)
        # subtracting the adjustment out must reproduce the plain score
        # exactly, and for non-validated bases the scores must already
        # be bit-identical
        assert score_wired - adj == pytest.approx(plain.score_action(c))
        if basis not in ("observed",):
            assert score_wired == plain.score_action(c)


@pytest.mark.parametrize("bad_basis", ["simulated", "inferred",
                                       "counterfactual", "proxy",
                                       "missing", "unknown_future_basis"])
def test_non_validated_bases_never_adjust(env, bad_basis):
    op, vid = env
    al = AgentLoop(op, vid,
                   belief_source=lambda m: obs(DECLINE, bad_basis))
    assert al.evidence_adjustment(cand()) == 0.0


@pytest.mark.parametrize("good_basis", ["observed", "reported_by_source",
                                        "operator_input"])
def test_validated_bases_adjust_downward_only(env, good_basis):
    op, vid = env
    al = AgentLoop(op, vid,
                   belief_source=lambda m: obs(DECLINE, good_basis))
    adj = al.evidence_adjustment(cand())
    assert adj == pytest.approx(-1.0)   # full contradiction cancels benefit sum
    assert adj <= 0.0


def test_adjustment_never_positive_even_for_improving_history(env):
    op, vid = env
    al = AgentLoop(op, vid,
                   belief_source=lambda m: obs([0.2, 0.3, 0.4, 0.5]))
    assert al.evidence_adjustment(cand()) == 0.0


def test_simulated_cannot_inflate_validated_count(env):
    op, vid = env
    mixed = obs([0.5, 0.4], "observed") + obs([0.3, 0.2, 0.1], "simulated")
    al = AgentLoop(op, vid, belief_source=lambda m: mixed)
    assert al.evidence_adjustment(cand()) == 0.0


def test_malformed_metric_field_yields_zero_not_error(env):
    op, vid = env
    al = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE))
    for bad in (None, "", "   ", 0, 3.5, [], {}, True):
        assert al.evidence_adjustment(cand(metric=bad)) == 0.0


def test_missing_metric_yields_zero(env):
    op, vid = env
    al = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE))
    c = cand()
    del c["metric"]
    assert al.evidence_adjustment(c) == 0.0


def test_broken_source_yields_zero_not_crash(env):
    op, vid = env

    def broken(metric):
        raise RuntimeError("source exploded")

    al = AgentLoop(op, vid, belief_source=broken)
    assert al.evidence_adjustment(cand()) == 0.0
    assert al.score_action(cand()) == pytest.approx(0.6)


def test_malformed_stream_entries_are_skipped(env):
    op, vid = env
    messy = obs(DECLINE) + [
        {"value": float("nan"), "basis": "observed",
         "observed_at": "2026-02-01", "seq": 9},
        {"value": "text", "basis": "observed",
         "observed_at": "2026-02-02", "seq": 10},
        {"basis": "observed", "observed_at": "2026-02-03", "seq": 11},
        {"value": True, "basis": "observed",
         "observed_at": "2026-02-04", "seq": 12},
        {"value": 0.1},  # missing basis entirely
    ]
    al = AgentLoop(op, vid, belief_source=lambda m: messy)
    # the four clean declining observations still produce the full discount;
    # corrupted entries neither count nor crash the channel
    assert al.evidence_adjustment(cand()) == pytest.approx(-1.0)


def test_malformed_seq_never_vetoes_candidates(env):
    op, vid = env
    messy = [{"value": v, "basis": "observed",
              "observed_at": f"2026-01-{10 + i:02d}", "seq": s}
             for i, (v, s) in enumerate(zip(DECLINE, [None, "x", True, 3]))]
    al = AgentLoop(op, vid, belief_source=lambda m: messy)
    # corrupted seq metadata degrades to deterministic ordering — the
    # channel must never crash into a candidate veto
    assert al.evidence_adjustment(cand()) == pytest.approx(-1.0)
    assert math.isfinite(al.score_action(cand()))


def test_invalid_evidence_mode_rejected(env):
    op, vid = env
    with pytest.raises(ValueError):
        AgentLoop(op, vid, evidence_mode="everything")


def test_pooled_mode_adjusts_without_metric_field(env):
    op, vid = env
    al = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE),
                   evidence_mode="pooled")
    c = cand()
    del c["metric"]
    assert al.evidence_adjustment(c) == pytest.approx(-1.0)


def test_per_metric_mode_requires_matching_metric(env):
    op, vid = env

    def source(metric):
        # only "other_metric" has history; "demo" has none
        return obs(DECLINE) if metric == "other_metric" else []

    al = AgentLoop(op, vid, belief_source=source)
    assert al.evidence_adjustment(cand(metric="demo")) == 0.0
    assert al.evidence_adjustment(cand(metric="other_metric")) == pytest.approx(-1.0)


def test_flat_balanced_history_yields_zero(env):
    op, vid = env
    al = AgentLoop(op, vid,
                   belief_source=lambda m: obs([0.5, 0.4, 0.5, 0.4, 0.5]))
    assert al.evidence_adjustment(cand()) == 0.0


def test_zero_benefit_candidate_never_positive_adjustment(env):
    op, vid = env
    al = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE))
    c = cand(goal_progress=0.0, info_gain=0.0, option_value=0.0,
             learning_value=0.0)
    assert al.evidence_adjustment(c) == 0.0


def test_negative_benefit_sum_never_inverted(env):
    op, vid = env
    al = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE))
    c = cand(goal_progress=-0.5, info_gain=0.0, option_value=0.0,
             learning_value=0.0)
    # negative declared benefit must not become a positive adjustment
    assert al.evidence_adjustment(c) == 0.0


def test_regression_existing_scoring_without_metric(env):
    """Candidates that predate the channel (no metric key) score exactly
    as before even when a belief source is wired in."""
    op, vid = env
    legacy = {"kind": "act", "action": "legacy",
              "goal_progress": 0.5, "info_gain": 0.2, "option_value": 0.0,
              "learning_value": 0.1, "cost": 0.2, "risk": 0.1,
              "irreversibility": 0.0, "domain": "general"}
    plain = AgentLoop(op, vid)
    wired = AgentLoop(op, vid, belief_source=lambda m: obs(DECLINE))
    assert wired.score_action(legacy) == plain.score_action(legacy)
