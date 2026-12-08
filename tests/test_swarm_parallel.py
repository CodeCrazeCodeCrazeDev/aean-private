"""execute_wave — PARL-style parallel wave execution.

Covers the Kimi K2.5 Agent Swarm adaptations: critical-steps
accounting, measured-vs-theoretical parallel gain, spurious-
parallelism detection (fake parallelism must be caught by the
wall clock, not by step arithmetic), failure isolation, guards
and the no-authority invariant.
"""
import json
import time

import pytest

from ops import Operator
from ops.orchestrate import Orchestrator, MAX_WAVE_WORKERS


@pytest.fixture
def op():
    o = Operator(":memory:")
    o.vid = o.create_venture("swarm-test")
    return o


@pytest.fixture
def orch(op):
    return Orchestrator(op)


def _units(n, steps=1):
    return [{"name": f"u{i}", "payload": {"i": i, "steps": steps}}
            for i in range(n)]


def _step_worker(payload):
    """Deterministic worker: reports steps, does no real work."""
    return {"found": payload["i"], "steps": payload.get("steps", 1)}


# ---------------- critical-steps accounting ----------------

def test_critical_steps_follow_parl_formula(orch):
    sid = orch.swarm("wide search", budget=10, horizon=100)
    units = [{"name": "a", "payload": {"i": 0, "steps": 2}},
             {"name": "b", "payload": {"i": 1, "steps": 5}},
             {"name": "c", "payload": {"i": 2, "steps": 3}}]
    wave = orch.execute_wave(sid, units, _step_worker,
                             rationale="independent source scans")
    # critical path = orchestrator step + longest branch
    assert wave["critical_steps"] == 1 + 5
    # total work = orchestrator step + all branch work
    assert wave["total_steps"] == 1 + 2 + 5 + 3
    assert wave["sequential_estimate"] == 1 + 2 + 5 + 3
    # steps gain is the theoretical upper bound
    assert wave["parallel_gain_steps_upper_bound"] == pytest.approx(
        11 / 6, rel=1e-3)
    assert wave["finish_rate"] == 1.0
    assert wave["failed"] == 0


def test_unreported_steps_default_to_one(orch):
    sid = orch.swarm("t", budget=10, horizon=100)
    wave = orch.execute_wave(
        sid, [{"name": "x", "payload": {"i": 0}}],
        lambda p: {"found": 1})
    assert wave["critical_steps"] == 2  # 1 main + 1 branch


def test_wave_cost_feeds_swarm_budget(orch, op):
    sid = orch.swarm("t", budget=0.4, horizon=100)
    orch.execute_wave(
        sid, [{"name": "x", "payload": {}}],
        lambda p: {"v": 1, "cost": 0.4})
    spent = op.db.execute(
        "SELECT spent FROM swarms WHERE id=?",
        (sid,)).fetchone()["spent"]
    assert spent == pytest.approx(0.4)
    # budget exhaustion is now visible to the stop decision
    assert orch.should_stop(sid)["stop"]


# ---------------- measured parallelism ----------------

def test_parallel_execution_is_structurally_concurrent(orch):
    """Concurrency is proven structurally, not temporally: a shared
    occupancy counter records how many workers are simultaneously
    inside the worker callable. Wall-clock ratios are deliberately
    NOT asserted here — measured on this box (scripts/swarm_bench.py
    diagnostics): empty ThreadPoolExecutor startup is ~300ms and
    per-thread startup stagger on a loaded Windows machine can
    serialize worker starts, making small-unit wall ratios measure
    thread economics, not parallelism. Speedup verdicts live in the
    controlled benchmark, not in unit tests."""
    import threading
    lock = threading.Lock()
    active = 0
    max_active = 0

    def io_worker(payload):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)  # overlap window
        with lock:
            active -= 1
        return {"ok": True}

    units = [{"name": f"u{i}", "payload": {}} for i in range(4)]
    s1 = orch.swarm("conc", budget=10, horizon=100)
    wave = orch.execute_wave(s1, units, io_worker, max_workers=4,
                             rationale="concurrency proof")
    assert wave["finish_rate"] == 1.0
    assert max_active > 1, "workers never overlapped — no concurrency"

    active = max_active = 0
    s2 = orch.swarm("ser", budget=10, horizon=100)
    orch.execute_wave(s2, units, io_worker, max_workers=1,
                      rationale="serial control")
    assert max_active == 1, "max_workers=1 must strictly serialize"


def test_steps_arithmetic_is_provably_blind_to_execution_reality(orch):
    """The structural pin for PARL's r_finish motivation: the steps
    upper-bound gain depends only on worker-reported step counts —
    never on how execution actually went. Serial and parallel arms
    of identical work produce IDENTICAL upper bounds, proving the
    arithmetic cannot police spurious parallelism; only measured
    comparison (scripts/swarm_bench.py) can. cpu facts are reported
    (utilization, per-thread cpu sums) but wall-speedup verdicts
    are benchmark-only: thread startup economics on a loaded
    Windows box dominate small-unit timings (measured: ~300ms
    empty pool startup, per-thread startup stagger)."""
    def cpu_worker(payload):
        x = 0
        # n must keep each worker above Windows thread_time()
        # granularity (~15.6ms): 20k iterations measured 0.0s and
        # made the cpu assertion flaky; 500k measures ~0.3s.
        for i in range(payload.get("n", 500_000)):
            x += i * i
        return {"x": x, "steps": 3}

    units = [{"name": f"u{i}", "payload": {"n": 500_000}}
             for i in range(4)]
    s1 = orch.swarm("cpu-serial", budget=10, horizon=100)
    serial = orch.execute_wave(s1, units, cpu_worker, max_workers=1,
                               rationale="serial control arm")
    s2 = orch.swarm("cpu-parallel", budget=10, horizon=100)
    parallel = orch.execute_wave(s2, units, cpu_worker, max_workers=4,
                                 rationale="parallel treatment arm")
    # fixed-work units burn measurable cpu regardless of scheduling
    assert parallel["worker_cpu_sum_seconds"] > 0
    assert parallel["cpu_utilization"] > 0
    # the blindness proof: identical upper bounds across arms whose
    # execution reality differs maximally (1 vs 4 workers)
    assert serial["parallel_gain_steps_upper_bound"] ==         parallel["parallel_gain_steps_upper_bound"]
    # and the claimed gain is large while cpu-bound threads cannot
    # deliver it — the gap PARL's r_finish exists to police
    assert parallel["parallel_gain_steps_upper_bound"] > 1.5


def test_single_unit_wave_reports_effective_parallelism_one(orch):
    sid = orch.swarm("t", budget=10, horizon=100)

    def cpu_worker(payload):
        x = 0
        for i in range(50_000):
            x += i
        return {"x": x}

    wave = orch.execute_wave(sid, [{"name": "x", "payload": {}}],
                             cpu_worker)
    # one unit cannot parallelize regardless of max_workers
    assert wave["effective_parallelism"] == 1
    assert wave["max_workers"] == 4  # the setting, unchanged


# ---------------- guards ----------------

def test_fanout_without_rationale_rejected(orch):
    sid = orch.swarm("t", budget=10, horizon=100)
    with pytest.raises(ValueError, match="rationale"):
        orch.execute_wave(sid, _units(3), _step_worker)


def test_single_unit_needs_no_rationale(orch):
    sid = orch.swarm("t", budget=10, horizon=100)
    wave = orch.execute_wave(sid, _units(1), _step_worker)
    assert wave["units"] == 1


def test_empty_wave_rejected(orch):
    sid = orch.swarm("t", budget=10, horizon=100)
    with pytest.raises(ValueError):
        orch.execute_wave(sid, [], _step_worker)


def test_stopped_swarm_refuses_waves(orch):
    sid = orch.swarm("t", budget=0.0, horizon=100)
    assert orch.should_stop(sid)["stop"]
    with pytest.raises(PermissionError):
        orch.execute_wave(sid, _units(1), _step_worker)


def test_max_workers_hard_capped(orch):
    sid = orch.swarm("t", budget=10, horizon=200)
    wave = orch.execute_wave(sid, _units(2), _step_worker,
                             max_workers=999,
                             rationale="cap check")
    assert wave["max_workers"] == MAX_WAVE_WORKERS


def test_non_callable_worker_rejected(orch):
    sid = orch.swarm("t", budget=10, horizon=100)
    with pytest.raises(TypeError):
        orch.execute_wave(sid, _units(1), "not-a-function")


# ---------------- failure isolation ----------------

def test_one_failure_does_not_kill_the_wave(orch, op):
    sid = orch.swarm("t", budget=10, horizon=100)

    def flaky(payload):
        if payload["i"] == 1:
            raise RuntimeError("source timeout")
        return {"found": payload["i"]}

    units = [{"name": f"u{i}", "payload": {"i": i}} for i in range(3)]
    wave = orch.execute_wave(sid, units, flaky,
                             rationale="independent sources, one bad")
    assert wave["failed"] == 1
    assert wave["finish_rate"] == pytest.approx(2 / 3, rel=1e-3)
    rows = op.db.execute(
        "SELECT name,status,result FROM branches WHERE swarm_id=? "
        "ORDER BY id", (sid,)).fetchall()
    statuses = {r["name"]: r["status"] for r in rows}
    assert statuses["u1"] == "failed"
    assert statuses["u0"] == statuses["u2"] == "done"
    err = json.loads(next(r["result"] for r in rows
                          if r["name"] == "u1"))
    assert "source timeout" in err["error"]
    # successful branch results still aggregate cleanly
    agg = orch.aggregate(sid)
    assert agg["merged"] == 2


# ---------------- ledger + authority invariants ----------------

def test_wave_is_attributed_in_orchestration_log(orch, op):
    sid = orch.swarm("t", budget=10, horizon=100)
    orch.execute_wave(sid, _units(2), _step_worker,
                      rationale="attribution check")
    row = op.db.execute(
        "SELECT decision,detail FROM orchestration_log WHERE "
        "swarm_id=? AND decision='execute_wave'",
        (sid,)).fetchone()
    assert row is not None
    detail = json.loads(row["detail"])
    assert detail["rationale"] == "attribution check"
    assert "critical_steps" in detail
    # failure attribution can now name a wave decision
    assert orch.attribute_failure(sid)["suspect"] == "execute_wave"


def test_module_holds_no_external_authority():
    """Static invariant: the orchestration layer must not import
    providers, approval executors, network or process-spawning
    modules — workers are caller-supplied and the module itself
    can authorize nothing. AST-checked against an exact import
    allowlist so docstrings can't false-positive the scan."""
    import ast
    import inspect
    import ops.orchestrate as mod
    tree = ast.parse(inspect.getsource(mod))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    allowed = {"concurrent.futures", "json", "time"}
    assert imported <= allowed, f"unexpected imports: {imported - allowed}"


def test_wave_results_never_claim_observed_evidence(orch, op):
    """Branch results are worker outputs — drafts/computations.
    Nothing in the wave path writes to the venture evidence pool
    or marks anything observed/verified."""
    sid = orch.swarm("t", budget=10, horizon=100)
    orch.execute_wave(sid, _units(2), _step_worker,
                      rationale="evidence boundary check")
    # the kernel's evidence report tables must be untouched
    for table in ("reports", "evidence"):
        try:
            n = op.db.execute(
                f"SELECT COUNT(*) c FROM {table}").fetchone()["c"]
        except Exception:
            continue  # table may not exist in this schema
        assert n == 0, f"wave wrote into {table}"


# --- advise_parallelism: deterministic policy baseline -------------------

def test_advise_cpu_never_parallelizes():
    from ops.orchestrate import advise_parallelism
    for workers_cap in (2, 8, 32):
        r = advise_parallelism("cpu", 6, 5.0, workers_cap=workers_cap)
        assert r["max_workers"] == 1
        assert r["reason"] == "cpu-on-threads-never-pays"
        assert r["expected_speedup_range"] == [1.0, 1.0]


def test_advise_unknown_defaults_serial():
    from ops.orchestrate import advise_parallelism
    r = advise_parallelism("unknown", 8, 10.0)
    assert r["max_workers"] == 1
    assert r["reason"] == "unknown-workload-serial-default"


def test_advise_small_units_do_not_pay():
    from ops.orchestrate import advise_parallelism
    # 0.2s units vs default 0.3s startup -> below the 3x crossover
    r = advise_parallelism("io", 6, 0.2)
    assert r["max_workers"] == 1
    assert r["reason"] == "units-too-small-startup-dominates"


def test_advise_large_io_units_parallelize_bounded():
    from ops.orchestrate import advise_parallelism
    r = advise_parallelism("io", 6, 2.0)
    assert r["max_workers"] == 6  # min(units, cap)
    assert r["expected_speedup_range"][1] <= 6.0
    # workers never exceed unit count — pure cost, measured
    r2 = advise_parallelism("io", 3, 2.0, workers_cap=8)
    assert r2["max_workers"] == 3


def test_advise_single_unit_and_validation():
    from ops.orchestrate import advise_parallelism
    import pytest
    assert advise_parallelism("io", 1, 5.0)["max_workers"] == 1
    with pytest.raises(ValueError):
        advise_parallelism("io", 0, 1.0)
    with pytest.raises(ValueError):
        advise_parallelism("io", 2, -1.0)


def test_advise_expected_speedup_never_exceeds_width():
    from ops.orchestrate import advise_parallelism
    for kind in ("io", "mixed"):
        r = advise_parallelism(kind, 10, 5.0, workers_cap=8)
        lo, hi = r["expected_speedup_range"]
        assert 1.0 <= lo <= hi <= min(10, 8)

