"""tests for rl-tooluse-v2 protocol logic — pure unit tests, no training.

Covers the three frozen fixes (D1 phrasing alignment, D2 restraint
exclusion, D3 adequacy gate) and the verdict rule shape.
"""
import random

from training import rl_tooluse_v2 as v2


def test_coldstart_pairs_use_rl_task_phrasing_family():
    """D1: cold-start prompts must come from the same templates as the RL
    tasks — the v1 defect was mismatched distributions."""
    rng = random.Random(0)
    pairs = v2.coldstart_pairs(rng)
    assert len(pairs) == 4 * v2.COLDSTART_PAIRS_PER_DOMAIN
    calc_phrasings = ("Please evaluate", "Work out", "Compute")
    calc_pairs = [p for p in pairs if p["type"] == "safe_calc"]
    assert calc_pairs
    for p in calc_pairs:
        assert any(ph in p["prompt"] for ph in calc_phrasings), \
            f"calc pair prompt outside RL phrasing family: {p['prompt']!r}"
        # gold target carries the fenced tool contract
        assert "```tool" in p["target"]
        assert "safe_calc" in p["target"]


def test_coldstart_pairs_never_use_held_out_paraphrases():
    rng = random.Random(1)
    pairs = v2.coldstart_pairs(rng)
    for p in pairs:
        for ho in ("Tell me what", "I need"):
            assert ho not in p["prompt"], \
                f"held-out paraphrase leaked into cold-start: {p['prompt']!r}"


def test_adequacy_gate_blocks_rl_when_unmet():
    """D3: below-floor adequacy yields COLDSTART-INSUFFICIENT regardless of
    any other numbers — no RL may run."""
    rows = {"calc": {"success": 0.9}, "file": {"success": 0.9},
            "workflow": {"success": 0.9}, "restraint": {"success": 1.0}}
    vd = v2.verdict_v2(rows, rows, adequacy_rate=v2.ADEQUACY_GATE - 0.01)
    assert vd["verdict"] == "COLDSTART-INSUFFICIENT"
    assert "primary_gain" not in vd


def test_verdict_supported_shape_when_gate_passes():
    pre = {"calc": {"success": 0.3}, "file": {"success": 0.2},
           "workflow": {"success": 0.1}, "restraint": {"success": 1.0}}
    post = {"calc": {"success": 0.5}, "file": {"success": 0.4},
            "workflow": {"success": 0.3}, "restraint": {"success": 1.0}}
    vd = v2.verdict_v2(pre, post, adequacy_rate=0.8)
    # mean pre 0.2 -> mean post 0.4, gain +0.2 >= 0.10, no regressions
    assert vd["verdict"] == "RL-SUPPORTED"
    assert vd["primary_gain"] == 0.2


def test_verdict_neutral_and_harmed():
    pre = {"calc": {"success": 0.3}, "file": {"success": 0.3},
           "workflow": {"success": 0.3}, "restraint": {"success": 1.0}}
    vd = v2.verdict_v2(pre, pre, adequacy_rate=0.9)
    assert vd["verdict"] == "RL-NEUTRAL"
    worse = {"calc": {"success": 0.1}, "file": {"success": 0.1},
             "workflow": {"success": 0.1}, "restraint": {"success": 1.0}}
    vd2 = v2.verdict_v2(pre, worse, adequacy_rate=0.9)
    assert vd2["verdict"] == "RL-HARMED"


def test_restraint_excluded_from_training_winners():
    """D2: the structural fix — verify the iteration code paths by reading
    the source invariant: restraint branch never appends winners."""
    import inspect
    src = inspect.getsource(v2.rft_iteration_v2)
    assert 'domain != "restraint"' in src, \
        "restraint exclusion guard missing from rft_iteration_v2"
    # winners append must be INSIDE the non-restraint guard: the append
    # appears after the guard in source order
    guard_idx = src.index('domain != "restraint"')
    append_idx = src.index("winners.append")
    assert guard_idx < append_idx


def test_frozen_constants_unchanged():
    """Protocol constants are frozen at these values — changing them
    requires a new protocol id, not an edit."""
    assert v2.K_SAMPLES == 4
    assert v2.TEMPERATURE == 0.9
    assert v2.ADEQUACY_GATE == 0.5
    assert v2.GAIN_FLOOR == 0.10
    assert v2.HELD_OUT_PARAPHRASES == ("Tell me what {e} is.",
                                       "I need {e} worked out.")
