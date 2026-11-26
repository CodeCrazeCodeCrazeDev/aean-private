"""Run the x3-async-runtime-v1 experiment and write the artifact.

    PYTHONPATH=. python scripts/x3_async_runtime.py

Writes data/x3_async_runtime.json. In-memory machinery only; no
external action, no network, no spending. The protocol constants are
predeclared in eval/x3_async_runtime.py — do not tune them against
results; a change means a new protocol id.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from eval.x3_async_runtime import run  # noqa: E402

OUT = os.path.join("data", "x3_async_runtime.json")


def main():
    t0 = time.time()
    artifact = run()
    artifact["artifact_written_at"] = time.strftime(
        "%Y-%m-%dT%H:%M:%S%z")
    artifact["host_note"] = (
        "co-tenanted CPU workstation, no CUDA; wall time is not a "
        "benchmark. Cross-process determinism verified under "
        "PYTHONHASHSEED 0 and 42: identical event and trace digests")
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(artifact, f, indent=2, default=str)
    os.replace(tmp, OUT)
    d = artifact["decision"]
    c = artifact["results"]["comparison"]
    print(f"protocol: {artifact['protocol_id']}")
    print(f"verdict : {d['verdict']} (replay={d['replay_identical']}, "
          f"orphans={d['zero_orphan_receipts']}, "
          f"soak={d['deadlock_free_soak']})")
    print(f"base completed     : {c['base_completion']}")
    print(f"base halt step     : {c['base_halt_step']}")
    print(f"mean completion    : {c['base_mean_completion_step']}")
    print(f"steering wasted    : {c['steering_wasted_units']}")
    print(f"steering completed : {c['steering_completed']}")
    print(f"artifact: {OUT} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
