"""swarm_bench — controlled serial-vs-parallel measurement for
PARL-style wave execution (Kimi K2.5 Agent Swarm adaptation).

The question this answers is the one ops/orchestrate.py provably
cannot answer wave-internally: does parallel execution actually
shorten end-to-end latency? Interleaved threads inflate each
other's wall time, so a single parallel run contains no valid
sequential baseline. Here the SAME units run through the SAME
machinery at max_workers 1/2/4/8 — the serial arm is the control,
machine load inflates every arm, and only ratios are evidence.

Measurement-instrument findings baked into this design:
  - cpu-loop calibration on the measurement box varies by TWO
    ORDERS OF MAGNITUDE minute-to-minute under load (same 100k
    loop: ~77ms/unit in one window, 13.8s in another). cpu-timing
    numbers here are disclosed as unstable, not cited as evidence.
    The cpu_parallelism_is_fake verdict is STRUCTURAL (the GIL),
    not dependent on these numbers.
  - thread startup economics dominate small units (measured
    ~300-500ms empty pool startup under load). Units are sized at
    1s io — the scale of the real wide-search workload (network
    retrieval), which is the only scale where a speedup claim
    matters for this repo.

Usage:  PYTHONPATH=. python scripts/swarm_bench.py [--out data/swarm_bench.json]
"""
import argparse
import json
import platform
import statistics
import sys
import time

from ops import Operator
from ops.orchestrate import Orchestrator

UNITS_PER_WAVE = 6
REPS = 2
IO_SLEEP = 1.0
CPU_N = 100_000


def io_worker(payload):
    time.sleep(payload.get("sleep", IO_SLEEP))
    return {"ok": True, "steps": 1}


def cpu_worker(payload):
    x = 0
    for i in range(payload.get("n", CPU_N)):
        x += i * i
    return {"x": x, "steps": 1}


def mixed_worker(payload):
    if payload["i"] % 2 == 0:
        time.sleep(IO_SLEEP)
        return {"kind": "io", "steps": 1}
    x = 0
    for i in range(CPU_N):
        x += i * i
    return {"kind": "cpu", "x": x, "steps": 1}


def run_arm(orch, workload, worker, max_workers):
    """Median wall-clock over REPS waves of identical units."""
    units = [{"name": f"{workload}-u{i}", "payload": {"i": i}}
             for i in range(UNITS_PER_WAVE)]
    walls, waves = [], []
    for rep in range(REPS):
        sid = orch.swarm(f"{workload}-w{max_workers}-r{rep}",
                         budget=100, horizon=500)
        wave = orch.execute_wave(
            sid, units, worker, max_workers=max_workers,
            rationale=f"controlled benchmark arm {workload} "
                      f"workers={max_workers}")
        walls.append(wave["wall_seconds"])
        waves.append(wave)
    return statistics.median(walls), waves[-1]


def thread_economics_probe():
    """Empty-pool startup and per-thread stagger: the fixed cost
    parallelism must overcome before it can pay."""
    import concurrent.futures
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda p: 1, [{}] * 4))
    startup_4 = time.time() - t0
    starts = []

    def probe(i):
        starts.append((i, time.time()))
        return i

    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(probe, range(4)))
    span = max(s for _, s in starts) - t0 if starts else 0.0
    return {"empty_pool_startup_seconds_4w": round(startup_4, 4),
            "last_worker_start_delay_seconds": round(span, 4)}


def stability_probe():
    """Disclosure instrument: run the same cpu loop 3x and report
    spread. If min/max differ by >2x, cpu timings in this file are
    noise and only the io numbers carry evidence."""
    times = []
    for _ in range(3):
        t0 = time.time()
        x = 0
        for i in range(50_000):
            x += i * i
        times.append(time.time() - t0)
    spread = max(times) / min(times) if min(times) > 0 else 99.0
    return {"loop50k_seconds": [round(t, 4) for t in times],
            "max_min_spread": round(spread, 2),
            "cpu_timings_trustworthy": spread < 2.0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/swarm_bench.json")
    args = ap.parse_args()

    op = Operator(":memory:")
    op.vid = op.create_venture("swarm-bench")
    orch = Orchestrator(op)

    workloads = {"io_like": io_worker, "cpu_pure": cpu_worker,
                 "mixed": mixed_worker}
    arms = [1, 2, 4, 8]
    results = {}
    for wl, worker in workloads.items():
        rows = {}
        serial_wall = None
        for w in arms:
            wall, wave = run_arm(orch, wl, worker, w)
            if w == 1:
                serial_wall = wall
            rows[str(w)] = {
                "wall_seconds_median": round(wall, 4),
                "speedup_vs_serial": round(serial_wall / wall, 3)
                if wall > 0 and serial_wall else None,
                "cpu_utilization": wave["cpu_utilization"],
                "steps_upper_bound_gain":
                    wave["parallel_gain_steps_upper_bound"],
                "finish_rate": wave["finish_rate"],
            }
        results[wl] = rows

    stability = stability_probe()
    out = {
        "protocol": "swarm-bench-v1",
        "basis": "measured wall-clock, controlled serial-vs-parallel "
                 "comparison through identical machinery; synthetic "
                 "workers; NOT real workload evidence",
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": __import__("os").cpu_count(),
        },
        "thread_economics": thread_economics_probe(),
        "stability": stability,
        "params": {"units_per_wave": UNITS_PER_WAVE, "reps": REPS,
                   "io_sleep_seconds": IO_SLEEP, "cpu_iterations": CPU_N},
        "declared_expectations": {
            "io_like": "speedup rises toward min(units, workers) — "
                       "the wide-search case Agent Swarm was built for",
            "cpu_pure": "speedup ~= 1.0 or worse regardless of workers "
                        "(GIL serialization — STRUCTURAL, not dependent "
                        "on these numbers)",
            "mixed": "between io and cpu",
        },
        "results": results,
        "steps_blindness_note": "parallel_gain_steps_upper_bound is "
                                "constant across worker counts within "
                                "each workload — the arithmetic cannot "
                                "see execution reality; only the "
                                "measured speedup column is evidence",
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(results, indent=2))
    print(json.dumps({"thread_economics": out["thread_economics"],
                      "stability": stability}, indent=2))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
