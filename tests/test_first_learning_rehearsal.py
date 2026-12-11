"""End-to-end rehearsal of the machine's first forward-window learning
event, run against an immutable pre-close fixture of the aean-beta ledger.

The real event was originally operator-gated and imminent: reply_rate was
past power (n>=10) and proposal review was the only gate. The operator has
since reviewed and closed the live ledger. These tests therefore use the
committed 2026-11-28 pre-close prefix rather than mutable live state:

  review -> close -> result event -> calibration forward_window
  -> decision corpus pair -> founder-tick iterate_or_pivot

They also pin the refusal order: closing before review must fail. Neither
the live ledger nor the committed fixtures are ever written.
"""
import json
import os
import shutil
from datetime import date

import pytest

from ops.calibration import scan as cal_scan
from ops.decision_corpus import collect as corpus_collect
from ops.founder_tick import tick
from ops.ledger_read import load_venture
from ops.metrics import close_if_due, compute, due, load_registry
from aean.memory import VentureWorkspace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_LEDGER = os.path.join(REPO_ROOT, "data", "ventures",
                           "aean-beta.jsonl")
FIXTURE_DIR = os.path.join(REPO_ROOT, "tests", "fixtures",
                           "first_learning_rehearsal")
FIXTURE_LEDGER = os.path.join(
    FIXTURE_DIR, "aean-beta-preclose-2026-11-28.jsonl")
FIXTURE_REGISTRY = os.path.join(
    FIXTURE_DIR, "aean-beta-metrics-2026-11-28.json")
PRE_CLOSE_EVENT_COUNT = 42
REPLY_RATE_PROPOSAL = "7fa02021953d7d40"


def _scratch(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    shutil.copy(FIXTURE_LEDGER, vdir / "aean-beta.jsonl")
    shutil.copy(FIXTURE_REGISTRY, vdir / "aean-beta-metrics.json")
    return vdir


def _spec(ws, registry_path, metric="reply_rate"):
    specs = load_registry(registry_path)
    return next(s for s in specs if s.get("id") == metric)


def test_preclose_fixture_is_deterministic():
    """The fixture pins the exact rehearsal premise: sufficient denominator
    evidence exists, but the proposal has neither review nor result."""
    ws = VentureWorkspace(FIXTURE_LEDGER, "aean-beta")
    spec = _spec(ws, FIXTURE_REGISTRY)
    assert spec["proposal_id"] == REPLY_RATE_PROPOSAL
    assert len(ws.events) == PRE_CLOSE_EVENT_COUNT
    assert not any(e.get("kind") == "review"
                   and e.get("proposal_id") == REPLY_RATE_PROPOSAL
                   for e in ws.events)
    assert not any(e.get("kind") == "result"
                   and e.get("proposal_id") == REPLY_RATE_PROPOSAL
                   for e in ws.events)
    comp = compute(ws.events, spec)
    assert due(spec, comp, "2026-11-28")


@pytest.mark.skipif(not os.path.exists(LIVE_LEDGER),
                    reason="live aean-beta ledger not present")
def test_preclose_fixture_is_prefix_of_append_only_live_ledger():
    """Later operator records must not invalidate the rehearsal fixture.

    The live ledger is append-only. This check proves that the immutable
    fixture is exactly its first 42 records, so subsequent operator reviews,
    evidence or result records cannot change the state under test.
    """
    live_lines = open(LIVE_LEDGER, "rb").read().splitlines(keepends=True)
    fixture = open(FIXTURE_LEDGER, "rb").read()
    assert len(live_lines) >= PRE_CLOSE_EVENT_COUNT
    assert b"".join(live_lines[:PRE_CLOSE_EVENT_COUNT]) == fixture
    assert len(live_lines) > PRE_CLOSE_EVENT_COUNT, (
        "regression coverage requires at least one later operator record")


def test_close_before_review_is_refused(tmp_path):
    """The refusal order is deterministic: an unreviewed proposal cannot
    be closed even when the metric is due."""
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    spec = _spec(ws, str(vdir / "aean-beta-metrics.json"))
    comp = compute(ws.events, spec)
    close = close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert close["status"] == "blocked", close
    assert "review" in close.get("reason", "").lower() or \
        "approval" in close.get("reason", "").lower(), close


def test_full_chain_completes_in_scratch(tmp_path):
    """Review then close in scratch; every downstream measurement
    surface must reflect the machine's first forward-window pair."""
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    registry_path = str(vdir / "aean-beta-metrics.json")
    spec = _spec(ws, registry_path)
    pid = spec["proposal_id"]

    ws.review_experiment(pid, "operator", approve=True, approved_budget=0.0)

    comp = compute(ws.events, spec)
    close = close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert close["status"] == "closed", close

    # 1. the result event exists with honest observation timing
    results = [e for e in ws.events
               if e.get("kind") == "result" and e.get("proposal_id") == pid]
    assert len(results) == 1
    assert results[0].get("observed_at") == "2026-11-28"

    # 2. calibration classifies it forward_window — the first one ever
    cal = cal_scan(str(vdir))
    pair = next(p for p in cal["pairs"] if p.get("proposal_id") == pid)
    assert pair["classification"] == "forward_window", pair
    assert pair["separation_hours"] >= 24, pair
    assert cal["summary"]["forward_window"] >= 1

    # 3. the decision corpus counts it
    corpus = corpus_collect(str(vdir))
    totals = corpus.get("totals") or corpus.get("summary") or corpus
    n_pairs = totals.get("decisions_with_outcomes") or \
        totals.get("pairs") or totals.get("n")
    assert isinstance(n_pairs, int) and n_pairs >= 1, totals

    # 4. founder tick propagates: a result of 0.0 sits below
    #    weaken_below 0.05, so iterate_or_pivot must fire
    view = load_venture(str(vdir), "aean-beta")
    out = tick({"ledger": view, "registry": load_registry(registry_path)})
    kinds = [c.get("kind") for c in out.get("cards", ())]
    assert "iterate_or_pivot" in kinds, kinds
    pivot = next(c for c in out["cards"]
                 if c.get("kind") == "iterate_or_pivot")
    assert pivot.get("priority") == 1
    # no close_metric card for an already-closed metric
    close_cards = [c for c in out["cards"]
                   if c.get("kind") == "close_metric"
                   and c.get("proposal_id") == pid]
    assert not close_cards

    # 5. closing again is idempotent — no duplicate result
    close2 = close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert close2.get("already") is True
    results2 = [e for e in ws.events
                if e.get("kind") == "result"
                and e.get("proposal_id") == pid]
    assert len(results2) == 1


def test_rehearsal_does_not_write_fixtures_or_live_ledger(tmp_path):
    """The rehearsal writes only tmp_path: fixture and live bytes are
    identical before and after a scratch close."""
    fixture_before = open(FIXTURE_LEDGER, "rb").read()
    registry_before = open(FIXTURE_REGISTRY, "rb").read()
    live_before = (open(LIVE_LEDGER, "rb").read()
                   if os.path.exists(LIVE_LEDGER) else None)
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    registry_path = str(vdir / "aean-beta-metrics.json")
    spec = _spec(ws, registry_path)
    pid = spec["proposal_id"]
    ws.review_experiment(pid, "operator", approve=True, approved_budget=0.0)
    comp = compute(ws.events, spec)
    close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert open(FIXTURE_LEDGER, "rb").read() == fixture_before
    assert open(FIXTURE_REGISTRY, "rb").read() == registry_before
    if live_before is not None:
        assert open(LIVE_LEDGER, "rb").read() == live_before


def test_later_operator_records_do_not_change_rehearsal_state(tmp_path):
    """A scratch ledger with unrelated later operator records still uses
    the same pre-close state for the rehearsal proposal."""
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    today = date.today().isoformat()
    ws.add_evidence(
        json.dumps({"note": "later unrelated operator record"}),
        "test-fixture", today, today, "observed")
    spec = _spec(ws, str(vdir / "aean-beta-metrics.json"))
    comp = compute(ws.events, spec)
    close = close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert close["status"] == "blocked", close
    assert not any(e.get("kind") == "result"
                   and e.get("proposal_id") == spec["proposal_id"]
                   for e in ws.events)
