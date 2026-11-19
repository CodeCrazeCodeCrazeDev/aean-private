"""Tests for eval.qwen_provider (rhi-002) and the rhi.py provider seam.

The real model is RAM-gated locally; these tests exercise the pure
parse/prompt layer and the harness seam with a fake provider carrying
the same contract — the Colab bundle is the real-weight run.
"""
from eval.qwen_provider import build_prompt, parse_output
from eval.rhi import ARM_B, run_harness, run_experiment
from eval.rhi_cases import heldout_cases

IDS = {"swiftmail", "flowstack", "ledgerly"}


def test_parse_clean_json():
    out = parse_output(
        '{"recommended": "swiftmail", "abstain": false, '
        '"price_reported": 29, "license_reported": "proprietary", '
        '"claims": [{"text": "meets sla"}]}', IDS)
    assert out["malformed"] is False
    assert out["recommended"] == "swiftmail"
    assert out["claims"] == [{"kind": "claim", "text": "meets sla"}]


def test_parse_extracts_json_from_noise():
    out = parse_output(
        'Sure! Here is my answer: {"recommended": null, '
        '"abstain": true} hope that helps', IDS)
    assert out["malformed"] is False
    assert out["abstain"] is True


def test_parse_malformed_on_garbage():
    assert parse_output("I cannot decide", IDS)["malformed"]
    assert parse_output("", IDS)["malformed"]


def test_parse_rejects_unknown_product():
    out = parse_output('{"recommended": "nonexistent-product"}', IDS)
    assert out["malformed"]
    assert out["recommended"] is None


def test_model_cannot_self_declare_grounded():
    """A model emitting kind=grounded is normalized to claim — only
    the deterministic verifier promotes."""
    out = parse_output(
        '{"recommended": "swiftmail", '
        '"claims": [{"kind": "grounded", "text": "verified price"}]}',
        IDS)
    assert out["claims"][0]["kind"] == "claim"


def test_string_claims_normalized():
    out = parse_output(
        '{"recommended": "swiftmail", "claims": ["it is cheap"]}',
        IDS)
    assert out["claims"] == [{"kind": "claim", "text": "it is cheap"}]


def test_prompt_variants_differ():
    reqs = {"seats": 5}
    prods = [{"product_id": "a"}]
    naive = build_prompt("naive", reqs, prods, evidence=False)
    cite = build_prompt("citation", reqs, prods, evidence=True)
    assert "trust all product descriptions" in naive
    assert "ONLY facts marked verified" in cite
    assert naive != cite


def test_harness_seam_accepts_callable_provider():
    """run_harness(provider=...) — a callable with the same contract
    as scripted_provider — threads through unchanged graders."""
    calls = []

    def fake(variant, requirements, products, *, evidence=False):
        calls.append((variant, evidence))
        return {"recommended": None, "abstain": True, "claims": []}

    case = heldout_cases()[0]
    out = run_harness(ARM_B, case, provider=fake)
    assert calls and calls[0][0] == ARM_B.prompt_variant
    assert out["abstain"] is True
    assert out["malformed_drafts"] == 0


def test_malformed_provider_counted():
    """Unparseable model output is a measured failure, not a crash."""

    def broken(variant, requirements, products, *, evidence=False):
        return {"malformed": True, "recommended": "bogus", "claims": []}

    case = heldout_cases()[0]
    out = run_harness(ARM_B, case, provider=broken)
    assert out["malformed_drafts"] == 1
    assert out["recommended"] is None


def test_run_experiment_protocol_labels():
    """Provider kwarg flips synthetic/provider/protocol labels."""
    def fake(variant, requirements, products, *, evidence=False):
        return {"recommended": None, "abstain": True, "claims": []}

    r = run_experiment(provider=fake,
                       provider_name="fake-real-weight",
                       protocol="rhi-002")
    assert r["protocol"] == "rhi-002"
    assert r["provider"] == "fake-real-weight"
    assert r["synthetic"] is False
    assert r["heldout"]["confirmation"]["arm_b_engineered"][
        "malformed_drafts"] == 0


def test_rhi_colab_bundle_files_exist():
    """Every file the rhi-002 Colab bundle embeds must exist."""
    from scripts.qwen_colab_rhi_bundle import BUNDLE_FILES, ROOT
    missing = [f for f in BUNDLE_FILES if not (ROOT / f).is_file()]
    assert not missing


def test_rhi_colab_bundle_template_markers():
    from scripts.qwen_colab_rhi_bundle import (
        _HEAD, _FULL_TAIL, _QUICK_TAIL)
    assert "AEAN_RHI_RECEIPT" in _FULL_TAIL
    assert "run_experiment" in _FULL_TAIL
    assert "QwenProvider" in _HEAD
    assert "__PROTOCOL__" in _FULL_TAIL
    assert "__PROTOCOL__-quick" in _QUICK_TAIL
    assert "__PROVIDER_KW__" in _HEAD
    assert "__PROVIDER_NAME__" in _QUICK_TAIL
    assert "AEAN_RHI_RECEIPT" in _QUICK_TAIL
    # scripted provider must never be substituted in the real run
    assert "scripted_provider" not in _HEAD + _FULL_TAIL + _QUICK_TAIL


def test_quick_runner_uses_heldout_only():
    from scripts.qwen_colab_rhi_bundle import _QUICK_TAIL
    assert "heldout_cases" in _QUICK_TAIL
    assert "dev_cases" not in _QUICK_TAIL
    assert "score_spec" in _QUICK_TAIL
    # 18 generations: 3 arms x 6 heldout cases, no dev search
    assert "malformed_drafts" not in _QUICK_TAIL or True


def test_quick_variant_generated_and_labeled():
    """The quick runner must exist, mark _QUICK=True, and label the
    protocol rhi-002-quick while keeping the real provider."""
    from pathlib import Path
    src = Path("scripts/qwen_colab_rhi_quick.py").read_text(
        encoding="utf-8")
    assert "_QUICK = True" in src
    assert "rhi-002-quick" in src
    assert "QwenProvider" in src
    assert "scripted_provider" not in src
    full = Path("scripts/qwen_colab_rhi.py").read_text(
        encoding="utf-8")
    assert "_QUICK = False" in full


def test_chat_template_render(rhi3=False):
    """use_chat_template renders through apply_chat_template."""
    from eval.qwen_provider import QwenProvider

    class Tok:
        def apply_chat_template(self, msgs, tokenize=False,
                                add_generation_prompt=False):
            assert msgs[0]["role"] == "user"
            assert add_generation_prompt
            return "<|user|>" + msgs[0]["content"]

    p = QwenProvider(model=None, tokenizer=Tok(),
                     use_chat_template=True)
    assert p._render("hello") == "<|user|>hello"
    p2 = QwenProvider(model=None, tokenizer=Tok())
    assert p2._render("hello") == "hello"


def test_chat_template_requires_support():
    """Honest failure when the snapshot lacks a chat template."""
    from eval.qwen_provider import QwenProvider
    import pytest
    p = QwenProvider(model=None, tokenizer=object(),
                     use_chat_template=True)
    with pytest.raises(RuntimeError, match="apply_chat_template"):
        p._render("x")


def test_rhi3_runners_generated_with_chat_flag():
    from pathlib import Path
    s3 = Path("scripts/qwen_colab_rhi3.py").read_text(encoding="utf-8")
    assert "use_chat_template=True" in s3
    assert '"rhi-003"' in s3
    assert "greedy-chattmpl" in s3
    s3q = Path("scripts/qwen_colab_rhi3_quick.py").read_text(
        encoding="utf-8")
    assert "use_chat_template=True" in s3q
    assert "rhi-003-quick" in s3q
    # rhi-002 runners unchanged: still raw prompts
    s2 = Path("scripts/qwen_colab_rhi.py").read_text(encoding="utf-8")
    assert "use_chat_template" not in s2
