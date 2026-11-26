"""Tests for the x1-tiered-memory-v1 experiment machinery.

These tests pin the machinery, not the outcome: whatever the official
run measures, these invariants must hold for the measurement to mean
anything.
"""
import re

import pytest

from eval.x1_tiered_memory import (
    ABSTAIN_OVERLAP, DIGEST_MAX_LINES, PROTOCOL_ID, SEED, TOPK_CHUNKS,
    TRUNC_CHARS, WINDOW_N, build_baseline_context,
    build_tiered_context, decide, digest_lines, generate_cases,
    generate_corpus, grade_case, run, shared_answer, _sha12,
)


@pytest.fixture(scope="module")
def corpus():
    return generate_corpus()


@pytest.fixture(scope="module")
def cases(corpus):
    return generate_cases(corpus)


# ---------- corpus integrity ----------

def test_corpus_generation_deterministic():
    a, b = generate_corpus(), generate_corpus()
    assert a["files"] == b["files"]
    assert sorted(a["events"]) == sorted(b["events"])
    assert a["ventures"] == b["ventures"]


def test_corpus_event_line_format(corpus):
    for fid, text in corpus["files"].items():
        for line in text.splitlines():
            assert re.match(r"^\[ev-[\w]+-\d{4}\] \(2026-\d{2}-\d{2}, "
                            r"\w+, \w+\) ", line), line


def test_gold_substrings_present(corpus, cases):
    """Every answerable case's gold substring must be verbatim inside
    its gold event — otherwise the case is broken, not hard."""
    for c in cases:
        if not c["answerable"]:
            continue
        ev = corpus["events"][c["gold_event"]]
        assert c["gold_substring"] in ev["text"], (c["id"], ev["text"])


def test_case_type_mix(cases):
    counts = {}
    for c in cases:
        counts[c["type"]] = counts.get(c["type"], 0) + 1
    # predeclared mix: parity types, granularity types, recency types
    # and abstention types must all be present
    for ty in ("factoid_early", "factoid_late", "temporal_latest",
               "stable_state", "trap_outcome", "unanswerable"):
        assert counts.get(ty, 0) >= 3, (ty, counts)
    assert sum(counts.values()) == 23


def test_late_factoid_outside_baseline_truncation(corpus, cases):
    """The factoid_late design claim: the gold event's position in its
    file is beyond the first-1200-chars baseline window — otherwise
    the type measures nothing."""
    for c in cases:
        if c["type"] != "factoid_late":
            continue
        fid = next(iter(c["gold_units"]))
        ev = corpus["events"][c["gold_event"]]
        pos = corpus["files"][fid].index(ev["line"])
        assert pos > TRUNC_CHARS, (c["id"], pos)


def test_early_factoid_inside_baseline_truncation(corpus, cases):
    for c in cases:
        if c["type"] != "factoid_early":
            continue
        fid = next(iter(c["gold_units"]))
        ev = corpus["events"][c["gold_event"]]
        pos = corpus["files"][fid].index(ev["line"])
        assert pos + len(ev["line"]) < TRUNC_CHARS, (c["id"], pos)


# ---------- arm construction ----------

def test_baseline_context_truncation_bound(corpus, cases):
    for c in cases[:4]:
        ctx = build_baseline_context(c["q"], corpus)
        for section in ctx["context"].split("\n\n"):
            lines = section.splitlines()
            body = "\n".join(lines[1:])
            assert len(body) <= TRUNC_CHARS


def test_digest_hash_binding(corpus):
    fid = next(iter(corpus["files"]))
    d = digest_lines(fid, corpus["files"][fid])
    assert _sha12(corpus["files"][fid]) in d["header"]
    assert len(d["lines"]) <= DIGEST_MAX_LINES
    # digest lines are verbatim source lines — extractive, never written
    for ln in d["lines"]:
        assert ln in corpus["files"][fid]


def test_digest_compresses_metric_series(corpus):
    """A digest must not carry the whole monthly metric series — at
    most one metric line (the latest) per file."""
    fid = next(iter(corpus["files"]))
    d = digest_lines(fid, corpus["files"][fid])
    metric_lines = [ln for ln in d["lines"] if ", metric, " in ln]
    assert len(metric_lines) <= 1


def test_tiered_context_dedupes(corpus, cases):
    for c in cases[:6]:
        ctx = build_tiered_context(c["q"], corpus)
        ids = re.findall(r"\[(ev-[\w-]+)\]", ctx["context"])
        assert len(ids) == len(set(ids)), c["id"]


def test_tiered_window_is_recent(corpus, cases):
    ctx = build_tiered_context(cases[0]["q"], corpus)
    sec = ctx["context"].split("#window\n")[1].split("\n\n")[0]
    win_lines = [ln for ln in sec.splitlines() if ln.startswith("[ev-")]
    assert len(win_lines) <= WINDOW_N
    all_evs = sorted(corpus["events"].values(),
                     key=lambda e: (e["month"], e["day"], e["seq"],
                                    e["id"]))
    latest_ids = {e["id"] for e in all_evs[-WINDOW_N:]}
    for ln in win_lines:
        eid = re.match(r"\[(ev-[\w-]+)\]", ln).group(1)
        assert eid in latest_ids


def test_arms_use_same_similarity():
    """Both arms index with StableLexCorpus — the deterministic version
    of the current hashed-BoW retrieval. Structural guard: no second
    similarity implementation may creep into the module."""
    import inspect
    import eval.x1_tiered_memory as mod
    src = inspect.getsource(mod)
    assert "def _cos" not in src and "def _vec" not in src
    assert src.count("StableLexCorpus()") >= 3  # file, chunk levels


# ---------- shared answerer ----------

def test_answerer_abstains_on_empty_context():
    ans = shared_answer("anything at all", "")
    assert ans["abstained"]


def test_answerer_entity_gating():
    ctx = ("[ev-a-0001] (2026-01-01, evidence, observed) Customer "
           "Riven interview: loses 5 weekday calls worth $80 each.\n"
           "[ev-a-0002] (2026-01-02, evidence, observed) Customer "
           "Noor interview: loses 9 weekday calls worth $90 each.")
    ans = shared_answer("How many weekday calls does customer Noor "
                        "lose?", ctx)
    assert not ans["abstained"]
    assert "9 weekday calls" in ans["answer"]
    assert ans["citations"] == ["ev-a-0002"]


def test_answerer_outcome_guard():
    ctx = ("[ev-a-0001] (2026-01-01, draft, simulated) Draft proposal "
           "(never sent): outreach would test whether a reply rate of "
           "0.40 is reachable for venture alpha.")
    ans = shared_answer("What reply rate did venture alpha achieve?",
                        ctx)
    assert ans["abstained"]


# ---------- grading ----------

def test_grader_detects_fabricated_citation(corpus, cases):
    case = next(c for c in cases if c["answerable"])
    ctx = build_tiered_context(case["q"], corpus)
    ans = {"answer": "x [ev-cite:ev-fake-9999]", "abstained": False,
           "citations": ["ev-fake-9999"]}
    row = grade_case(case, ans, ctx, corpus)
    assert row["fabricated"] == ["ev-fake-9999"]
    assert row["supported"] is False


def test_grader_detects_unread_citation(corpus, cases):
    case = next(c for c in cases if c["answerable"])
    ctx = build_tiered_context(case["q"], corpus)
    # a real event that is not in context must fail fidelity if cited
    absent = next(eid for eid in corpus["events"]
                  if eid not in ctx["read_events"])
    ans = {"answer": "x", "abstained": False, "citations": [absent]}
    row = grade_case(case, ans, ctx, corpus)
    assert row["unread"] == [absent]
    assert row["supported"] is False


# ---------- decision rule strictness ----------

def _metrics(acc_b, acc_t, words_b, words_t, abst_b=1.0, abst_t=1.0):
    return {
        "baseline": {"supported_citation_accuracy": acc_b,
                     "mean_context_words": words_b,
                     "abstention_correctness": abst_b},
        "tiered": {"supported_citation_accuracy": acc_t,
                   "mean_context_words": words_t,
                   "abstention_correctness": abst_t},
    }


def test_decision_rule_keep():
    d = decide(_metrics(0.5, 0.7, 400, 300))
    assert d["verdict"] == "KEEP-L2"


def test_decision_rule_ties_fail():
    assert decide(_metrics(0.7, 0.7, 400, 300))["verdict"] == "DELETE-L2"
    assert decide(_metrics(0.5, 0.7, 300, 300))["verdict"] == "DELETE-L2"


def test_decision_rule_either_fail_deletes():
    assert decide(_metrics(0.8, 0.7, 400, 300))["verdict"] == "DELETE-L2"
    assert decide(_metrics(0.5, 0.7, 400, 500))["verdict"] == "DELETE-L2"


def test_decision_rule_abstention_guard():
    d = decide(_metrics(0.5, 0.7, 400, 300, abst_b=1.0, abst_t=0.5))
    assert d["guard_abstention_drop"] is True


# ---------- end-to-end reproducibility ----------

@pytest.mark.slow
def test_run_reproducible():
    r1, r2 = run(), run()
    assert r1["protocol_id"] == PROTOCOL_ID
    assert r1["metrics"] == r2["metrics"]
    assert r1["decision"] == r2["decision"]
    assert r1["predeclared"]["seed"] == SEED
    for arm in ("baseline", "tiered"):
        m = r1["metrics"][arm]
        assert m["n_fabricated_citations"] == 0
        assert m["n_unread_citations"] == 0


@pytest.mark.slow
def test_run_within_cpu_hour_cap():
    r = run()
    # 2 CPU-hours is the cap; the run is seconds even on this box —
    # record the margin honestly (co-tenancy can slow it 2-20x)
    assert r["wall_seconds"] < 7200 / 20
