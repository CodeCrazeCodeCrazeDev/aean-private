"""AEAN operator commands for the audited Outcome Package lifecycle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.kernel import Operator
from ops.outcome_order_screen import build_order_screen, render_order_markdown
from ops.outcome_orders import OutcomeOrderService


def _json_file(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _ids(value: str):
    return [item.strip() for item in value.split(",") if item.strip()]


def _base(sub, name, help_text):
    parser = sub.add_parser(name, help=help_text)
    parser.add_argument("--db", required=True)
    parser.add_argument("--venture", required=True, type=int)
    parser.add_argument("--actor", default="operator")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = _base(sub, "package-publish", "publish an immutable Outcome Package")
    p.add_argument("--package", required=True, help="JSON package file")

    p = _base(sub, "claim-record", "record evidence already bound to a kernel report")
    p.add_argument("--claim", required=True, help="JSON claim file")

    p = _base(sub, "order-create", "create an idempotent customer order")
    p.add_argument("--package-id", required=True)
    p.add_argument("--version", required=True, type=int)
    p.add_argument("--customer", required=True)
    p.add_argument("--terms", required=True, help="JSON order terms file")
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "authorize", "authorize bounded work")
    p.add_argument("--order", required=True)
    p.add_argument("--review-notes", default="")

    p = _base(sub, "start", "start the kernel task")
    p.add_argument("--order", required=True)

    p = _base(sub, "deliver", "record a delivery receipt")
    p.add_argument("--order", required=True)
    p.add_argument("--payload", required=True, help="JSON delivery file")
    p.add_argument("--artifact-hash", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "review", "accept, reject or dispute a delivery")
    p.add_argument("--order", required=True)
    p.add_argument("--receipt", required=True)
    p.add_argument("--decision", required=True,
                   choices=("accept", "reject", "dispute"))
    p.add_argument("--evidence", default="")
    p.add_argument("--notes", default="")

    p = _base(sub, "outcome", "record a verified observed outcome")
    p.add_argument("--order", required=True)
    p.add_argument("--metric", required=True)
    p.add_argument("--baseline", required=True, help="JSON value")
    p.add_argument("--realized", required=True, help="JSON value")
    p.add_argument("--observed-at", required=True, type=float)
    p.add_argument("--evidence", required=True)

    p = _base(sub, "settlement-propose", "bind an outcome to a settlement candidate")
    p.add_argument("--order", required=True)
    p.add_argument("--outcome", required=True)
    p.add_argument("--amount", required=True, type=float)

    p = _base(sub, "settlement-finalize", "record authorized final settlement")
    p.add_argument("--order", required=True)
    p.add_argument("--settlement", required=True)
    p.add_argument("--authorization-ref", required=True)
    p.add_argument("--idempotency-key", required=True)
    p.add_argument("--external-receipt-ref")

    p = _base(sub, "cancel", "cancel pending work")
    p.add_argument("--order", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "dispute-open", "open an order dispute")
    p.add_argument("--order", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "dispute-resolve", "resolve an order dispute")
    p.add_argument("--order", required=True)
    p.add_argument("--dispute", required=True)
    p.add_argument("--resolution", required=True)
    p.add_argument("--decision", required=True,
                   choices=("accept", "reject", "cancel"))

    p = _base(sub, "refund", "record an authorized refund")
    p.add_argument("--order", required=True)
    p.add_argument("--amount", required=True, type=float)
    p.add_argument("--reason", required=True)
    p.add_argument("--authorization-ref", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "claim-delete", "delete evidence content and invalidate dependants")
    p.add_argument("--claim", required=True)
    p.add_argument("--deletion-ref", required=True)

    p = _base(sub, "order-delete", "redact customer order data")
    p.add_argument("--order", required=True)
    p.add_argument("--deletion-ref", required=True)

    p = _base(sub, "replay", "replay the complete order record")
    p.add_argument("--order", required=True)

    p = _base(sub, "show", "render the read-only operator screen")
    p.add_argument("--order", required=True)
    p.add_argument("--format", choices=("json", "markdown"), default="markdown")
    return parser


def run(args) -> dict | str:
    operator = Operator(args.db)
    try:
        service = OutcomeOrderService(operator)
        common = {"actor": args.actor}
        command = args.command
        if command == "package-publish":
            return service.publish_package(args.venture, _json_file(args.package), **common)
        if command == "claim-record":
            return service.record_claim(args.venture, _json_file(args.claim), **common)
        if command == "order-create":
            return service.create_order(
                args.venture, args.package_id, args.version, args.customer,
                _json_file(args.terms), idempotency_key=args.idempotency_key, **common)
        if command == "authorize":
            return service.authorize_order(
                args.order, args.venture, review_notes=args.review_notes, **common)
        if command == "start":
            return service.start_order(args.order, args.venture, **common)
        if command == "deliver":
            return service.record_delivery(
                args.order, args.venture, _json_file(args.payload),
                artifact_hash=args.artifact_hash,
                idempotency_key=args.idempotency_key, **common)
        if command == "review":
            return service.review_delivery(
                args.order, args.venture, reviewer=args.actor, decision=args.decision,
                receipt_id=args.receipt, evidence_ids=_ids(args.evidence), notes=args.notes)
        if command == "outcome":
            return service.record_outcome(
                args.order, args.venture, metric=args.metric,
                baseline=json.loads(args.baseline), realized=json.loads(args.realized),
                observed_at=args.observed_at, evidence_ids=_ids(args.evidence),
                verification_status="verified_observed", **common)
        if command == "settlement-propose":
            return service.propose_settlement(
                args.order, args.venture, args.outcome, amount=args.amount, **common)
        if command == "settlement-finalize":
            return service.finalize_settlement(
                args.order, args.venture, settlement_id=args.settlement,
                authorization_ref=args.authorization_ref,
                idempotency_key=args.idempotency_key,
                external_receipt_ref=args.external_receipt_ref, **common)
        if command == "cancel":
            return service.cancel_order(
                args.order, args.venture, reason=args.reason,
                idempotency_key=args.idempotency_key, **common)
        if command == "dispute-open":
            return service.open_dispute(
                args.order, args.venture, reason=args.reason,
                idempotency_key=args.idempotency_key, **common)
        if command == "dispute-resolve":
            return service.resolve_dispute(
                args.dispute, args.order, args.venture, resolution=args.resolution,
                decision=args.decision, **common)
        if command == "refund":
            return service.record_refund(
                args.order, args.venture, amount=args.amount, reason=args.reason,
                authorization_ref=args.authorization_ref,
                idempotency_key=args.idempotency_key, **common)
        if command == "claim-delete":
            return service.delete_claim(
                args.venture, args.claim, deletion_ref=args.deletion_ref, **common)
        if command == "order-delete":
            return service.delete_order_data(
                args.order, args.venture, deletion_ref=args.deletion_ref, **common)
        if command == "replay":
            return service.replay_order(
                args.order, args.venture, principal_id=args.actor)
        screen = build_order_screen(
            service, args.order, args.venture, principal_id=args.actor)
        return screen if args.format == "json" else render_order_markdown(screen)
    finally:
        operator.db.close()


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    result = run(args)
    print(result if isinstance(result, str) else json.dumps(
        result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
