"""Executable checks for evidence-gated-learning-v1 (upgrade 07)."""
import pytest

from ops.evidence_gated_learning import EvidenceGatedLearning
from ops.kernel import Operator

HELD = [f"h-{i}" for i in range(10)]
RUN = dict(code_ref="git:abc123", data_ref="sha256:feed", metric="cap",
           n=10)


def candidate():
    op = Operator()
    vid = op.create_venture("egl")
    op.register_agent("researcher")
    op.register_agent("auditor")
    egl = EvidenceGatedLearning(op, vid)
    si = egl.loop
    gap = si.record_capability("cap", .5, .8)
    cid = si.propose(gap, "fix", cost=0, risk=0, expected_gain=.1)
    si.lock_eval_contract(cid, "cap", "cap", baseline=.5, min_delta=.1,
                          min_samples=5)
    si.freeze_release(cid, development_cases=["dev"], heldout_cases=HELD,
                      baseline_version="old", candidate_version="new")
    si.rehearse_rollback(cid)
    si.report_delta(cid, {"cap": .15}, {})
    assert si.decide(cid) == "canary"
    si.record_canary(cid, "cap", .7, n=10)
    si.review_release(cid, case_ids=HELD, reviewer="op", review_seconds=5)
    return op, egl, cid


def released(op, cid):
    return op.db.execute("SELECT status FROM improvement_candidates WHERE "
                         "id=?", (cid,)).fetchone()["status"]


def test_promotion_needs_reproduction_and_independent_confirmation():
    op, egl, cid = candidate()
    egl.record_run(cid, "original", runner="researcher", seeds=[1, 2],
                   value=.68, **RUN)
    kw = dict(tolerance=.02, guard_metric="cap", floor=.55)
    with pytest.raises(PermissionError, match="not_reproduced"):
        egl.promote(cid, **kw)
    egl.record_run(cid, "reproduction", runner="researcher", seeds=[1, 3],
                   value=.68, **RUN)
    assert "not_reproduced" in egl.gate(cid, tolerance=.02)["reasons"]
    egl.record_run(cid, "reproduction", runner="researcher", seeds=[1, 2],
                   value=.75, **RUN)
    assert "not_reproduced" in egl.gate(cid, tolerance=.02)["reasons"]
    egl.record_run(cid, "reproduction", runner="researcher", seeds=[1, 2],
                   value=.69, **RUN)
    for bad in (dict(runner="researcher", seeds=[7, 8], value=.7),
                dict(runner="ghost", seeds=[7, 8], value=.7),
                dict(runner="auditor", seeds=[2, 9], value=.7),
                dict(runner="auditor", seeds=[7, 8], value=.55)):
        egl.record_run(cid, "confirmation", **bad, **RUN)
    g = egl.gate(cid, tolerance=.02)
    assert g["reproduced"] and not g["confirmed"]
    egl.record_run(cid, "confirmation", runner="auditor", seeds=[7, 8],
                   value=.66, **RUN)
    assert egl.promote(cid, **kw)["status"] == "monitored"
    assert released(op, cid) == "promoted"


def test_guard_breach_rolls_back_deployment():
    op, egl, cid = candidate()
    egl.record_run(cid, "original", runner="researcher", seeds=[1],
                   value=.7, **RUN)
    egl.record_run(cid, "reproduction", runner="researcher", seeds=[1],
                   value=.7, **RUN)
    egl.record_run(cid, "confirmation", runner="auditor", seeds=[2],
                   value=.7, **RUN)
    egl.promote(cid, tolerance=0, guard_metric="cap", floor=.55)
    assert egl.monitor(cid, "cap", .6, 20)["breach"] is False
    assert egl.monitor(cid, "cap", .4, 20)["status"] == "rolled_back"
    assert released(op, cid) == "rolled_back"
    version = op.db.execute("SELECT version FROM release_versions") \
        .fetchone()["version"]
    assert version == "old"
    with pytest.raises(PermissionError):
        egl.monitor(cid, "cap", .9, 20)


def test_run_records_are_append_only_and_validated():
    import sqlite3
    op, egl, cid = candidate()
    with pytest.raises(ValueError):
        egl.record_run(cid, "original", runner="r", seeds=[1, 1],
                       value=.7, **RUN)
    with pytest.raises(ValueError):
        egl.record_run(cid, "original", runner="r", seeds=[1],
                       value=float("nan"), **RUN)
    egl.record_run(cid, "original", runner="researcher", seeds=[1],
                   value=.7, **RUN)
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("UPDATE egl_runs SET value=.9")


def test_promotion_without_guard_registration_recovers():
    op, egl, cid = candidate()
    for kind, runner, seeds, value in (
            ("original", "researcher", [1, 2], .68),
            ("reproduction", "researcher", [1, 2], .69),
            ("confirmation", "auditor", [7, 8], .66)):
        egl.record_run(cid, kind, runner=runner, seeds=seeds, value=value,
                       **RUN)
    egl.loop.promote(cid)  # promoted, then crashed before guard insert
    out = egl.promote(cid, tolerance=.02, guard_metric="cap", floor=.55)
    assert out["status"] == "monitored"
    assert egl.monitor(cid, "cap", .4, 10)["status"] == "rolled_back"
