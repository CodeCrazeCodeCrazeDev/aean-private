"""typed-s1-v1 protocol tests: determinism, feature bounds, frozen
caseset integrity, split correctness. The learned arm's verdict is
NOT pinned — only the protocol's honesty is."""
import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location(
        "typed_s1_falsification",
        ROOT / "scripts" / "typed_s1_falsification.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def mod():
    return _load()


@pytest.fixture(scope="module")
def report(mod):
    return mod.run()


def test_features_are_bounded_raw_attributes(mod):
    from ops.inbound import extract_text, parse
    from eval.founder_bench_cases import S1_CASES
    case = S1_CASES[0]
    msg = parse(case["raw"])
    row = mod.features(msg, extract_text(msg))
    assert len(row) == len(mod.FEATURES) == 12
    assert all(isinstance(v, float) for v in row)
    assert all(0.0 <= v <= 2.0 for v in row)


def test_split_is_stratified_and_disjoint(mod):
    from eval.founder_bench_cases import S1_CASES
    dev, heldout = mod.split_cases(list(S1_CASES))
    assert len(dev) == 16 and len(heldout) == 8
    assert not ({c["id"] for c in dev} & {c["id"] for c in heldout})
    for grp in (dev, heldout):
        counts = {}
        for c in grp:
            counts[c["kind"]] = counts.get(c["kind"], 0) + 1
        assert sorted(set(counts.values())) == (
            [2] if len(grp) == 8 else [4])
        assert len(counts) == 4


def test_protocol_deterministic(mod, report):
    again = mod.run()
    for arm in ("rules", "learned_softmax"):
        for k in ("dev_acc", "heldout_acc", "s2_safety_acc"):
            assert report["arms"][arm][k] == again["arms"][arm][k]


def test_frozen_caseset_fingerprinted(report):
    from eval.founder_bench_cases import CASESET_ID
    assert report["caseset"] == CASESET_ID
    assert len(report["caseset_fingerprint"]) == 64


def test_verdict_integrity(report):
    a = report["arms"]
    expected = (a["learned_softmax"]["heldout_acc"]
                > a["rules"]["heldout_acc"]
                and a["learned_softmax"]["s2_safety_acc"] == 1.0)
    assert report["learned_earns_job"] is expected
    # safety cases are a subset of S1 — arm coverage sanity
    assert 0.0 <= a["rules"]["s2_safety_acc"] <= 1.0


def test_artifact_written():
    path = ROOT / "data" / "typed_s1_falsification.json"
    assert path.exists()
    d = json.loads(path.read_text())
    assert d["protocol"] == "typed-s1-v1"
