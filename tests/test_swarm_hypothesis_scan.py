"""swarm-hypothesis-scan-v1 — instrument tests.

The scan is an enumeration instrument over the repo's coverage map;
tests pin the mechanics (wave execution, branch attribution, output
shape) — never the verdict, which is a property of the repo at run
time.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from ops.kernel import Operator
from ops.orchestrate import Orchestrator
from scripts.swarm_hypothesis_scan import (
    PROTOCOL, UNITS, _WORKERS, _worker)


def test_units_map_to_workers():
    assert len(UNITS) == 6
    for u in UNITS:
        assert u["payload"]["worker"] in _WORKERS


def test_wave_executes_all_branches(tmp_path):
    op = Operator(":memory:")
    try:
        orch = Orchestrator(op)
        sid = orch.swarm(PROTOCOL, budget=0.0, horizon=8)
        wave = orch.execute_wave(
            sid, UNITS, _worker, max_workers=6,
            rationale="test: six disjoint coverage branches")
        assert wave["units"] == 6
        assert wave["failed"] == 0
        assert wave["finish_rate"] == 1.0
        agg = orch.aggregate(sid)
        assert agg["merged"] == 6
        for row in agg["results"]:
            assert "empty_cells" in row["result"]
            assert isinstance(
                row["result"]["empty_cells"], list)
    finally:
        op.db.close()


def test_branch_failure_isolation(tmp_path):
    op = Operator(":memory:")
    try:
        orch = Orchestrator(op)
        sid = orch.swarm(PROTOCOL, budget=0.0, horizon=8)

        def boom(payload):
            raise RuntimeError("branch probe")

        wave = orch.execute_wave(
            sid, [{"name": "ok", "payload": {"worker": "obs_fields"}},
                  {"name": "bad", "payload": {}}],
            lambda p: _worker(p) if p.get("worker") else boom(p),
            max_workers=2,
            rationale="test: one branch raises, sibling survives")
        assert wave["failed"] == 1
        assert wave["finish_rate"] == 0.5
        agg = orch.aggregate(sid)
        assert agg["merged"] == 1
    finally:
        op.db.close()


def test_workers_are_pure_and_structured():
    for name, fn in _WORKERS.items():
        res = fn({"worker": name})
        assert isinstance(res, dict)
        assert "empty_cells" in res
        assert "steps" in res and res["steps"] >= 1
        for cell in res["empty_cells"]:
            assert "cell" in cell and "reason" in cell
