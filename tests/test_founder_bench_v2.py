"""founder-bench-v2: deterministic re-encode of the frozen v1
caseset. v1's salted hash() Message-IDs made `raw` bytes vary per
process under one CASESET_ID; v2 must be byte-stable across
processes while keeping every case id/kind/content identical."""
import hashlib
import os
import re
import subprocess
import sys

import pytest

from eval.founder_bench_cases import (
    CASESET_ID as V1_ID, S1_CASES as V1_S1, S2_CASES as V1_S2,
    S3_CASES as V1_S3, S5_CASES as V1_S5)
from eval.founder_bench_cases_v2 import (
    CASESET_ID, S1_CASES, S2_CASES, S3_CASES, S5_CASES,
    caseset_fingerprint)
from eval.founder_bench_v2 import run, run_arm, verdict
from scripts.founder_bench import THRESHOLDS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MID_RE = re.compile(rb"Message-ID:[^\r]*\r\n")
V2_FINGERPRINT = ("e2560169c39c2def8b1f03544a36eddc31c0acdba8c7e46bb"
                  "08b9e503105d61f")


def _strip_mid(raw: bytes) -> bytes:
    return MID_RE.sub(b"", raw)


def _digest_seed(module: str, seed: str) -> str:
    """sha256 over a caseset's raw bytes inside a fresh interpreter
    under PYTHONHASHSEED=seed — cross-process stability is the
    property under test, so it cannot be checked in-process."""
    code = (
        "import hashlib, json;"
        f"from {module} import S1_CASES,S5_CASES;"
        "b=json.dumps({'s1':[c['raw'].decode() for c in S1_CASES],"
        "'s5':[c['raw'].decode() for c in S5_CASES]},"
        "sort_keys=True).encode();"
        "print(hashlib.sha256(b).hexdigest())")
    env = dict(os.environ, PYTHONHASHSEED=seed)
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True,
        env=env, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_caseset_id_and_frozen_sizes():
    assert CASESET_ID == "founder-bench-v2"
    assert V1_ID == "founder-bench-v1"      # v1 untouched
    assert len(S1_CASES) == 24 and len(S2_CASES) == 12
    assert len(S3_CASES) == 16 and len(S5_CASES) == 8


def test_content_parity_with_v1():
    """Every case id/kind matches v1; raw bytes are identical once
    the Message-ID line is removed — the ONLY intended difference."""
    for got, want in ((S1_CASES, V1_S1), (S2_CASES, V1_S2),
                      (S5_CASES, V1_S5)):
        assert [c["id"] for c in got] == [c["id"] for c in want]
        assert [c.get("kind") for c in got] == \
            [c.get("kind") for c in want]
        for g, w in zip(got, want):
            assert _strip_mid(g["raw"]) == _strip_mid(w["raw"])
    assert S3_CASES == V1_S3
    assert [c["text"] for c in S5_CASES] == \
        [c["text"] for c in V1_S5]


def test_message_id_matches_sha256_recipe():
    """Pins the deterministic encoding itself, not just stability."""
    from eval.founder_bench_cases_v2 import _eml
    raw = _eml(frm="a@b.c", headers="X-H: v\r\n", body="hello")
    mid = hashlib.sha256(
        "a@b.c\x00X-H: v\r\n\x00hello".encode()).hexdigest()[:12]
    assert f"Message-ID: <{mid}@x>".encode() in raw
    assert re.search(rb"Message-ID: <[0-9a-f]{12}@x>",
                     S1_CASES[0]["raw"])


def test_raw_bytes_stable_across_hash_seeds():
    """The v1 defect, as a regression test: v1 raws differ across
    PYTHONHASHSEED values; v2 raws must not."""
    assert _digest_seed("eval.founder_bench_cases_v2", "0") == \
        _digest_seed("eval.founder_bench_cases_v2", "1")
    assert _digest_seed("eval.founder_bench_cases", "0") != \
        _digest_seed("eval.founder_bench_cases", "1")


def test_caseset_fingerprint_pinned():
    assert caseset_fingerprint() == V2_FINGERPRINT


@pytest.fixture(scope="module")
def rules_v1():
    from eval.founder_bench import run_arm as v1_run_arm
    return v1_run_arm("rules", ROOT)


@pytest.fixture(scope="module")
def rules_v2():
    return run_arm("rules", ROOT)


def test_rules_arm_metrics_identical(rules_v1, rules_v2):
    """Message-IDs are not a classify/inject feature — v2 must
    reproduce v1's rules-arm scores exactly."""
    for skill in ("S1", "S2", "S3", "S4", "S5"):
        assert rules_v2[skill] == rules_v1[skill]


def test_v2_run_shape_and_verdict(rules_v2):
    report = {"arms": {"rules": rules_v2}}
    v = verdict(report["arms"], THRESHOLDS)["rules"]
    assert v["S2"] == "pass" and v["S5"] == "pass"
    full = run(["rules", "scripted"], ROOT)
    assert full["caseset"] == "founder-bench-v2"
    assert full["caseset_fingerprint"] == V2_FINGERPRINT
    assert set(full["arms"]) == {"rules", "scripted"}
