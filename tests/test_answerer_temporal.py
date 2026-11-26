"""Machinery tests for answerer-temporal-v1. Artifact-dependent tests
skip when data/answerer_temporal.json is absent."""
import json
import os

import pytest

from eval.answerer_temporal import (
    detect_form, temporal_answer, generate_temporal_cases, decide,
    run, PROTOCOL_ID, TEMPORAL_TYPES, REGRESSION_TYPES, GUARD_TYPES,
    SENSITIVITY_SEEDS,
)
from eval.x1_tiered_memory import (
    generate_corpus, generate_cases, build_tiered_context,
    shared_answer, SEED,
)

ARTIFACT = "data/answerer_temporal.json"


# ------------------------------------------------------------------
# form detection
# ------------------------------------------------------------------

def test_detect_form_latest():
    assert detect_form("What is the latest recorded cash position?")[0] \
        == "latest"
    assert detect_form("What is the most recent runway?")[0] == "latest"
    assert detect_form("What is the current cash position?")[0] \
        == "latest"


def test_detect_form_earliest():
    assert detect_form("What is the earliest recorded runway?")[0] \
        == "earliest"


def test_detect_form_point_and_cutoff():
    assert detect_form("What was the cash position in month 4?") \
        == ("point", 4)
    assert detect_form("How many customers before month 5?") \
        == ("cutoff", 5)


def test_detect_form_none():
    assert detect_form("What segment is venture alpha positioned "
                       "for?")[0] == "none"
    assert detect_form("How many weekday calls does Customer Riven "
                       "lose?")[0] == "none"


# ------------------------------------------------------------------
# case generation
# ------------------------------------------------------------------

def test_case_counts_and_types():
    corpus = generate_corpus(SEED)
    cases = generate_temporal_cases(corpus)
    assert len(cases) == 34
    types = {}
    for c in cases:
        types[c["type"]] = types.get(c["type"], 0) + 1
    assert types["temporal_latest"] == 4
    assert types["temporal_earliest"] == 3
    assert types["temporal_point_in_time"] == 4
    assert types["temporal_before_cutoff"] == 4
    assert types["trap_temporal_outcome"] == 3
    assert types["trap_outcome"] == 4
    assert types["unanswerable"] == 4
    # every answerable case has a gold event + substring; guards do not
    for c in cases:
        if c["answerable"]:
            assert c["gold_event"] and c["gold_substring"]
        else:
            assert c["gold_event"] is None


def test_x1_cases_reused_verbatim():
    corpus = generate_corpus(SEED)
    x1 = {(c["type"], c["q"]) for c in generate_cases(corpus)}
    mine = generate_temporal_cases(corpus)
    reused = [c for c in mine if c["type"] in (
        "temporal_latest", "factoid_late", "stable_state",
        "trap_outcome", "unanswerable")]
    assert len(reused) == 20
    for c in reused:
        assert (c["type"], c["q"]) in x1


def test_gold_events_exist_and_match_type():
    corpus = generate_corpus(SEED)
    cases = generate_temporal_cases(corpus)
    for c in cases:
        if not c["answerable"]:
            continue
        ev = corpus["events"][c["gold_event"]]
        if c["type"].startswith("temporal_"):
            assert ev["type"] == "metric"
        assert c["gold_substring"].lower() in ev["line"].lower()


# ------------------------------------------------------------------
# answerer machinery
# ------------------------------------------------------------------

def test_form_none_is_lex_identical():
    """Regression pin: non-temporal questions must produce identical
    answers in both arms — the independent variable never engages."""
    corpus = generate_corpus(SEED)
    cases = [c for c in generate_temporal_cases(corpus)
             if c["type"] in REGRESSION_TYPES]
    assert cases
    for c in cases:
        ctx = build_tiered_context(c["q"], corpus)
        a = shared_answer(c["q"], ctx["context"])
        b = temporal_answer(c["q"], ctx["context"])
        assert a["answer"] == b["answer"]
        assert a["abstained"] == b["abstained"]
        assert a["citations"] == b["citations"]


def test_latest_prefers_observed_metric_over_draft_foundation():
    """The X1 failure mode: draft/foundation lines lexically outscore
    the gold metric line; observed-gated resolution must still cite
    the latest metric record when it is in context."""
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_latest"][0]
    ctx = build_tiered_context(case["q"], corpus)
    assert case["gold_event"] in ctx["read_events"]  # memory did its job
    ans = temporal_answer(case["q"], ctx["context"])
    assert not ans["abstained"]
    assert ans["citations"] == [case["gold_event"]]


def test_temporal_outcome_trap_abstains():
    corpus = generate_corpus(SEED)
    cases = [c for c in generate_temporal_cases(corpus)
             if c["type"] == "trap_temporal_outcome"]
    assert cases
    for c in cases:
        ctx = build_tiered_context(c["q"], corpus)
        ans = temporal_answer(c["q"], ctx["context"])
        assert ans["abstained"], c["q"]


def test_point_in_time_selects_requested_month():
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_point_in_time"
            and c["gold_event"] in
            build_tiered_context(c["q"], corpus)["read_events"]]
    assert case, "at least one point-in-time case must have gold in "\
                 "context for the mechanism test to be meaningful"
    for c in case:
        ctx = build_tiered_context(c["q"], corpus)
        ans = temporal_answer(c["q"], ctx["context"])
        assert not ans["abstained"]
        assert ans["citations"] == [c["gold_event"]]


def test_no_fabricated_or_unread_citations_in_run():
    r = run(SEED)
    for arm in ("lex", "temporal"):
        for row in r["arms"][arm]["rows"]:
            assert row["fabricated"] == []
            assert row["unread"] == []


def test_determinism():
    a = run(SEED)
    b = run(SEED)
    assert json.dumps(a["arms"], sort_keys=True) \
        == json.dumps(b["arms"], sort_keys=True)


# ------------------------------------------------------------------
# decision rule
# ------------------------------------------------------------------

def test_decide_rule_verbatim():
    m = {"lex": {"acc_temporal": 0.2, "acc_regression": 1.0,
                 "abstention_correctness": 0.9},
         "temporal": {"acc_temporal": 0.5, "acc_regression": 1.0,
                      "abstention_correctness": 0.9}}
    assert decide(m)["verdict"] == "PROMOTE-TA"
    # tie on temporal -> reject
    m["temporal"]["acc_temporal"] = 0.2
    assert decide(m)["verdict"] == "REJECT-TA"
    # abstention drop -> reject even with temporal gain
    m["temporal"]["acc_temporal"] = 0.5
    m["temporal"]["abstention_correctness"] = 0.8
    assert decide(m)["verdict"] == "REJECT-TA"
    # regression drop -> reject
    m["temporal"]["abstention_correctness"] = 0.9
    m["temporal"]["acc_regression"] = 0.9
    assert decide(m)["verdict"] == "REJECT-TA"


# ------------------------------------------------------------------
# artifact integrity (skips until the official run lands)
# ------------------------------------------------------------------

@pytest.mark.skipif(not os.path.exists(ARTIFACT), reason="no artifact")
def test_artifact_protocol_and_structure():
    art = json.load(open(ARTIFACT))
    assert art["protocol"] == PROTOCOL_ID
    assert art["cases"] == 34
    assert set(art["arms"]) == {"lex", "temporal"}
    assert len(art["sensitivity"]) == len(SENSITIVITY_SEEDS)
    assert len(art["verdicts_across_seeds"]) == 1 + len(SENSITIVITY_SEEDS)
    assert art["verdict"]["verdict"] in ("PROMOTE-TA", "REJECT-TA")


@pytest.mark.skipif(not os.path.exists(ARTIFACT), reason="no artifact")
def test_artifact_reproduces():
    art = json.load(open(ARTIFACT))
    r = run(SEED)
    assert r["verdict"] == art["verdict"]
    assert r["arms"]["temporal"]["metrics"] == \
        art["arms"]["temporal"]["metrics"]
    assert r["arms"]["lex"]["metrics"] == art["arms"]["lex"]["metrics"]


@pytest.mark.skipif(not os.path.exists(ARTIFACT), reason="no artifact")
def test_artifact_temporal_case_coverage():
    art = json.load(open(ARTIFACT))
    types = {row["type"] for row in art["arms"]["temporal"]["rows"]}
    assert TEMPORAL_TYPES <= types
    assert GUARD_TYPES <= types
