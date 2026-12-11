"""Fictional, zero-spending persistence proof for one Outcome Package order."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time

from ops.kernel import Operator
from ops.outcome_orders import OutcomeOrderService


def write_json(path, value):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def package(venture_id):
    return {
        "package_id": "manual-callback-plan", "version": 1,
        "expert_id": "fictional-expert", "venture_id": str(venture_id),
        "title": "Reviewed manual callback plan",
        "promised_outcome": "One reviewed callback plan",
        "metric": "reviewed_callback_plan", "baseline": "no reviewed plan",
        "target": "one accepted plan", "deadline": "two business days",
        "procedure": "Prioritize fictional missed-call records for manual review",
        "stop_rule": "stop on consent withdrawal or evidence conflict",
        "refund_rule": "refund if the accepted deliverable is absent",
        "data_policy": "venture isolated and delete on withdrawal",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["read_owned_call_log"],
        "required_evidence_subjects": ["authorized budget", "delivery capacity"],
        "consent_required": True,
    }


def claim(claim_id, subject, value, *, supersedes=()):
    now = time.time()
    return {"claim_id": claim_id, "subject": subject, "value": value,
            "units": "units", "currency": None, "period": None,
            "source_id": f"fictional-{claim_id}",
            "source_owner": "fictional-customer",
            "event_time": now - 1, "retrieval_time": now,
            "provenance": "reported_by_source",
            "verification_status": "verified", "uncertainty": 0,
            "valid_until": now + 3600, "supersedes": list(supersedes)}


def record_verified_claim(operator, service, venture_id, value):
    artifact_id = operator.store_artifact(
        venture_id, value["source_id"],
        content=json.dumps(value, sort_keys=True),
        excerpt=f"{value['subject']}={value['value']}",
        observed_at=value["event_time"], agent_id="collector")
    report_id = operator.submit_report(
        venture_id, "collector", f"{value['subject']}={value['value']}",
        value["provenance"], evidence=[artifact_id],
        known_at=value["retrieval_time"])
    operator.verify_report(report_id, "verifier", "supported")
    operator.commit_report(report_id)
    return service.record_claim(venture_id, dict(value, report_id=report_id))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    if os.path.exists(out):
        raise SystemExit("output directory already exists")
    os.makedirs(out)
    db_path = os.path.join(out, "kernel.sqlite")
    operator = Operator(db_path)
    try:
        venture_id = operator.create_venture("fictional-callback-owner")
        operator.register_agent("collector", "worker")
        operator.register_agent("verifier", "verifier")
        for permission in ("marketplace:publish", "marketplace:order",
                           "order:authorize", "order:execute", "order:deliver",
                           "order:review", "order:outcome", "order:settle"):
            operator.grant(venture_id, permission, 1, "operator")
        service = OutcomeOrderService(operator)
        service.publish_package(venture_id, package(venture_id))
        record_verified_claim(operator, service, venture_id,
                              claim("budget-v1", "authorized budget", 0))
        record_verified_claim(operator, service, venture_id,
                              claim("capacity-v1", "delivery capacity", 2))
        order = service.create_order(
            venture_id, "manual-callback-plan", 1, "fictional-customer",
            {"goal": "produce one reviewed manual callback plan",
             "acceptance_criteria": "operator checks every row against owned records",
             "deadline": "2026-11-20", "consent_ref": "fictional-consent-v1",
             "consent_status": "active", "authorized_budget": 0,
             "currency": "KES"}, idempotency_key="fictional-order-v1")
        first = service.authorize_order(order["order_id"], venture_id)
        service.start_order(order["order_id"], venture_id)
        correction = record_verified_claim(
            operator, service, venture_id,
            claim("capacity-v2", "delivery capacity", 4,
                  supersedes=["capacity-v1"]))
        second = service.authorize_order(
            order["order_id"], venture_id,
            review_notes="reviewed capacity-v2 and revised the delivery plan")
        service.start_order(order["order_id"], venture_id)
        receipt = service.record_delivery(
            order["order_id"], venture_id, {"artifact": "fictional-plan-v2"},
            artifact_hash="sha256:fictional-plan-v2", idempotency_key="delivery-v1")
        service.review_delivery(
            order["order_id"], venture_id, reviewer="operator", decision="accept",
            receipt_id=receipt["receipt_id"], evidence_ids=["capacity-v2"],
            notes="reviewed the capacity correction and revised plan")
        record_verified_claim(operator, service, venture_id,
                              claim("delivery-observed", "delivery result", 1))
        outcome = service.record_outcome(
            order["order_id"], venture_id, metric="reviewed_callback_plan",
            baseline=0, realized=1, observed_at=time.time(),
            evidence_ids=["delivery-observed"],
            verification_status="verified_observed")
        service.propose_settlement(
            order["order_id"], venture_id, outcome["outcome_id"], amount=0)
        before = service.replay_order(order["order_id"], venture_id)
    finally:
        operator.db.close()

    reopened = Operator(db_path)
    try:
        after = OutcomeOrderService(reopened).replay_order(order["order_id"], venture_id)
        comparable_before = dict(before)
        comparable_after = dict(after)
        replay_equal = comparable_before == comparable_after
        receipt_summary = {
            "scenario": "fictional_synthetic",
            "new_spending": 0,
            "external_actions": 0,
            "order_id": order["order_id"],
            "first_task_cancelled_after_correction": first["task_id"] != second["task_id"],
            "correction_paused_order": correction["paused_orders"] == [order["order_id"]],
            "current_status": after["current_status"],
            "event_chain_valid": after["event_chain_valid"],
            "replay_equal_after_restart": replay_equal,
            "replay_sha256": digest(after),
        }
        write_json(os.path.join(out, "replay-before-restart.json"), before)
        write_json(os.path.join(out, "replay-after-restart.json"), after)
        write_json(os.path.join(out, "verification.json"), receipt_summary)
        print(json.dumps(receipt_summary, indent=2, sort_keys=True))
    finally:
        reopened.db.close()


if __name__ == "__main__":
    main()
