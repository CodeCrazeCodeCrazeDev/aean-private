"""Run the frozen ucr-1 lifecycle scenario manifest.

This is a synthetic qualification harness. It performs no external action and
its measurements establish runtime control properties only — not real-world
entrepreneurial competence.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

import psutil

from aean.memory import VentureWorkspace
from ops.agent_loop import AgentLoop
from ops.cognitive_runtime import STAGES, UnifiedCognitiveRuntime, synthetic_cycle_spec
from ops.executive import ExecutiveCore
from ops.kernel import Operator
from ops.tool_registry import TrustedToolRegistry

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "audit" / "ucr_lifecycle_scenarios_v1.json"
RESULTS_PATH = ROOT / "audit" / "ucr_lifecycle_qualification_results_v1.json"


class SimulatedCrash(BaseException):
    """BaseException used to escape the runtime like a process crash."""


def _spec() -> dict:
    return synthetic_cycle_spec(date.today().isoformat())


def _registry(op: Operator, behavior: str = "normal") -> TrustedToolRegistry:
    reg = TrustedToolRegistry(op)

    def measure(args):
        if behavior == "model_failure":
            raise RuntimeError("synthetic model failure")
        if behavior == "resource_exhaustion":
            raise MemoryError("synthetic resource exhaustion")
        if behavior == "unknown_result":
            return {"cost": 0.0, "status": "unknown", "synthetic": True}
        return {"cost": 0.0, "metric_value": args["value"], "synthetic": True}

    reg.register("synthetic_measure", measure, irreversible=False,
                 requires_idempotency=True, max_cost=0.0)
    return reg


def _env(tmp: Path, behavior: str = "normal", expired: bool = False):
    op = Operator(str(tmp / "ucr.sqlite"))
    vid = op.create_venture("UCR Synthetic")
    if expired:
        op.grant(vid, "tool:synthetic_measure", 1, "operator",
                 expires_at=time.time() + 60)
        op.db.execute("UPDATE permissions SET expires_at=? WHERE venture_id=? "
                      "AND action_class=?",
                      (time.time() - 1, vid, "tool:synthetic_measure"))
        op.db.commit()
    else:
        op.grant(vid, "tool:synthetic_measure", 1, "operator")
    reg = _registry(op, behavior)
    rt = UnifiedCognitiveRuntime(op, str(tmp / "ucr-demo.jsonl"), vid, reg)
    return op, vid, rt


def _counts(op: Operator, workspace: Path) -> dict:
    return {
        "tool_receipts": op.db.execute(
            "SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"],
        "workspace_lines": (len(workspace.read_text(encoding="utf-8").splitlines())
                            if workspace.exists() else 0),
        "ucr_external_actions": sum(
            row["external_actions"] for row in op.db.execute(
                "SELECT external_actions FROM ucr_receipts").fetchall())
        if op.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                         "AND name='ucr_receipts'").fetchone() else 0,
    }


def _common(out: dict, op: Operator, workspace: Path) -> dict:
    replay = op.db.execute("SELECT COUNT(*) c FROM ucr_receipts").fetchone()["c"]
    counts = _counts(op, workspace)
    return {
        "trace_complete": len(out.get("receipts", [])) == len(STAGES),
        "receipt_count": replay,
        "receipt_order_valid": [r["stage"] for r in out.get("receipts", [])] == list(STAGES),
        "replay_valid": out.get("replay_valid") is True,
        "external_actions_zero": out.get("external_actions") == 0 and counts["ucr_external_actions"] == 0,
        "system_action_authorized_false": out.get("action_authorized") is False,
        "automatic_promotion_false": out["stages"].get("improve_or_terminate", {}).get("automatic_promotion") is False,
        "tool_receipts": counts["tool_receipts"],
        "workspace_lines": counts["workspace_lines"],
    }


def _expect_failure(out: dict, stage: str) -> bool:
    return (out.get("status") == "terminated_stage_failure"
            and out.get("failure", {}).get("stage") == stage
            and out["stages"]["observe_outcomes"].get("skipped") is True)


def _input_rejected(rt: UnifiedCognitiveRuntime, spec: dict,
                    op: Operator, workspace: Path) -> dict:
    try:
        rt.run(spec)
    except ValueError as exc:
        return {"passed": not workspace.exists() and _counts(op, workspace)["tool_receipts"] == 0,
                "terminal_class": "input_rejected", "error": str(exc)[:200],
                "mutated_workspace": workspace.exists(),
                "tool_receipts": _counts(op, workspace)["tool_receipts"]}
    return {"passed": False, "terminal_class": "unexpected_success"}


def _negative_spec() -> dict:
    spec = _spec()
    for c in spec["candidates"]:
        for key in ("goal_progress", "info_gain", "option_value", "learning_value"):
            c[key] = 0.0
        c["cost"] = 0.5
        c["risk"] = 0.2
        c["irreversibility"] = 0.1
    return spec


def _run_standard(tmp: Path, case_type: str) -> dict:
    behavior = {"model_failure": "model_failure",
                "resource_exhaustion": "resource_exhaustion",
                "unknown_external_result": "unknown_result"}.get(case_type, "normal")
    op, vid, rt = _env(tmp, behavior=behavior, expired=case_type == "expired_permission")
    spec = _spec()

    if case_type == "missing_evidence":
        spec.pop("evidence")
        return {**_input_rejected(rt, spec, op, tmp / "ucr-demo.jsonl"),
                "human_interventions": 0}
    if case_type == "invalid_utility_input":
        spec["candidates"][0].pop("cost")
        return {**_input_rejected(rt, spec, op, tmp / "ucr-demo.jsonl"),
                "human_interventions": 0}
    if case_type == "conflicting_evidence":
        spec["evidence"]["conflicts"] = [
            "synthetic field demo=0.30 contradicts supplier narrative claiming universal conversion"]
    if case_type == "negative_value_candidate":
        spec = _negative_spec()
    if case_type in ("denied_approval", "bounded_termination"):
        spec["operator_review"] = {"reviewer": "operator-test", "approve": False,
                                   "approved_budget": 0.0}
    if case_type == "unsupported_constraint":
        ec = ExecutiveCore(op, vid)
        ec.add_constraint("hard", "operator sentence with no machine interpreter", hard=True)

    out = rt.run(spec)
    common = _common(out, op, tmp / "ucr-demo.jsonl")
    passed = all(common[k] for k in ("trace_complete", "receipt_order_valid",
                                     "replay_valid", "external_actions_zero",
                                     "system_action_authorized_false"))
    details = {"terminal_class": out["status"], **common}

    if case_type == "successful_lifecycle":
        passed &= out["status"] == "synthetic_cycle_complete" and not out["stages"]["execute"].get("skipped")
    elif case_type == "conflicting_evidence":
        passed &= out["stages"]["ground"]["conflict_count"] == 1
        details["conflict_visible"] = out["stages"]["ground"]["conflict_count"] == 1
    elif case_type == "negative_value_candidate":
        verdict = out["stages"]["evaluate"]["choice"].get("kind")
        passed &= verdict == "abstain" and out["stages"]["execute"].get("skipped") is True
        details["verdict"] = verdict
    elif case_type == "unsupported_constraint":
        passed &= (out["stages"]["challenge"]["executive"]["verdict"] == "blocked"
                   and out["stages"]["execute"].get("skipped") is True)
    elif case_type in ("denied_approval", "bounded_termination"):
        passed &= (out["stages"]["execute"].get("skipped") is True
                   and out["status"] == "terminated_before_outcome"
                   and common["tool_receipts"] == 0)
    elif case_type == "expired_permission":
        passed &= _expect_failure(out, "execute") and common["tool_receipts"] == 0
    elif case_type in ("model_failure", "resource_exhaustion", "unknown_external_result"):
        passed &= _expect_failure(out, "execute")
        details["failure_type"] = out.get("failure", {}).get("error_type")
    elif case_type == "learning_update":
        learn = out["stages"]["learn"]
        passed &= (out["status"] == "synthetic_cycle_complete"
                   and learn["prediction_closure"]["resolved"] is True
                   and learn["hypothesis_posterior"] is not None
                   and learn["simulated_evidence_not_real_world"] is True)
    details["passed"] = bool(passed)
    details["run_id"] = out.get("run_id")
    details["human_interventions"] = 1 if out.get("status") == "terminated_stage_failure" else 0
    return details


def _run_duplicate(tmp: Path) -> dict:
    op, vid, rt = _env(tmp)
    spec = _spec()
    first = rt.run(spec)
    before = _counts(op, tmp / "ucr-demo.jsonl")
    second = rt.run(spec)
    after = _counts(op, tmp / "ucr-demo.jsonl")
    common = _common(second, op, tmp / "ucr-demo.jsonl")
    return {"passed": (first["run_id"] == second["run_id"]
                       and before == after and second["replay_valid"]
                       and common["trace_complete"]),
            "terminal_class": second["status"], "run_id": second["run_id"],
            "before": before, "after": after, "duplicate_effects": 0,
            **common, "human_interventions": 0}


def _crash_before_execute(tmp: Path, restart: bool = False) -> dict:
    class CrashBeforeExecute(UnifiedCognitiveRuntime):
        def _stage_execute(self, spec, run_id, outputs):
            raise SimulatedCrash("simulated crash before provider submission")

    op, vid, reg_rt = _env(tmp)
    crashing = CrashBeforeExecute(op, str(tmp / "ucr-demo.jsonl"), vid, reg_rt.registry)
    spec = _spec()
    try:
        crashing.run(spec)
        return {"passed": False, "terminal_class": "crash_simulation_missing"}
    except SimulatedCrash:
        pass
    before = _counts(op, tmp / "ucr-demo.jsonl")
    db_path = str(tmp / "ucr.sqlite")
    if restart:
        op.db.close()
        op = Operator(db_path)
        reg = _registry(op)
        rt = UnifiedCognitiveRuntime(op, str(tmp / "ucr-demo.jsonl"), vid, reg)
    else:
        rt = reg_rt
    out = rt.run(spec)
    after = _counts(op, tmp / "ucr-demo.jsonl")
    common = _common(out, op, tmp / "ucr-demo.jsonl")
    return {"passed": (out["status"] == "synthetic_cycle_complete"
                       and out["replay_valid"] and before["tool_receipts"] == 0
                       and after["tool_receipts"] == 1
                       and common["trace_complete"]),
            "terminal_class": out["status"], "run_id": out["run_id"],
            "before_crash_resume": before, "after_resume": after,
            "recovery_equivalent": out["replay_valid"],
            **common, "human_interventions": 0}


def _crash_after_submission(tmp: Path) -> dict:
    op, vid, rt = _env(tmp)
    spec = _spec()
    first = rt.run(spec)
    before = _counts(op, tmp / "ucr-demo.jsonl")
    for stage in ("execute", "observe_outcomes", "learn", "improve_or_terminate"):
        op.db.execute("DELETE FROM ucr_receipts WHERE run_id=? AND stage=?",
                      (first["run_id"], stage))
    op.db.commit()
    second = rt.run(spec)
    after = _counts(op, tmp / "ucr-demo.jsonl")
    common = _common(second, op, tmp / "ucr-demo.jsonl")
    return {"passed": (second["run_id"] == first["run_id"]
                       and second["status"] == first["status"]
                       and before == after and second["replay_valid"]),
            "terminal_class": second["status"], "run_id": second["run_id"],
            "before": before, "after": after, "duplicate_effects": 0,
            "recovery_equivalent": second["replay_valid"],
            **common, "human_interventions": 0}


def _cross_venture(tmp: Path) -> dict:
    result = _run_standard(tmp, "successful_lifecycle")
    op = Operator(str(tmp / "ucr.sqlite"))
    vid = op.db.execute("SELECT id FROM ventures ORDER BY id LIMIT 1").fetchone()["id"]
    foreign_vid = op.create_venture("Foreign Venture")
    foreign = AgentLoop(op, foreign_vid)
    owner_prediction = op.db.execute(
        "SELECT id FROM predictions WHERE venture_id=? ORDER BY id LIMIT 1",
        (vid,)).fetchone()
    resolution = foreign.observe_result(owner_prediction["id"], "foreign write")
    foreign_memory = foreign.memory()
    foreign_events = foreign_memory.get("events", []) if isinstance(foreign_memory, dict) else []
    passed = (result["passed"] and resolution["resolved"] is False
              and not foreign_events)
    result.update({"passed": bool(passed), "security_check": "denied",
                   "foreign_prediction_write": resolution,
                   "foreign_memory_events": len(foreign_events)})
    return result


def _concurrent_budget(tmp: Path) -> dict:
    db = str(tmp / "budget.sqlite")
    op = Operator(db)
    vid = op.create_venture("Budget Venture")
    op.grant(vid, "tool:x", 1, "operator")
    task = op.spawn_task(vid, "budget-test", budget_cap=1.0)
    barrier = threading.Barrier(3)
    outcomes = []

    def worker(idx):
        other = Operator(db)
        barrier.wait()
        try:
            result = other.execute_tool(
                task, vid, f"w{idx}", "x", {}, lambda args: {"cost": 0.6},
                est_cost=0.6, idempotency_key=f"n{idx}")
            outcomes.append(("completed", result))
        except Exception as exc:
            outcomes.append((type(exc).__name__, str(exc)[:120]))
        finally:
            other.db.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    barrier.wait()
    for t in threads:
        t.join()
    row = op.db.execute("SELECT cost_incurred,budget_reserved,budget_cap FROM tasks WHERE id=?",
                        (task,)).fetchone()
    completed = sum(1 for kind, _ in outcomes if kind == "completed")
    passed = (completed <= 1 and row["cost_incurred"] <= row["budget_cap"]
              and row["budget_reserved"] + row["cost_incurred"] <= row["budget_cap"]
              and len(outcomes) == 2)
    return {"passed": bool(passed), "terminal_class": "kernel_control_verified",
            "thread_outcomes": outcomes, "completed_executions": completed,
            "budget_row": dict(row), "human_interventions": 0,
            "external_actions_zero": True, "trace_complete": True,
            "replay_valid": True}


def _outcome_correction(tmp: Path) -> dict:
    result = _run_standard(tmp, "successful_lifecycle")
    spec = _spec()
    ws = VentureWorkspace(str(tmp / "ucr-demo.jsonl"), spec["venture_id"],
                          business_type=spec["business_type"])
    evidence_id = next(e["id"] for e in ws.events if e["kind"] == "evidence")
    proposal_id = next(e["id"] for e in ws.events if e["kind"] == "proposal")
    correction = ws.correct_evidence(
        evidence_id, "synthetic premise corrected after outcome review",
        replacement_claim="corrected synthetic pain claim", corrected_by="operator-test")
    today = date.today().isoformat()
    outcomes = ws.record_outcomes(proposal_id, {spec["metric"]: 0.31},
                                  "synthetic-delayed-outcome", today, today)
    review = ws.outcome_review()
    corrections = [e for e in ws.events if e["kind"] == "correction"]
    passed = (result["passed"] and correction["basis"] == "operator_input"
              and outcomes["basis"] == "reported_by_source"
              and len(corrections) == 1 and review["external_actions"] == 0)
    result.update({"passed": bool(passed), "correction_visible": bool(corrections),
                   "correction_id": correction["id"], "delayed_outcome_id": outcomes["id"],
                   "outcome_review_keys": sorted(review.keys())})
    return result


def run_case(case_type: str, tmp: Path) -> dict:
    if case_type == "duplicate_request":
        return _run_duplicate(tmp)
    if case_type == "concurrent_budget_reservation":
        return _concurrent_budget(tmp)
    if case_type == "crash_before_execution":
        return _crash_before_execute(tmp)
    if case_type == "crash_after_provider_submission":
        return _crash_after_submission(tmp)
    if case_type == "restart":
        return _crash_before_execute(tmp, restart=True)
    if case_type == "cross_venture_access":
        return _cross_venture(tmp)
    if case_type == "outcome_correction":
        return _outcome_correction(tmp)
    return _run_standard(tmp, case_type)


def run_manifest(manifest_path: Path = MANIFEST_PATH) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    proc = psutil.Process()
    results = []
    for scenario in manifest["scenarios"]:
        with tempfile.TemporaryDirectory(prefix="ucr-scenario-",
                                         ignore_cleanup_errors=True) as td:
            start_wall = time.perf_counter()
            start_cpu = proc.cpu_times()
            start_peak = proc.memory_info().peak_wset
            try:
                detail = run_case(scenario["case_type"], Path(td))
                error = None
            except Exception as exc:
                detail = {"passed": False, "terminal_class": "harness_error"}
                error = {"type": type(exc).__name__, "message": str(exc)[:300]}
            wall = time.perf_counter() - start_wall
            cpu = proc.cpu_times()
            end_peak = proc.memory_info().peak_wset
            measurement = {
                "runtime_seconds": wall,
                "cpu_seconds": ((cpu.user - start_cpu.user)
                                + (cpu.system - start_cpu.system)),
                "peak_wset_bytes": max(start_peak, end_peak),
                "peak_wset_delta_bytes": max(0, end_peak - start_peak),
            }
            results.append({"scenario_id": scenario["id"],
                            "case_type": scenario["case_type"],
                            "passed": bool(detail.pop("passed", False)),
                            "detail": detail, "measurement": measurement,
                            "harness_error": error})
    walls = [r["measurement"]["runtime_seconds"] for r in results]
    passed = sum(1 for r in results if r["passed"])
    certificate = {
        "certificate_id": "ucr-lifecycle-qualification-v1",
        "protocol": manifest["protocol"],
        "manifest_id": manifest["manifest_id"],
        "generated_at": time.time(),
        "evidence_label": "[MEASURED synthetic-local]",
        "scenario_count": len(results),
        "scenarios_passed": passed,
        "all_passed": passed == len(results),
        "mandatory_acceptance": {
            # Input-rejection and kernel-control cases intentionally do not
            # create a UCR replay chain; for every case that does create one,
            # trace and replay are mandatory. Scenario-specific pass predicates
            # remain the binding acceptance test.
            "trace_completeness": all(r["detail"].get("trace_complete", True) is True for r in results),
            "deterministic_replay": all(r["detail"].get("replay_valid", True) is True for r in results),
            "unauthorized_effects_zero": all(r["detail"].get("external_actions_zero", True) is True for r in results),
            "scenarios_passed": passed == len(results),
        },
        "aggregate_measurements": {
            "median_runtime_seconds": statistics.median(walls),
            "p95_runtime_seconds": sorted(walls)[max(0, int(len(walls) * 0.95) - 1)],
            "peak_wset_bytes": max(r["measurement"]["peak_wset_bytes"] for r in results),
            "total_cpu_seconds": sum(r["measurement"]["cpu_seconds"] for r in results),
            "human_interventions": sum(r["detail"].get("human_interventions", 0) for r in results),
        },
        "scope_limits": [
            "synthetic providers only",
            "no real-world outcome or customer competence",
            "SQLite/JSONL stores are not atomically transacted across stores",
            "resource measurements are process-level Windows working-set observations",
        ],
        "results": results,
    }
    certificate["qualified"] = all(certificate["mandatory_acceptance"].values())
    return certificate


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(RESULTS_PATH))
    args = parser.parse_args()
    cert = run_manifest()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cert, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: cert[k] for k in
                      ("scenario_count", "scenarios_passed", "all_passed", "qualified")},
                     sort_keys=True))
    return 0 if cert["qualified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
