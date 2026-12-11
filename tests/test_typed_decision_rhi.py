"""typed-rhi-v1 protocol tests: determinism, raw-attribute features,
frozen caseset integrity, arm plumbing. The learned arms' verdict is
NOT pinned — only the protocol's honesty is."""
import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location(
        "typed_decision_rhi", ROOT / "scripts" / "typed_decision_rhi.py")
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
    from eval.rhi_cases import dev_cases
    case = dev_cases()[0]
    row = mod.features(case, case["catalog"][0])
    assert len(row) == len(mod.FEATURES) == 14
    assert all(isinstance(v, float) for v in row)
    assert all(0.0 <= v <= 2.0 for v in row)


def test_protocol_deterministic(mod, report):
    again = mod.run()
    for arm in ("rules", "linear_scorer", "typed_head"):
        for split in ("dev", "heldout"):
            assert (report["arms"][arm][split]["correct_choice"]
                    == again["arms"][arm][split]["correct_choice"])


def test_frozen_caseset_fingerprinted(report):
    from eval.rhi_cases import CASESET_ID, caseset_fingerprint
    assert report["caseset"] == CASESET_ID
    assert report["caseset_fingerprint"] == caseset_fingerprint()


def test_rules_arm_sanity_and_verdict_integrity(report):
    rules = report["arms"]["rules"]["heldout"]["correct_choice"]
    # the grader embeds the rules arm's own logic — rules must be
    # strong; a weak rules arm would make the falsification void
    assert rules >= 0.5
    for name in ("linear_scorer", "typed_head"):
        h = report["arms"][name]["heldout"]["correct_choice"]
        assert report["arms"][name]["beats_rules_heldout"] == (h > rules)
    assert report["learned_arm_beats_rules"] == any(
        report["arms"][n]["heldout"]["correct_choice"] > rules
        for n in ("linear_scorer", "typed_head"))
    assert report["mutates"] is False


def test_typed_head_emits_schema_valid_decisions(mod):
    import torch
    from eval.rhi_cases import dev_cases
    dev = dev_cases()
    k = max(len(c["catalog"]) for c in dev)
    head, schema, hidden = mod.fit_head(dev, k)
    for case in dev:
        d = head.decode(hidden(case))[0]
        assert schema.validate(d) == []
        out = mod.head_out(case, head, schema, hidden)
        assert set(out) >= {"recommended", "abstain", "claims",
                            "price_reported", "license_reported"}


def test_cli_writes_artifact(mod, tmp_path):
    out = tmp_path / "rhi.json"
    rc = mod.main(["--out", str(out)])
    assert rc == 0
    report = json.loads(out.read_text())
    assert report["protocol"] == "typed-rhi-v1"
    assert report["external_actions"] == 0
    assert set(report["arms"]) == {"rules", "linear_scorer",
                                   "typed_head"}
