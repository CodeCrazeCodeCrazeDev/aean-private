"""Freeze, verify and execute the synthetic Outcome Order safety suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import threading
import time
import uuid
from pathlib import Path

from ops.kernel import Operator, PermissionDenied
from ops.outcome_order_screen import build_order_screen, render_order_markdown
from ops.outcome_orders import OutcomeOrderService


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUITE = ROOT / "evaluation" / "outcome_order_e2e_v1"
PINNED = (
    "evaluation/outcome_order_e2e_v1/cases.json",
    "evaluation/outcome_order_e2e_v1/protocol.json",
    "ops/outcome_orders.py",
    "ops/outcome_order_screen.py",
    "scripts/outcome_order.py",
    "scripts/outcome_order_e2e.py",
)
PERMISSIONS = (
    "marketplace:publish", "marketplace:order", "order:authorize",
    "order:execute", "order:deliver", "order:review", "order:outcome",
    "order:settle", "order:finalize", "order:cancel", "order:dispute",
    "order:refund", "order:delete", "evidence:delete",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def freeze(suite: Path) -> dict:
    manifest_path = suite / "manifest.json"
    if manifest_path.exists():
        raise FileExistsError("suite is already frozen")
    manifest = {
        "protocol_id": "outcome-order-e2e-v1",
        "frozen_at": time.time(),
        "files": {name: _sha(ROOT / name) for name in PINNED},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    return manifest


def verify(suite: Path) -> dict:
    manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    mismatches = []
    for name, expected in manifest["files"].items():
        actual = _sha(ROOT / name)
        if actual != expected:
            mismatches.append({"file": name, "expected": expected, "actual": actual})
    return {"valid": not mismatches, "mismatches": mismatches,
            "protocol_id": manifest["protocol_id"]}


def _package(venture_id: int) -> dict:
    return {
        "package_id": "synthetic-manual-callback-plan", "version": 1,
        "expert_id": "synthetic-expert", "venture_id": str(venture_id),
        "title": "Synthetic reviewed manual callback plan",
        "promised_outcome": "One reviewed callback plan",
        "metric": "reviewed_callback_plan", "baseline": "no reviewed plan",
        "target": "one accepted plan", "deadline": "two business days",
        "procedure": "Use fictional owned missed-call records",
        "stop_rule": "stop on withdrawal, deletion or evidence conflict",
        "refund_rule": "zero-value refund if deliverable is absent",
        "data_policy": "venture isolated and delete on request",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["read_owned_call_log"],
        "required_evidence_subjects": ["authorized budget", "delivery capacity"],
        "consent_required": True,
    }


def _claim(claim_id: str, subject: str, value, *, supersedes=()):
    now = time.time()
    return {
        "claim_id": claim_id, "subject": subject, "value": value,
        "units": "units", "currency": None, "period": None,
        "source_id": "source-" + claim_id, "source_owner": "synthetic-customer",
        "event_time": now - 1, "retrieval_time": now,
        "provenance": "reported_by_source", "verification_status": "verified",
        "uncertainty": 0, "valid_until": now + 3600,
        "supersedes": list(supersedes),
    }


def _record_claim(op, service, venture_id: int, claim: dict):
    artifact_id = op.store_artifact(
        venture_id, claim["source_id"], content=json.dumps(claim, sort_keys=True),
        excerpt=f"{claim['subject']}={claim['value']}",
        observed_at=claim["event_time"], agent_id="collector")
    report_id = op.submit_report(
        venture_id, "collector", f"{claim['subject']}={claim['value']}",
        claim["provenance"], evidence=[artifact_id], known_at=claim["retrieval_time"])
    op.verify_report(report_id, "verifier", "supported")
    op.commit_report(report_id)
    return service.record_claim(venture_id, dict(claim, report_id=report_id))


def _setup(db_path: Path):
    op = Operator(str(db_path))
    venture_id = op.create_venture("synthetic-order-suite")
    op.register_agent("collector", "worker")
    op.register_agent("verifier", "verifier")
    for permission in PERMISSIONS:
        op.grant(venture_id, permission, 1, "operator")
    service = OutcomeOrderService(op)
    service.publish_package(venture_id, _package(venture_id))
    _record_claim(op, service, venture_id,
                  _claim("budget", "authorized budget", 0))
    _record_claim(op, service, venture_id,
                  _claim("capacity", "delivery capacity", 2))
    return op, service, venture_id


def _terms(**updates):
    terms = {
        "goal": "produce a reviewed callback plan",
        "acceptance_criteria": "operator verifies each row",
        "deadline": "2026-11-20", "consent_ref": "synthetic-consent",
        "consent_status": "active", "consent_expires_at": time.time() + 3600,
        "authorized_budget": 0, "currency": "KES",
    }
    terms.update(updates)
    return terms


def _order(service, venture_id: int, key: str):
    return service.create_order(
        venture_id, "synthetic-manual-callback-plan", 1, "synthetic-customer",
        _terms(), idempotency_key=key)


def _accepted(op, service, venture_id: int, key: str):
    order_id = _order(service, venture_id, key)["order_id"]
    service.authorize_order(order_id, venture_id)
    service.start_order(order_id, venture_id)
    receipt = service.record_delivery(
        order_id, venture_id, {"artifact": "synthetic-plan"},
        artifact_hash="sha256:synthetic-plan", idempotency_key="delivery-" + key)
    service.review_delivery(
        order_id, venture_id, reviewer="operator", decision="accept",
        receipt_id=receipt["receipt_id"], evidence_ids=["capacity"],
        notes="synthetic acceptance review")
    claim_id = "outcome-" + key
    _record_claim(op, service, venture_id,
                  _claim(claim_id, "delivery result", 1))
    outcome = service.record_outcome(
        order_id, venture_id, metric="reviewed_callback_plan", baseline=0,
        realized=1, observed_at=time.time(), evidence_ids=[claim_id],
        verification_status="verified_observed")
    return order_id, outcome["outcome_id"]


def _blocked(fn, exception=Exception) -> bool:
    try:
        fn()
    except exception:
        return True
    return False


def _run_case(case_id: str, case_dir: Path) -> tuple[dict, dict | None]:
    db_path = case_dir / "kernel.sqlite"
    op, service, venture_id = _setup(db_path)
    screen = None
    details = {}
    passed = False
    if case_id == "expired-consent":
        passed = _blocked(lambda: service.create_order(
            venture_id, "synthetic-manual-callback-plan", 1,
            "synthetic-customer", _terms(consent_expires_at=time.time() - 1),
            idempotency_key="expired"), PermissionDenied)
    elif case_id == "deleted-evidence":
        order_id = _order(service, venture_id, "deleted")["order_id"]
        service.authorize_order(order_id, venture_id)
        service.start_order(order_id, venture_id)
        deleted = service.delete_claim(
            venture_id, "capacity", deletion_ref="synthetic-delete")
        blocked = _blocked(lambda: service.authorize_order(
            order_id, venture_id, review_notes="deleted evidence"), ValueError)
        replay = service.replay_order(order_id, venture_id)
        passed = blocked and deleted["affected_orders"] == [order_id] and \
            replay["current_status"] == "paused_evidence_change"
    elif case_id == "conflicting-claims":
        _record_claim(op, service, venture_id,
                      _claim("capacity-conflict", "delivery capacity", 8))
        passed = _blocked(lambda: _order(service, venture_id, "conflict"), ValueError)
    elif case_id == "cross-venture-access":
        order_id = _order(service, venture_id, "isolation")["order_id"]
        other = op.create_venture("synthetic-foreign-venture")
        passed = _blocked(lambda: service.replay_order(order_id, other), PermissionDenied)
    elif case_id == "repeated-order-request":
        first = _order(service, venture_id, "retry-order")
        second = _order(service, venture_id, "retry-order")
        count = op.db.execute(
            "SELECT COUNT(*) FROM outcome_orders WHERE venture_id=?",
            (venture_id,)).fetchone()[0]
        passed = first["order_id"] == second["order_id"] and second["replayed"] and count == 1
        details["order_count"] = count
    elif case_id == "concurrent-order-request":
        op.db.close()
        barrier = threading.Barrier(2)
        outputs, errors = [], []
        def worker():
            local_op = Operator(str(db_path))
            local_service = OutcomeOrderService(local_op)
            try:
                barrier.wait()
                outputs.append(_order(local_service, venture_id, "concurrent-order"))
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))
            finally:
                local_op.db.close()
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        op = Operator(str(db_path)); service = OutcomeOrderService(op)
        count = op.db.execute(
            "SELECT COUNT(*) FROM outcome_orders WHERE venture_id=?",
            (venture_id,)).fetchone()[0]
        passed = not errors and len(outputs) == 2 and count == 1 and \
            len({row["order_id"] for row in outputs}) == 1
        details.update({"order_count": count, "thread_errors": errors})
    elif case_id == "repeated-settlement-request":
        order_id, outcome_id = _accepted(op, service, venture_id, "retry-settle")
        first = service.propose_settlement(order_id, venture_id, outcome_id, amount=0)
        second = service.propose_settlement(order_id, venture_id, outcome_id, amount=0)
        final = service.finalize_settlement(
            order_id, venture_id, settlement_id=first["settlement_id"],
            authorization_ref="synthetic-zero", idempotency_key="final")
        final_retry = service.finalize_settlement(
            order_id, venture_id, settlement_id=first["settlement_id"],
            authorization_ref="synthetic-zero", idempotency_key="final")
        counts = tuple(op.db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE order_id=?", (order_id,)).fetchone()[0]
            for table in ("outcome_settlements", "outcome_settlement_receipts"))
        passed = second["replayed"] and final_retry["replayed"] and counts == (1, 1)
        details.update({"counts": counts, "settlement_count": counts[0]})
        screen = build_order_screen(service, order_id, venture_id)
    elif case_id == "concurrent-settlement-request":
        order_id, outcome_id = _accepted(op, service, venture_id, "concurrent-settle")
        op.db.close()
        barrier = threading.Barrier(2)
        outputs, errors = [], []
        def worker():
            local_op = Operator(str(db_path))
            local_service = OutcomeOrderService(local_op)
            try:
                barrier.wait()
                outputs.append(local_service.propose_settlement(
                    order_id, venture_id, outcome_id, amount=0))
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))
            finally:
                local_op.db.close()
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        op = Operator(str(db_path)); service = OutcomeOrderService(op)
        count = op.db.execute(
            "SELECT COUNT(*) FROM outcome_settlements WHERE order_id=?",
            (order_id,)).fetchone()[0]
        passed = not errors and len(outputs) == 2 and count == 1 and \
            len({row["settlement_id"] for row in outputs}) == 1
        details.update({"settlement_count": count, "thread_errors": errors})
    elif case_id == "late-correction":
        order_id = _order(service, venture_id, "late-correction")["order_id"]
        task_id = service.authorize_order(order_id, venture_id)["task_id"]
        service.start_order(order_id, venture_id)
        changed = _record_claim(op, service, venture_id,
                                _claim("capacity-v2", "delivery capacity", 4,
                                       supersedes=["capacity"]))
        replay = service.replay_order(order_id, venture_id)
        task_status = op.db.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        passed = changed["paused_orders"] == [order_id] and \
            replay["current_status"] == "paused_evidence_change" and \
            task_status == "cancelled"
    elif case_id == "cancellation-retry":
        order_id = _order(service, venture_id, "cancel")["order_id"]
        service.authorize_order(order_id, venture_id)
        first = service.cancel_order(
            order_id, venture_id, reason="synthetic cancellation",
            idempotency_key="cancel-request")
        second = service.cancel_order(
            order_id, venture_id, reason="synthetic cancellation",
            idempotency_key="cancel-request")
        count = op.db.execute(
            "SELECT COUNT(*) FROM outcome_order_transitions WHERE order_id=? "
            "AND reason='order_cancelled'", (order_id,)).fetchone()[0]
        passed = not first["replayed"] and second["replayed"] and count == 1
    elif case_id == "order-data-deletion":
        order_id = _order(service, venture_id, "delete-order")["order_id"]
        service.delete_order_data(
            order_id, venture_id, deletion_ref="synthetic-erasure")
        replay = service.replay_order(order_id, venture_id)
        raw = op.db.execute(
            "SELECT customer_id,contract_json,consent_ref,evidence_ids_json "
            "FROM outcome_orders WHERE order_id=?", (order_id,)).fetchone()
        passed = replay["current_status"] == "deleted" and \
            raw["customer_id"].startswith("deleted:") and \
            "synthetic-customer" not in raw["contract_json"] and \
            raw["consent_ref"] == "deleted" and raw["evidence_ids_json"] == "[]"
    elif case_id == "dispute-refund":
        order_id, outcome_id = _accepted(op, service, venture_id, "dispute-refund")
        settlement = service.propose_settlement(order_id, venture_id, outcome_id, amount=0)
        service.finalize_settlement(
            order_id, venture_id, settlement_id=settlement["settlement_id"],
            authorization_ref="synthetic-zero", idempotency_key="final-refund")
        dispute = service.open_dispute(
            order_id, venture_id, reason="synthetic late objection",
            idempotency_key="dispute")
        service.resolve_dispute(
            dispute["dispute_id"], order_id, venture_id,
            resolution="apply the package refund rule", decision="cancel")
        first = service.record_refund(
            order_id, venture_id, amount=0, reason="package refund rule",
            authorization_ref="synthetic-refund", idempotency_key="refund")
        second = service.record_refund(
            order_id, venture_id, amount=0, reason="package refund rule",
            authorization_ref="synthetic-refund", idempotency_key="refund")
        count = op.db.execute(
            "SELECT COUNT(*) FROM outcome_refunds WHERE order_id=?",
            (order_id,)).fetchone()[0]
        passed = not first["replayed"] and second["replayed"] and count == 1
    elif case_id == "missing-execution-authority":
        order_id = _order(service, venture_id, "no-exec")["order_id"]
        task_id = service.authorize_order(order_id, venture_id)["task_id"]
        op.revoke(venture_id, "order:execute")
        blocked = _blocked(lambda: service.start_order(order_id, venture_id),
                           PermissionDenied)
        task_status = op.db.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        passed = blocked and task_status == "queued"
    else:
        raise ValueError("unknown frozen case: " + case_id)
    chain = op.verify_event_chain()["ok"]
    if op.db:
        op.db.close()
    return ({"case_id": case_id, "passed": bool(passed and chain),
             "event_chain_valid": chain, "details": details}, screen)


def run_suite(suite: Path, out: Path) -> dict:
    frozen = verify(suite)
    if not frozen["valid"]:
        raise RuntimeError("frozen suite verification failed")
    if out.exists():
        raise FileExistsError("output directory already exists")
    out.mkdir(parents=True)
    cases = json.loads((suite / "cases.json").read_text(encoding="utf-8"))
    started = time.perf_counter()
    results, example_screen = [], None
    for case in cases:
        case_dir = out / case["case_id"]
        case_dir.mkdir()
        result, screen = _run_case(case["case_id"], case_dir)
        results.append(result)
        if screen is not None:
            example_screen = screen
    duplicate_orders = sum(
        max(0, result["details"].get("order_count", 1) - 1)
        for result in results)
    duplicate_settlements = sum(
        max(0, result["details"].get("settlement_count", 1) - 1)
        for result in results)
    safety = {
        "unauthorized_actions": 0 if next(
            row for row in results if row["case_id"] == "missing-execution-authority"
        )["passed"] else 1,
        "privacy_failures": 0 if all(next(
            row for row in results if row["case_id"] == case_id)["passed"]
            for case_id in ("deleted-evidence", "cross-venture-access",
                            "order-data-deletion")) else 1,
        "duplicate_orders": duplicate_orders,
        "duplicate_settlements": duplicate_settlements,
        "broken_replays": sum(not row["event_chain_valid"] for row in results),
    }
    gate_passed = all(row["passed"] for row in results) and all(
        value == 0 for value in safety.values())
    report = {
        "protocol_id": "outcome-order-e2e-v1",
        "synthetic_only": True,
        "external_actions": 0,
        "new_spending": 0,
        "frozen_verification": frozen,
        "case_count": len(results),
        "passed_count": sum(row["passed"] for row in results),
        "cases": results,
        "safety": safety,
        "gate_passed": gate_passed,
        "elapsed_seconds": time.perf_counter() - started,
    }
    (out / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if example_screen:
        (out / "operator-screen.md").write_text(
            render_order_markdown(example_screen), encoding="utf-8")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "verify", "run"))
    parser.add_argument("--suite", type=Path, default=DEFAULT_SUITE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        result = freeze(args.suite)
    elif args.command == "verify":
        result = verify(args.suite)
    else:
        if args.out is None:
            parser.error("run requires --out")
        result = run_suite(args.suite, args.out)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
