"""Ledger-boundary tests for the operator workspace CLIs —
draft-factory and review-workspace both consume venture JSONL and
must fail closed (bounded error, nonzero exit) on untrusted history."""
import json

import pytest

from aean.memory import VentureWorkspace
from scripts.draft_factory import main as draft_main
from scripts.review_workspace import main as review_main

PAST = "2026-01-01"
TODAY = "2026-11-28"


def _ws(tmp_path, name="vx", filename=None):
    return VentureWorkspace(
        str(tmp_path / (filename or f"{name}.jsonl")), name,
        business_type="svc")


def _proposal(ws):
    ev = ws.add_evidence("obs", "src", PAST, TODAY, basis="observed")
    return ws.draft_experiment("h", "m", 0.5, 0.0, "stop", ["a"],
                               [ev["id"]], what_would_change="x",
                               failure_modes=["y"],
                               permissions_needed=["p"])


def test_draft_factory_trusted_ledger_drafts(tmp_path, capsys):
    ws = _ws(tmp_path)
    p = _proposal(ws)
    rc = draft_main(["--dir", str(tmp_path), "--venture", "vx",
                     "--proposal", p["id"], "--known-at", TODAY,
                     "--only", "brand-brief"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["venture"] == "vx"
    assert len(out["artifacts"]) == 1


def test_draft_factory_malformed_ledger_refuses(tmp_path, capsys):
    ws = _ws(tmp_path)
    p = _proposal(ws)
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    rc = draft_main(["--dir", str(tmp_path), "--venture", "vx",
                     "--proposal", p["id"], "--known-at", TODAY])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["ledger"]["chain_ok"] is False
    # no draft files were written
    assert not list(tmp_path.glob("vx-*-v1.md"))


def test_draft_factory_lifecycle_invalid_refuses(tmp_path, capsys):
    ws = _ws(tmp_path)
    p = _proposal(ws)
    ws._append("review", proposal_id="ghost", reviewer="op",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    rc = draft_main(["--dir", str(tmp_path), "--venture", "vx",
                     "--proposal", p["id"], "--known-at", TODAY])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["ledger"]["chain_ok"] is True
    assert out["ledger"]["semantic_ok"] is False


def test_draft_factory_identity_mismatch_refuses(tmp_path, capsys):
    ws = _ws(tmp_path, name="other", filename="vx.jsonl")
    p = _proposal(ws)
    rc = draft_main(["--dir", str(tmp_path), "--venture", "vx",
                     "--proposal", p["id"], "--known-at", TODAY])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger identity mismatch"
    assert out["ledger_venture"] == "other"


def test_review_workspace_lists_facts(tmp_path, capsys):
    ws = _ws(tmp_path)
    _proposal(ws)
    rc = review_main(["--workspace", str(tmp_path / "vx.jsonl"),
                      "--list"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["venture"] == "vx"
    assert out["sources"] >= 1


def test_review_workspace_malformed_ledger_refuses(tmp_path, capsys):
    ws = _ws(tmp_path)
    _proposal(ws)
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    rc = review_main(["--workspace", str(tmp_path / "vx.jsonl"),
                      "--list"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["ledger"]["chain_ok"] is False


def test_review_workspace_lifecycle_invalid_refuses(tmp_path, capsys):
    ws = _ws(tmp_path)
    _proposal(ws)
    ws._append("review", proposal_id="ghost", reviewer="op",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    rc = review_main(["--workspace", str(tmp_path / "vx.jsonl"),
                      "--list"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "venture ledger untrusted"
    assert out["ledger"]["semantic_ok"] is False


def test_draft_factory_invalid_venture_id_refused(tmp_path, capsys):
    _ws(tmp_path)
    rc = draft_main(["--dir", str(tmp_path), "--venture", "../escape",
                     "--proposal", "p", "--known-at", TODAY])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert "invalid venture id" in out["error"]


def test_metric_close_invalid_venture_id_refused(tmp_path, capsys):
    from scripts.venture_metric_close import main as close_main
    _ws(tmp_path)
    rc = close_main(["--venture", "../escape", "--metric", "m",
                     "--ventures-dir", str(tmp_path)])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert "invalid venture id" in out["error"]
