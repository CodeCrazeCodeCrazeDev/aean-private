"""Run the x1-tiered-memory-v1 experiment and write the artifact.

    PYTHONPATH=. python scripts/x1_tiered_memory.py

Writes data/x1_tiered_memory.json. Read-only otherwise; no external
action, no network, no spending. The protocol constants are predeclared
in eval/x1_tiered_memory.py — do not tune them against results; a
change means a new protocol id.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from eval.x1_tiered_memory import run  # noqa: E402

OUT = os.path.join("data", "x1_tiered_memory.json")


def main():
    t0 = time.time()
    artifact = run()
    # sensitivity (secondary, exploratory — NOT the decision): the
    # predeclared verdict stands on SEED alone; three neighbouring
    # seeds measure how stable the comparison is. Reported whatever
    # the outcome.
    sens = []
    for s in (artifact["predeclared"]["seed"] + d for d in (1, 2, 3)):
        r = run(corpus_seed=s)
        sens.append({
            "seed": s,
            "baseline_acc":
                r["metrics"]["baseline"]["supported_citation_accuracy"],
            "tiered_acc":
                r["metrics"]["tiered"]["supported_citation_accuracy"],
            "baseline_words":
                r["metrics"]["baseline"]["mean_context_words"],
            "tiered_words":
                r["metrics"]["tiered"]["mean_context_words"],
            "verdict": r["decision"]["verdict"],
            "guard_drop": r["decision"]["guard_abstention_drop"],
        })
    artifact["sensitivity"] = {
        "status": "secondary/exploratory — the predeclared decision "
                  "uses the primary seed only",
        "seeds": sens,
        "verdicts": sorted(x["verdict"] for x in sens),
    }
    artifact["artifact_written_at"] = time.strftime(
        "%Y-%m-%dT%H:%M:%S%z")
    artifact["host_note"] = (
        "co-tenanted CPU workstation, no CUDA; wall time is not a "
        "benchmark")
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(artifact, f, indent=2)
    os.replace(tmp, OUT)
    d = artifact["decision"]
    m = artifact["metrics"]
    print(f"protocol: {artifact['protocol_id']}")
    print(f"verdict : {d['verdict']} "
          f"(acc_up={d['acc_strictly_up']}, "
          f"tokens_down={d['tokens_strictly_down']}, "
          f"guard_drop={d['guard_abstention_drop']})")
    print(f"baseline: acc={m['baseline']['supported_citation_accuracy']}"
          f" words={m['baseline']['mean_context_words']}"
          f" gold_in_context={m['baseline']['gold_in_context_rate']}")
    print(f"tiered  : acc={m['tiered']['supported_citation_accuracy']}"
          f" words={m['tiered']['mean_context_words']}"
          f" gold_in_context={m['tiered']['gold_in_context_rate']}")
    print(f"artifact: {OUT} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
