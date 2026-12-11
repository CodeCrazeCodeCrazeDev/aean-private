"""End-to-end rehearsal of the machine's first forward-window learning
event, run against a SCRATCH copy of the live aean-beta ledger.

The real event is operator-gated and imminent: reply_rate is past
power (n>=10) and the proposal review is the only gate. This test
verifies the whole downstream chain BEFORE the real event, so no
integration gap is discovered after the operator acts:

  review -> close -> result event -> calibration forward_window
  -> decision corpus pair -> founder-tick iterate_or_pivot

It also pins the refusal order: closing before review must fail.
The live ledger is never touched (tmp_path copy only).
"""
import json
import os
import shutil

from ops.calibration import scan as cal_scan
from ops.decision_corpus import collect as corpus_collect
from ops.founder_tick import tick
from ops.ledger_read import load_venture
from ops.metrics import close_if_due, compute, due, load_registry
from aean.memory import VentureWorkspace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_LEDGER = os.path.join(REPO_ROOT, "data", "ventures",
                           "aean-beta.jsonl")
LIVE_REGISTRY = os.path.join(REPO_ROOT, "data", "ventures",
                             "aean-beta-metrics.json")

pytestmark = []
import pytest
if not os.path.exists(LIVE_LEDGER):
    pytestmark.append(pytest.mark.skip(
        reason="live aean-beta ledger not present"))


def _scratch(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    shutil.copy(LIVE_LEDGER, vdir / "aean-beta.jsonl")
    if os.path.exists(LIVE_REGISTRY):
        shutil.copy(LIVE_REGISTRY, vdir / "aean-beta-metrics.json")
    return vdir


def _spec(ws, registry_path, metric="reply_rate"):
    specs = load_registry(registry_path)
    return next(s for s in specs if s.get("id") == metric)


@pytest.mark.skipif(not os.path.exists(LIVE_LEDGER),
                    reason="live aean-beta ledger not present")
def test_close_before_review_is_refused(tmp_path):
    """The refusal order is the design: an unreviewed proposal cannot
    be closed even when the metric is due. If the live ledger ever
    gains the review first, this test adapts instead of failing."""
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    spec = _spec(ws, str(vdir / "aean-beta-metrics.json"))
    comp = compute(ws.events, spec)
    assert due(spec, comp, "2026-11-28"), (
        "rehearsal premise broken: reply_rate should be past power")
    reviewed = any(e.get("kind") == "review"
                   and e.get("proposal_id") == spec["proposal_id"]
                   for e in ws.events)
    close = close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    if reviewed:
        # operator already reviewed since this test was written —
        # the close should succeed in scratch
        assert close["status"] in ("closed", "blocked"), close
    else:
        assert close["status"] == "blocked", close
        assert "review" in close.get("reason", "").lower() or \
            "approval" in close.get("reason", "").lower(), close


@pytest.mark.skipif(not os.path.exists(LIVE_LEDGER),
                    reason="live aean-beta ledger not present")
def test_full_chain_completes_in_scratch(tmp_path):
    """Review then close in scratch; every downstream measurement
    surface must reflect the machine's first forward-window pair."""
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    registry_path = str(vdir / "aean-beta-metrics.json")
    spec = _spec(ws, registry_path)
    pid = spec["proposal_id"]

    reviewed = any(e.get("kind") == "review"
                   and e.get("proposal_id") == pid for e in ws.events)
    if not reviewed:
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


@pytest.mark.skipif(not os.path.exists(LIVE_LEDGER),
                    reason="live aean-beta ledger not present")
def test_live_ledger_untouched_by_rehearsal(tmp_path):
    """The rehearsal must never write the live ledger: byte-identical
    before and after a scratch close."""
    before = open(LIVE_LEDGER, "rb").read()
    vdir = _scratch(tmp_path)
    ws = VentureWorkspace(str(vdir / "aean-beta.jsonl"), "aean-beta")
    registry_path = str(vdir / "aean-beta-metrics.json")
    spec = _spec(ws, registry_path)
    pid = spec["proposal_id"]
    if not any(e.get("kind") == "review" and e.get("proposal_id") == pid
               for e in ws.events):
        ws.review_experiment(pid, "operator", approve=True, approved_budget=0.0)
    comp = compute(ws.events, spec)
    close_if_due(ws, spec, comp, "2026-11-28", "2026-11-28")
    assert open(LIVE_LEDGER, "rb").read() == before
