"""Forgetting regression suite (forgetting-suite-v1).

The frozen battery is the detector that stands between a weight update
and silent forgetting: identical checkpoint must pass, a corrupted one
must regress, and the baseline fixture cannot be silently replaced.
"""
import argparse
import json
import os

import pytest
import torch

from scripts.forgetting_regression import _battery

CKPT = "data/bakeoff_ckpt_19f.pt"


def _ns(tmp_path=None, **kw):
    suite = kw.pop("suite",
                   str(tmp_path / "suite.json") if tmp_path else "s.json")
    d = dict(suite=suite, smoke=True,
             cmd="freeze", ckpt=CKPT, refreeze=False, tol_mean=0.05,
             tol_field=0.15)
    d.update(kw)
    return argparse.Namespace(**d)


@pytest.fixture(scope="module")
def suite_path(tmp_path_factory):
    d = tmp_path_factory.mktemp("fsuite")
    ns = _ns(d)
    from scripts.forgetting_regression import _freeze
    _freeze(ns)
    return ns.suite


def test_identical_checkpoint_passes(suite_path, capsys):
    from scripts.forgetting_regression import _run
    rep = _run(_ns(None, suite=suite_path, cmd="run"))
    assert rep["verdict"] == "pass"
    assert rep["identical_to_baseline"]
    assert rep["logit_drift_max"] == 0.0
    assert all(v["ok"] for v in rep["verdicts"].values())


def test_corrupted_checkpoint_regresses(suite_path, tmp_path):
    """Zeroing every weight must trip the gate -- a silent degradation
    is exactly what this suite exists to catch."""
    from training.pipeline import load_any_checkpoint
    from scripts.forgetting_regression import _run
    model, _ = load_any_checkpoint(CKPT)
    dead = {k: torch.zeros_like(v) for k, v in
            model.state_dict().items()}
    bad = str(tmp_path / "dead.pt")
    torch.save({"cfg": vars(model.cfg), "state": dead, "meta": {}}, bad)
    rep = _run(_ns(None, suite=suite_path, cmd="run", ckpt=bad))
    assert rep["verdict"] == "regress" and rep["regressions"]
    assert rep["logit_drift_max"] > 0


def test_refreeze_refused(suite_path):
    from scripts.forgetting_regression import _freeze
    with pytest.raises(SystemExit):
        _freeze(_ns(None, suite=suite_path, cmd="freeze"))


def test_verify_detects_baseline(tmp_path, capsys):
    from scripts.forgetting_regression import main
    main(["--suite", str(tmp_path / "s.json"), "--smoke",
          "freeze", "--ckpt", CKPT])
    capsys.readouterr()
    assert main(["--suite", str(tmp_path / "s.json"),
                 "verify", "--ckpt", CKPT]) == 0
    other = tmp_path / "other.pt"
    other.write_bytes(b"not a checkpoint")
    # hash differs -> verify fails before any model loading
    assert main(["--suite", str(tmp_path / "s.json"),
                 "verify", "--ckpt", str(other)]) == 1


def test_battery_deterministic(suite_path):
    """Frozen seeds -> identical corpora -> identical metrics. A gate
    whose baseline moves under it detects nothing."""
    from training.pipeline import load_any_checkpoint
    model, _ = load_any_checkpoint(CKPT)
    model.eval()
    a = _battery(model, 1, 3)
    b = _battery(model, 1, 3)
    assert a == b
