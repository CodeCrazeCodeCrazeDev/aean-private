"""Sleep cycle (sleep-cycle-v1): the offline consolidation phase.

Pins the transferable principles that touch code:
  - consolidation propagates the epistemic FLOOR of its sources and
    can never upgrade a weak source into a stronger claim
  - a consolidation is at most an inference, however strong the sources
  - the replay fidelity check catches compression that lost an episode
  - the cycle reconciles a workspace, exports a time-safe dataset,
    consolidates clusters, and never performs external actions
"""
import json
import os
import time

import pytest

from ops import Operator
from ops.memory import MemorySystem
from scripts.sleep_cycle import (main as sleep_main, run as sleep_run,
                                 stage_consolidate, stage_rebuild)


def _mem(op, vid=None):
    return MemorySystem(op, vid)


def test_consolidation_epistemic_floor():
    op = Operator(":memory:")
    m = _mem(op)
    strong = m.admit("experiment alpha failed under regime R",
                     epistemic="observed", importance=0.8,
                     usefulness=0.7)["id"]
    weak = m.admit("counterfactual: plan B might have failed too",
                   epistemic="counterfactual", importance=0.8,
                   usefulness=0.7)["id"]
    sid = m.consolidate([strong, weak],
                        "regime R failures cluster around alpha plan")
    row = op.db.execute("SELECT epistemic FROM memories WHERE id=?",
                        (sid,)).fetchone()
    assert row["epistemic"] == "counterfactual"


def test_consolidation_ceiling_is_inference():
    """Validated sources still produce only an inferred semantic --
    generalizing N episodes does not validate the generalization."""
    op = Operator(":memory:")
    m = _mem(op)
    eps = [m.admit(f"validated outcome number {i} under regime",
                   epistemic="validated", importance=0.8,
                   usefulness=0.7)["id"] for i in range(2)]
    sid = m.consolidate(eps, "validated outcomes cluster under regime")
    row = op.db.execute("SELECT epistemic FROM memories WHERE id=?",
                        (sid,)).fetchone()
    assert row["epistemic"] == "inferred"


def test_consolidation_confidence_floor():
    op = Operator(":memory:")
    m = _mem(op)
    eps = [m.admit(f"finding {i} about regime shifts",
                   epistemic="observed", importance=0.8, usefulness=0.7,
                   confidence=c)["id"]
           for i, c in enumerate((0.9, 0.4))]
    sid = m.consolidate(eps, "regime shift findings cluster")
    row = op.db.execute("SELECT confidence FROM memories WHERE id=?",
                        (sid,)).fetchone()
    assert row["confidence"] == 0.4


def test_consolidation_fidelity_catches_empty_compression():
    op = Operator(":memory:")
    m = _mem(op)
    eps = [m.admit(f"alpha beta gamma experiment {i} failed",
                   importance=0.8, usefulness=0.7)["id"]
           for i in range(2)]
    sid = m.consolidate(eps, "zzqux unrelated jargon claim")
    rep = m.consolidation_fidelity()
    entry = next(r for r in rep if r["semantic_id"] == sid)
    assert not entry["ok"] and entry["min_token_overlap"] == 0.0
    # sources are never deleted by a failed check
    for e in eps:
        assert op.db.execute("SELECT 1 FROM memories WHERE id=?",
                             (e,)).fetchone()


def test_consolidation_fidelity_ok():
    op = Operator(":memory:")
    m = _mem(op)
    eps = [m.admit(f"pricing experiment {i} churned customers",
                   importance=0.8, usefulness=0.7)["id"]
           for i in range(3)]
    sid = m.consolidate(eps, "pricing experiments churned customers")
    entry = next(r for r in m.consolidation_fidelity()
                 if r["semantic_id"] == sid)
    assert entry["ok"] and entry["n_episodes"] == 3


def _workspace(tmp_path):
    from aean.memory import VentureWorkspace
    path = str(tmp_path / "acme.jsonl")
    ws = VentureWorkspace(path, venture_id="acme",
                          business_type="ecommerce")
    ws.add_evidence("3 of 5 buyers said stockouts cost a weekend",
                    source_id="call-notes", observed_at="2026-01-10",
                    known_at="2026-01-11", basis="observed")
    return path


def _args(tmp_path, **kw):
    import argparse
    d = dict(db=str(tmp_path / "kernel.sqlite"), venture="acme",
             venture_id=None, jsonl=None, as_of=None,
             dataset_dir=str(tmp_path / "datasets"), max_clusters=4,
             candidate=None, smoke=False, out=None)
    d.update(kw)
    return argparse.Namespace(**d)


def test_sleep_cycle_end_to_end(tmp_path):
    jsonl = _workspace(tmp_path)
    report = sleep_run(_args(tmp_path, jsonl=jsonl))
    assert report["protocol"] == "sleep-cycle-v1"
    assert report["external_actions"] == 0
    rec = report["stages"]["reconcile"]
    assert rec["ok"] and rec["import"]["hash_chain"] == "verified"
    assert report["stages"]["attribute"]["reports_by_status"]
    reb = report["stages"]["rebuild"]
    assert os.path.exists(reb["path"]) and reb["rows"] > 0
    assert report["recommendation"] == "no_action"


def test_sleep_cycle_idempotent_reconcile(tmp_path):
    jsonl = _workspace(tmp_path)
    args = _args(tmp_path, jsonl=jsonl)
    first = sleep_run(args)
    second = sleep_run(args)
    assert second["stages"]["reconcile"]["import"]["skipped_existing"] \
        == first["stages"]["reconcile"]["import"]["total_events"]
    assert second["stages"]["reconcile"]["ok"]


def test_sleep_cycle_consolidates_clusters(tmp_path):
    op_path = str(tmp_path / "kernel.sqlite")
    op = Operator(op_path)
    m = _mem(op)
    for i in range(3):
        m.admit(f"pricing experiment {i} churned customers badly",
                importance=0.8, usefulness=0.7)
    op.db.close()
    report = sleep_run(_args(tmp_path, venture=None))
    cons = report["stages"]["consolidate"]
    assert len(cons["new_consolidations"]) == 1
    assert cons["new_consolidations"][0]["episodes"] == 3
    assert cons["fidelity_ok"]
    # a second cycle must not re-consolidate the same episodes
    report2 = sleep_run(_args(tmp_path, venture=None))
    assert report2["stages"]["consolidate"]["new_consolidations"] == []


def test_rebuild_is_time_safe(tmp_path):
    op_path = str(tmp_path / "kernel.sqlite")
    op = Operator(op_path)
    vid = op.create_venture("acme")
    op.register_agent("a", role="worker")
    op.submit_report(vid, "a", "past claim", "observed",
                     known_at=time.time() - 1000)
    future = op.submit_report(vid, "a", "future claim", "observed",
                              known_at=time.time() + 10**7)
    op.db.close()
    reb = stage_rebuild(Operator(op_path), vid, None,
                        str(tmp_path / "ds"))
    assert reb["withheld_future"] == 1
    with open(reb["path"], encoding="utf-8") as f:
        rows = [json.loads(l) for l in f]
    assert future not in {r["id"] for r in rows}
    # with a cutoff before the past report, that one is withheld too
    reb2 = stage_rebuild(Operator(op_path), vid,
                         time.time() - 5000, str(tmp_path / "ds"))
    assert reb2["rows"] == 0 and reb2["withheld_future"] == 2


def test_cluster_epistemic_floor_survives_cycle(tmp_path):
    """A counterfactual episode inside an auto-cluster must drag the
    semantic memory down to counterfactual -- the cycle can never
    launder a simulation into an inference."""
    op_path = str(tmp_path / "kernel.sqlite")
    op = Operator(op_path)
    m = _mem(op)
    m.admit("pricing experiment churned customers badly",
            epistemic="observed", importance=0.8, usefulness=0.7)
    m.admit("counterfactual pricing scenario churned customers",
            epistemic="counterfactual", importance=0.8,
            usefulness=0.7)
    op.db.close()
    report = sleep_run(_args(tmp_path, venture=None))
    cons = report["stages"]["consolidate"]
    assert len(cons["new_consolidations"]) == 1
    fid = cons["fidelity"][-1]
    assert fid["epistemic"] == "counterfactual"


def test_reconcile_failure_flags_review(tmp_path):
    jsonl = _workspace(tmp_path)
    with open(jsonl, "a", encoding="utf-8") as f:
        f.write('{"kind":"tampered","hash":"deadbeef",'
                '"previous_hash":"x","id":"t1"}\n')
    with pytest.raises(ValueError):
        sleep_run(_args(tmp_path, jsonl=jsonl))
