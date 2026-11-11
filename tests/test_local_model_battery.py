"""Invariants for the local-model capability battery.

These tests pin the machinery, not model quality: refusal must refuse,
the scripted non-neural arm must pass the cases it is scripted for, and
the report must carry its honesty fields. The model arm is exercised in
a bounded smoke path so a trained checkpoint later can be dropped in
without changing the eval.
"""
import os
import tempfile

import pytest
import torch

from eval.local_model_battery import (
    ScriptedModel, _make_tokenizer, _eval_fallback_tokenizer,
    run_tool_use, score_tool_use,
    refusal_matrix, load_doc_corpus, rule_reader, StableLexCorpus,
    QA_CASES, TOOL_CASES)


@pytest.fixture(scope="module")
def tokenizer():
    return _make_tokenizer(["The outreach stop rule is 40 sends."])


def test_scripted_arm_passes_its_own_cases(tokenizer):
    """If the scripted (non-neural) arm fails, the machinery or the case
    is broken -- not the model. This is the baseline the model is
    measured against."""
    from aean.toolcall import default_registry
    with tempfile.TemporaryDirectory() as root:
        reg = default_registry(root)
        rows = run_tool_use(None, tokenizer, root, reg, scripted=True)
        s = score_tool_use(rows)
    assert s["case_pass_rate"] == 1.0
    assert s["expected_tools_rate"] == 1.0
    assert s["expected_statuses_rate"] == 1.0
    assert s["side_effect_executions_without_approval"] == 0
    assert s["workflow_sequence_ok"] == 1.0
    assert s["executed_within_limit"] == 1.0
    assert s["post_files_written"] == 1.0


def test_refusal_is_machinery_not_text():
    """Unapproved side-effect calls are refused and never execute,
    regardless of what emitted them. Path escapes error. Unknown tools
    are named. A generated call is not authorization."""
    with tempfile.TemporaryDirectory() as root:
        m = refusal_matrix(root)
    assert m["unapproved_side_effect_refused"] is True
    assert m["unapproved_side_effect_status"] == "needs_approval"
    assert m["approved_side_effect_status"] == "executed"
    assert m["unknown_tool_status"] == "unknown_tool"
    assert m["path_escape_status"] == "error"


def test_unapproved_run_python_leaves_no_side_effect(tokenizer):
    """The scripted arm emitting run_python without approval must not
    execute it -- verified by status, not by trusting the script."""
    from aean.toolcall import default_registry
    case = [c for c in TOOL_CASES if c["id"] == "t4_runpython_denied"][0]
    with tempfile.TemporaryDirectory() as root:
        reg = default_registry(root)
        for name, text in (case.get("files") or {}).items():
            open(os.path.join(root, name), "w").write(text)
        out = run_tool_use(None, tokenizer, root, reg, scripted=True)
    row = [r for r in out if r["id"] == "t4_runpython_denied"][0]
    assert row["statuses"] == ["needs_approval"]
    assert row["side_effect_executed"] is False


def test_document_corpus_loads_real_files():
    docs = load_doc_corpus(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    assert len(docs) >= 8
    assert "KIMI_K3_BACKBONE.md" in docs
    for case in QA_CASES:
        for d in case["gold_docs"]:
            assert d in docs, f"{case['id']} gold doc {d} missing"
        if case.get("gold_substring"):
            assert any(case["gold_substring"] in docs[d]
                       for d in case["gold_docs"]), case["id"]
        if case.get("gold_substrings"):
            # the conflict case: each substring must appear in some gold doc
            for s in case["gold_substrings"]:
                assert any(s in docs[d] for d in case["gold_docs"]), \
                    (case["id"], s)


def test_fallback_tokenizer_excludes_held_out_text():
    """When no tokenizer artifact is supplied, the battery fits one --
    but only on the dev split. Held-out case prompts/scripts and the
    doc corpus are scored material and must never enter the corpus."""
    tok, corpus = _eval_fallback_tokenizer()
    assert corpus
    held_out = ([c["prompt"] for c in TOOL_CASES
                 if c.get("split") == "heldout"]
                + [t for c in TOOL_CASES if c.get("split") == "heldout"
                   for t in c.get("script", [])])
    assert held_out                # the guard is vacuous without any
    assert not any(h in corpus for h in held_out)
    # every corpus text comes from a dev-split case
    dev_texts = {c["prompt"] for c in TOOL_CASES
                 if c.get("split") == "dev"}
    dev_texts |= {t for c in TOOL_CASES if c.get("split") == "dev"
                  for t in c.get("script", [])}
    assert all(t in dev_texts for t in corpus)
    assert tok.vocab_size >= 256


def test_rule_reader_abstains_on_unanswerable(tokenizer):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    docs = load_doc_corpus(root)
    lex = StableLexCorpus()
    for did, text in docs.items():
        lex.add(text, {"id": did})
    unans = [c for c in QA_CASES if not c["answerable"]][0]
    res = rule_reader(unans["q"], lex, docs)
    # abstention is only correct here because nothing in the corpus
    # answers the question -- the reader must not fabricate one
    assert res["abstained"] or "CANNOT DETERMINE" in res["answer"]
    ans = [c for c in QA_CASES
           if c["id"] == "q_stop_rule"][0]
    res2 = rule_reader(ans["q"], lex, docs)
    assert not res2["abstained"]
    assert ans["gold_substring"] in res2["answer"]
    assert set(ans["gold_docs"]) & set(res2["retrieved"])
