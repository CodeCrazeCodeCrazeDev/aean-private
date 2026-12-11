"""Validate and summarize the machine-readable research swarm registry.

The registry is a coordination contract, not evidence of independent
qualification.  Validation catches schema drift, dangling worker/task
references, missing resource/authority disclosures and artifact-hash
mismatches before a research cycle is reported.

    PYTHONPATH=. python scripts/research_swarm_registry.py validate
    PYTHONPATH=. python scripts/research_swarm_registry.py summary
"""
import argparse
import hashlib
import json
import os
import sys

REGISTRY = os.path.join("NEURAL_ARCHITECTURE_RESEARCH",
                        "SWARM_TASK_REGISTRY.json")

TASK_REQUIRED = [
    "task_id", "worker_ids", "state", "research_hypothesis",
    "candidate_architecture", "baseline_commit", "dataset",
    "experiment_configuration", "random_seeds", "acceptance_criteria",
    "resource_budget", "evidence_artifacts", "known_limitations",
    "research_dependencies", "independent_qualification_status",
]
WORKER_REQUIRED = [
    "worker_id", "name", "scope", "status", "active_task", "isolation",
    "evidence_refs", "limitations",
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_registry(path=REGISTRY):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate_registry(reg, root="."):
    errors = []
    if reg.get("registry_id") != "research-swarm-registry-v1":
        errors.append("unexpected registry_id")
    if not reg.get("baseline_commit"):
        errors.append("missing baseline_commit")
    mode = reg.get("execution_mode", {})
    if mode.get("parallelism_misrepresented") is not False:
        errors.append("parallelism_misrepresented must be explicitly false")
    if mode.get("actual_mode", "").startswith("independent"):
        errors.append("actual_mode cannot claim independence without evidence")

    workers = reg.get("workers", [])
    ids = [w.get("worker_id") for w in workers]
    if len(ids) != len(set(ids)):
        errors.append("duplicate worker_id")
    for w in workers:
        for key in WORKER_REQUIRED:
            if key not in w:
                errors.append(f"worker {w.get('worker_id')} missing {key}")
        if w.get("active_task") and not w.get("isolation", {}).get(
                "logical_scope"):
            errors.append(f"worker {w.get('worker_id')} active without scope")

    worker_ids = set(ids)
    task_ids = set()
    for t in reg.get("tasks", []):
        tid = t.get("task_id", "<missing>")
        for key in TASK_REQUIRED:
            if key not in t:
                errors.append(f"task {tid} missing {key}")
        if tid in task_ids:
            errors.append(f"duplicate task_id {tid}")
        task_ids.add(tid)
        for wid in t.get("worker_ids", []):
            if wid not in worker_ids:
                errors.append(f"task {tid} references unknown worker {wid}")
        if "same-session" in " ".join(t.get("known_limitations", [])) and \
                t.get("independent_qualification_status", "").startswith(
                    "qualified"):
            errors.append(f"task {tid} overclaims same-session qualification")
        for art in t.get("evidence_artifacts", []):
            path = art.get("path")
            want = art.get("sha256")
            if not path:
                errors.append(f"task {tid} artifact missing path")
                continue
            full = os.path.join(root, path)
            if want and os.path.exists(full):
                got = sha256_file(full)
                if got != want:
                    errors.append(
                        f"task {tid} artifact {path} sha256 mismatch")
            elif want and not os.path.exists(full):
                errors.append(f"task {tid} artifact {path} missing")
    active = {w.get("active_task") for w in workers if w.get("active_task")}
    for tid in active:
        if tid not in task_ids:
            errors.append(f"active worker references unknown task {tid}")
    return errors


def summary(reg):
    workers = reg.get("workers", [])
    tasks = reg.get("tasks", [])
    by_status = {}
    for w in workers:
        by_status[w.get("status", "unknown")] = \
            by_status.get(w.get("status", "unknown"), 0) + 1
    return {
        "registry_id": reg.get("registry_id"),
        "baseline_commit": reg.get("baseline_commit"),
        "program_qualification_status": reg.get(
            "program_qualification_status"),
        "workers": len(workers),
        "worker_statuses": by_status,
        "tasks": len(tasks),
        "active_tasks": [t.get("task_id") for t in tasks
                         if t.get("state", "").startswith("predeclared")
                         or t.get("state") == "active"],
        "actual_mode": reg.get("execution_mode", {}).get("actual_mode"),
        "paid_credits_authorized": reg.get("execution_mode", {}).get(
            "paid_credits_authorized"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["validate", "summary"])
    ap.add_argument("--registry", default=REGISTRY)
    args = ap.parse_args(argv)
    reg = load_registry(args.registry)
    if args.command == "summary":
        print(json.dumps(summary(reg), indent=2))
        return 0
    errors = validate_registry(reg)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"valid": True, "errors": []}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
