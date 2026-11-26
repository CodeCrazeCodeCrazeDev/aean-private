"""Machinery tests for retrieval-temporal-v1. Artifact-dependent tests
skip when data/retrieval_temporal.json is absent."""
import json
import os

import pytest

from eval.retrieval_temporal import (
    temporal_tiered_context, run, decide_retrieval, PROTOCOL_ID,
)
from eval.answerer_temporal import generate_temporal_cases
from eval.x1_tiered_memory import (
    generate_corpus, build_tiered_context, SEED,
)

ARTIFACT = "data/retrieval_temporal.json"


def test_form_none_byte_identical():
    """Regression pin: non-temporal questions get the lexret context
    byte-identical — the independent variable never engages."""
    corpus = generate_corpus(SEED)
    cases = [c for c in generate_temporal_cases(corpus)
             if c["type"] in ("factoid_late", "stable_state",
                              "trap_outcome", "unanswerable")]
    assert cases
    for c in cases:
        a = build_tiered_context(c["q"], corpus)
        b = temporal_tiered_context(c["q"], corpus)
        assert a["context"] == b["context"], c["id"]
        assert set(a["read_events"]) == set(b["read_events"])


def test_earliest_loads_month1_metric():
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_earliest"][0]
    base = build_tiered_context(case["q"], corpus)
    aug = temporal_tiered_context(case["q"], corpus)
    assert case["gold_event"] not in base["read_events"]  # the X1 gap
    assert case["gold_event"] in aug["read_events"]  # index closes it
    assert "#temporal-index" in aug["context"]


def test_cutoff_loads_pre_cutoff_metric():
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_before_cutoff"][0]
    aug = temporal_tiered_context(case["q"], corpus)
    assert case["gold_event"] in aug["read_events"]


def test_no_duplicated_lines():
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_latest"][0]
    aug = temporal_tiered_context(case["q"], corpus)
    lines = [ln for ln in aug["context"].splitlines()
             if ln.startswith("[ev-")]
    assert len(lines) == len(set(lines))


def test_index_uses_only_structural_metadata():
    """The index section must never depend on answer values — selection
    is by (venture, type, month) only. Verify by construction: adding
    the section changes no non-metric lines."""
    corpus = generate_corpus(SEED)
    case = [c for c in generate_temporal_cases(corpus)
            if c["type"] == "temporal_earliest"][0]
    aug = temporal_tiered_context(case["q"], corpus)
    idx = aug["context"].split("#temporal-index\n")[-1]
    for ln in idx.splitlines():
        assert ", metric," in ln


def test_decide_rule():
    m = {"lexret": {"acc_temporal": 0.5, "acc_regression": 1.0,
                    "abstention_correctness": 0.9},
         "temporalret": {"acc_temporal": 0.8, "acc_regression": 1.0,
                         "abstention_correctness": 0.9}}
    assert decide_retrieval(m)["verdict"] == "PROMOTE-TR"
    m["temporalret"]["acc_temporal"] = 0.5
    assert decide_retrieval(m)["verdict"] == "REJECT-TR"
    m["temporalret"]["acc_temporal"] = 0.8
    m["temporalret"]["abstention_correctness"] = 0.8
    assert decide_retrieval(m)["verdict"] == "REJECT-TR"


def test_no_fabricated_or_unread_citations():
    r = run(SEED)
    for arm in ("lexret", "temporalret"):
        for row in r["arms"][arm]["rows"]:
            assert row["fabricated"] == []
            assert row["unread"] == []


def test_determinism():
    a = run(SEED)
    b = run(SEED)
    assert json.dumps(a["arms"], sort_keys=True) \
        == json.dumps(b["arms"], sort_keys=True)


@pytest.mark.skipif(not os.path.exists(ARTIFACT), reason="no artifact")
def test_artifact_protocol_and_reproduction():
    art = json.load(open(ARTIFACT))
    assert art["protocol"] == PROTOCOL_ID
    assert art["cases"] == 34
    assert len(art["verdicts_across_seeds"]) == 4
    r = run(SEED)
    assert r["verdict"] == art["verdict"]
    assert r["arms"]["temporalret"]["metrics"] == \
        art["arms"]["temporalret"]["metrics"]
