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
                              known_at=time.time() - 1000)
    op.db.execute("UPDATE reports SET known_at=? WHERE id=?",
                  (time.time() + 10**7, future))
    op.db.commit()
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
    report = sleep_run(_args(tmp_path, jsonl=jsonl))
    assert report["stages"]["reconcile"]["ok"] is False
    assert report["ledger"]["ok"] is False
    assert report["ledger"]["chain_ok"] is False
    assert report["recommendation"] == "operator_review"
    assert any("untrusted" in r or "reconcile" in r
               for r in report["reasons"])


def test_malformed_ledger_tail_is_bounded(tmp_path):
    jsonl = _workspace(tmp_path)
    with open(jsonl, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    report = sleep_run(_args(tmp_path, jsonl=jsonl))
    assert report["ledger"]["ok"] is False
    assert report["ledger"]["chain_ok"] is False
    assert report["stages"]["reconcile"]["ok"] is False
    assert report["stages"]["outcome"] == \
        {"skipped": "no --jsonl workspace log given"}
    assert report["stages"]["beliefs"] == \
        {"skipped": "no --jsonl workspace log given"}
    assert report["recommendation"] == "operator_review"


def test_lifecycle_invalid_ledger_is_bounded(tmp_path):
    from aean.memory import VentureWorkspace
    jsonl = _workspace(tmp_path)
    ws = VentureWorkspace(jsonl, "acme")
    ws._append("review", proposal_id="ghost", reviewer="operator",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    report = sleep_run(_args(tmp_path, jsonl=jsonl))
    assert report["ledger"]["ok"] is False
    assert report["ledger"]["chain_ok"] is True
    assert report["ledger"]["semantic_ok"] is False
    assert report["recommendation"] == "operator_review"


def test_venture_name_mismatch_flags_review(tmp_path):
    jsonl = _workspace(tmp_path)
    report = sleep_run(_args(tmp_path, jsonl=jsonl, venture="other"))
    assert report["stages"]["reconcile"]["import"]["ok"] is False
    assert "must match" in \
        report["stages"]["reconcile"]["import"]["error"]
    assert report["recommendation"] == "operator_review"


def test_missing_ledger_is_bounded(tmp_path):
    report = sleep_run(_args(
        tmp_path, jsonl=str(tmp_path / "absent.jsonl")))
    assert report["ledger"]["ok"] is False
    assert report["ledger"]["verification_error"] == \
        "ledger has no signed genesis"
    assert report["stages"]["outcome"] == \
        {"skipped": "no --jsonl workspace log given"}


def _mkt_package():
    return {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": [],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }


_EV = {"authorized budget": {"a": "The authorized budget is KES 0."},
       "delivery capacity": {"a": "The delivery capacity is 2."}}


def test_stage_marketplace_health(tmp_path):
    from scripts.sleep_cycle import stage_marketplace
    # absent catalog -> skipped, never fails the cycle
    out = stage_marketplace(str(tmp_path / "absent"))
    assert out["present"] is False and "skipped" in out

    mdir = tmp_path / "mkt"
    mdir.mkdir()
    from ops.claim_graph import ClaimStore
    from ops.package_registry import PackageRegistry
    claims = ClaimStore(str(mdir / "claims.json"))
    pkgs = PackageRegistry(str(mdir / "packages.json"),
                           claims=claims)
    pkgs.register(_mkt_package())
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)

    out = stage_marketplace(str(mdir))
    assert out["packages_by_state"]["listed"] == 1
    assert out["listed_with_stale_deps"] == []

    # invalidate the evidence claim -> listed package goes stale
    target = next(iter(claims._claims))
    claims.transition_claim(target, "verified")
    claims.transition_claim(target, "retracted")
    out2 = stage_marketplace(str(mdir))
    assert out2["listed_with_stale_deps"]
    assert out2["claims_invalidating"] >= 1


def test_run_closes_kernel_handles(tmp_path):
    """Same lifecycle class as the operator commands: sleep_cycle run()
    opened the kernel and never closed it -- an open SQLite handle makes
    this unlink fail on Windows, including on the raised-error path."""
    jsonl = _workspace(tmp_path)
    kernel = tmp_path / "kernel.sqlite"
    report = sleep_run(_args(
        tmp_path, jsonl=jsonl,
        marketplace=str(tmp_path / "absent-mkt"),
        ventures_dir=str(tmp_path / "absent-ventures")))
    assert report["protocol"] == "sleep-cycle-v1"
    kernel.unlink()

    kernel2 = tmp_path / "kernel2.sqlite"
    try:
        sleep_run(_args(tmp_path, db=str(kernel2), jsonl=jsonl,
                        as_of="not-a-date",
                        marketplace=str(tmp_path / "absent-mkt"),
                        ventures_dir=str(tmp_path / "absent-ventures")))
    except Exception:
        pass
    kernel2.unlink()


def test_main_rejects_invalid_as_of():
    from scripts import sleep_cycle
    with pytest.raises(SystemExit):
        sleep_cycle.main(["--db", "x", "--as-of", "bogus"])
