"""End-to-end rehearsal of the review-gap google_maps close — the
second path to the machine's first forward-window pair, in scratch.

Unlike aean-beta's registry close, legacy ventures close through
direct record_result after operator fieldwork. This pins the chain:
coding import -> operator result -> calibration forward_window ->
corpus forward composition. Live ledger never touched.
"""
import json
import os
import shutil

import pytest

from aean.memory import VentureWorkspace
from ops.calibration import scan as cal_scan
from ops.decision_corpus import collect as corpus_collect
from scripts.import_maps_coding import import_sheet

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(REPO_ROOT, "data", "ventures", "review-gap.jsonl")
PROP_METRIC = "google_maps_unanswered_negative_rate"
TODAY = "2026-11-28"


def _scratch(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    shutil.copy(LIVE, vdir / "review-gap.jsonl")
    return vdir


def _prop_id(vdir):
    ws = VentureWorkspace(str(vdir / "review-gap.jsonl"), "review-gap")
    return next(e["id"] for e in ws.events
                if e.get("kind") == "proposal"
                and e.get("metric") == PROP_METRIC)


def _code_coding_sheet(tmp_path, n_businesses=20, per=3, unanswered=2):
    rows = [{"business": f"Biz {i}", "profile_url": f"maps/x{i}",
             "negatives_coded": per, "unanswered": unanswered}
            for i in range(n_businesses)]
    sheet = tmp_path / "coding.json"
    sheet.write_text(json.dumps(rows), encoding="utf-8")
    return sheet


@pytest.mark.skipif(not os.path.exists(LIVE),
                    reason="live review-gap ledger not present")
def test_full_desktop_chain_completes_in_scratch(tmp_path):
    vdir = _scratch(tmp_path)
    pid = _prop_id(vdir)

    # 1. operator codes 20 businesses x 3 reviews (stop rule met at 20)
    sheet = _code_coding_sheet(tmp_path)
    out = import_sheet(vdir, "review-gap", sheet,
                       observed_at=TODAY, known_at=TODAY)
    assert out["imported"] == 20

    # 2. operator records the result: 40 unanswered of 60 coded = 0.667
    ws = VentureWorkspace(str(vdir / "review-gap.jsonl"), "review-gap")
    ev = ws.record_result(pid, 40 / 60,
                          source_id="maps-coding:20-businesses-60-reviews",
                          observed_at=TODAY, known_at=TODAY)
    assert ev["kind"] == "result"

    # 3. calibration classifies forward_window — created 2026-11-11,
    #    closed >= 24h later; the predate caveat stands as disclosed
    cal = cal_scan(str(vdir))
    pair = next(p for p in cal["pairs"] if p.get("proposal_id") == pid)
    assert pair["classification"] == "forward_window", pair
    assert pair["separation_hours"] >= 24

    # 4. the corpus composition counts its first forward-valid outcome
    corpus = corpus_collect(str(vdir))
    assert corpus["forward_window_outcomes"] >= 1, corpus

    # 5. re-close is refused — append-only results cannot double-close
    try:
        ws.record_result(pid, 0.5, source_id="dup",
                         observed_at=TODAY, known_at=TODAY)
        dup_allowed = True
    except (ValueError, PermissionError):
        dup_allowed = False
    assert not dup_allowed


@pytest.mark.skipif(not os.path.exists(LIVE),
                    reason="live review-gap ledger not present")
def test_live_ledger_untouched(tmp_path):
    before = open(LIVE, "rb").read()
    vdir = _scratch(tmp_path)
    sheet = _code_coding_sheet(tmp_path)
    import_sheet(vdir, "review-gap", sheet,
                 observed_at=TODAY, known_at=TODAY)
    ws = VentureWorkspace(str(vdir / "review-gap.jsonl"), "review-gap")
    ws.record_result(_prop_id(vdir), 0.5, source_id="x",
                     observed_at=TODAY, known_at=TODAY)
    assert open(LIVE, "rb").read() == before
