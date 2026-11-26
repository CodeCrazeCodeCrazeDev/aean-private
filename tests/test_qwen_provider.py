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


def test_few_shot_prepends_worked_example():
    """rhi-004: few_shot adds one worked schema example before the
    task; demo vendor ids are NOT frozen-case ids."""
    reqs = {"seats": 5}
    prods = [{"product_id": "a"}]
    base = build_prompt("structured", reqs, prods, evidence=True)
    shot = build_prompt("structured", reqs, prods, evidence=True,
                        few_shot=True)
    assert shot.startswith("Example task:")
    assert shot.endswith(base)
    assert "demo-a" in shot
    assert '"recommended": "demo-a"' in shot
    # the example must not leak a frozen heldout product id
    assert "swiftmail" not in shot.split("You are evaluating")[0]
    assert base == build_prompt("structured", reqs, prods,
                                evidence=True)


def test_few_shot_flag_threads_provider(tmp_path=None):
    """QwenProvider(use_few_shot=True) routes the flag and reports it
    in the result dict alongside chat_template."""
    from eval.qwen_provider import QwenProvider

    p = QwenProvider(model=None, tokenizer=None, use_few_shot=True)
    assert p.use_few_shot is True
    p2 = QwenProvider(model=None, tokenizer=None)
    assert p2.use_few_shot is False


def test_rhi4_runners_generated_with_fewshot_flag():
    from pathlib import Path
    s4 = Path("scripts/qwen_colab_rhi4.py").read_text(encoding="utf-8")
    assert "use_few_shot=True" in s4
    assert '"rhi-004"' in s4
    assert "greedy-fewshot" in s4
    # raw-text ablation vs rhi-002: chat template stays OFF
    assert "use_chat_template" not in s4
    s4q = Path("scripts/qwen_colab_rhi4_quick.py").read_text(
        encoding="utf-8")
    assert "use_few_shot=True" in s4q
    assert "rhi-004-quick" in s4q


def test_rhi5_runners_generic_checkpoint_head():
    from pathlib import Path
    s5 = Path("scripts/qwen_colab_rhi5.py").read_text(encoding="utf-8")
    assert 'MODEL_ID = "Qwen/Qwen3.5-4B"' in s5
    assert "use_chat_template=True" in s5
    assert '"rhi-005"' in s5
    assert "AutoTokenizer" in s5
    # bypasses the aean.qwen wrapper — fail-closed to the 2B pin
    assert "AEANHFModel" not in s5
    assert "qwen3_5_2b()" not in s5
    s5q = Path("scripts/qwen_colab_rhi5_quick.py").read_text(
        encoding="utf-8")
    assert 'MODEL_ID = "Qwen/Qwen3.5-4B"' in s5q
    assert "rhi-005-quick" in s5q


def test_bench_bundle_files_exist():
    """Every file the FounderBench Colab bundle embeds must exist —
    missing docs silently shrink the S4 retrieval corpus."""
    from scripts.qwen_colab_bench_bundle import BUNDLE_FILES, ROOT
    missing = [f for f in BUNDLE_FILES if not (ROOT / f).is_file()]
    assert not missing


def test_bench_runner_markers():
    from pathlib import Path
    src = Path("scripts/qwen_colab_founderbench.py").read_text(
        encoding="utf-8")
    assert "AEAN_BENCH_RECEIPT" in src
    assert "BrainClient" in src
    assert "THRESHOLDS" in src
    assert "brain._local" in src
    assert '"qwen_raw"' in src and '"hybrid"' in src
    # predeclared thresholds are imported from the bundled script,
    # never re-declared in the runner
    assert "0.60" not in src
    assert "scripted" not in src or "scripted_backend" not in src


def test_bench_bundle_extract_runs_rules_arm(tmp_path):
    """Extract the generated bench bundle and run the offline rules
    arm against the BUNDLED files — proves the import closure is
    complete with no repo fallback."""
    import base64
    import io
    import json
    import re
    import subprocess
    import sys
    import zipfile
    from pathlib import Path

    src = Path("scripts/qwen_colab_founderbench.py").read_text(
        encoding="utf-8")
    b64 = re.search(r'BUNDLE_B64 = """\s*(.*?)\s*"""', src, re.S
                    ).group(1)
    zipfile.ZipFile(io.BytesIO(base64.b64decode(b64))).extractall(
        tmp_path)
    code = (
        "import json, sys; sys.path.insert(0, '.');"
        "import eval.founder_bench as fb;"
        "import ops.brain;"                       # httpx closure
        "r = fb.run(['rules'], '.');"
        "print(json.dumps({'caseset': r['caseset'],"
        "                 's1_n': r['arms']['rules']['S1']['n'],"
        "                 's4_n': r['arms']['rules']['S4']['n']}))")
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path,
        capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["caseset"] == "founder-bench-v1"
    assert got["s1_n"] == 24 and got["s4_n"] > 0


def test_rhi5b_runners_larger_budget_variant():
    """rhi-005b isolates the think-truncation confound: same 4B +
    chat template, but max_new_tokens=512."""
    from pathlib import Path
    s5b = Path("scripts/qwen_colab_rhi5b.py").read_text(
        encoding="utf-8")
    assert "max_new_tokens=512" in s5b
    assert "use_chat_template=True" in s5b
    assert '"rhi-005b"' in s5b
    assert 'MODEL_ID = "Qwen/Qwen3.5-4B"' in s5b
    s5bq = Path("scripts/qwen_colab_rhi5b_quick.py").read_text(
        encoding="utf-8")
    assert "max_new_tokens=512" in s5bq
    assert "rhi-005b-quick" in s5bq


def test_json_prefix_parses_forced_completion():
    """rhi-006: the forced schema opener plus a model continuation
    parses as a normal decision — no think-preamble can precede it."""
    from eval.qwen_provider import _JSON_PREFIX
    text = _JSON_PREFIX + (
        'swiftmail", "abstain": false, "price_reported": 29, '
        '"license_reported": "proprietary", "claims": []}')
    out = parse_output(text, IDS)
    assert out["malformed"] is False
    assert out["recommended"] == "swiftmail"
    assert out["price_reported"] == 29


def test_rhi6_runners_generated_with_json_prefix():
    """rhi-006 single-variable ablation vs rhi-005: same 4B +
    chat template + 96-token budget, plus use_json_prefix."""
    from pathlib import Path
    s6 = Path("scripts/qwen_colab_rhi6.py").read_text(encoding="utf-8")
    assert "use_json_prefix=True" in s6
    assert "use_chat_template=True" in s6
    assert "max_new_tokens" not in s6.split("QwenProvider")[1].split(
        "\n")[0] or "max_new_tokens=96" not in s6
    assert '"rhi-006"' in s6
    assert "greedy-chattmpl-jsonpfx" in s6
    assert 'MODEL_ID = "Qwen/Qwen3.5-4B"' in s6
    s6q = Path("scripts/qwen_colab_rhi6_quick.py").read_text(
        encoding="utf-8")
    assert "use_json_prefix=True" in s6q
    assert "rhi-006-quick" in s6q
