"""Record and assess AEAN commercial-readiness documentation.

Passing means required documents are current enough for human review.  It does
not determine legal compliance, grant authority or authorize payment.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.commercial_readiness import CommercialReadinessService, STAGES
from ops.kernel import Operator


def _base(sub, name, help_text):
    parser = sub.add_parser(name, help=help_text)
    parser.add_argument("--db", required=True)
    parser.add_argument("--venture", required=True, type=int)
    parser.add_argument("--actor", default="operator")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = _base(sub, "record", "record a reviewed control or correction")
    p.add_argument("--record", required=True, help="JSON control record")
    p.add_argument("--idempotency-key", required=True)
    p = _base(sub, "check", "validate a control record without recording it")
    p.add_argument("--record", required=True, help="JSON control record")
    p.add_argument("--idempotency-key", required=True)
    p = _base(sub, "assess", "assess a staged documentation gate")
    p.add_argument("--stage", required=True, choices=tuple(STAGES))
    p.add_argument("--as-of", type=float)
    p = _base(sub, "review", "bind a human decision to a current assessment")
    p.add_argument("--stage", required=True, choices=tuple(STAGES))
    p.add_argument("--decision", required=True, choices=("approved", "rejected"))
    p.add_argument("--expected-snapshot-hash", required=True)
    p.add_argument("--notes", required=True)
    p.add_argument("--reviewed-by", default="operator")
    p.add_argument("--idempotency-key", required=True)
    p = _base(sub, "list", "list current or historical control records")
    p.add_argument("--control")
    p.add_argument("--history", action="store_true")
    return parser


def run(args):
    operator = Operator(args.db)
    try:
        service = CommercialReadinessService(operator)
        if args.command == "check":
            payload = json.loads(Path(args.record).read_text(encoding="utf-8"))
            return service.check_control(
                args.venture, payload, idempotency_key=args.idempotency_key,
                actor=args.actor)
        if args.command == "record":
            payload = json.loads(Path(args.record).read_text(encoding="utf-8"))
            return service.record_control(
                args.venture, payload, idempotency_key=args.idempotency_key,
                actor=args.actor)
        if args.command == "assess":
            return service.assess(
                args.venture, args.stage, actor=args.actor, as_of=args.as_of)
        if args.command == "review":
            return service.review(
                args.venture, args.stage, decision=args.decision,
                expected_snapshot_hash=args.expected_snapshot_hash,
                notes=args.notes, reviewed_by=args.reviewed_by,
                idempotency_key=args.idempotency_key, actor=args.actor)
        operator.require_tenant_read(
            args.venture, args.actor, "commercial")
        where = ["venture_id=?"]
        values = [args.venture]
        if args.control:
            where.append("control_name=?")
            values.append(args.control)
        if not args.history:
            where.append("lifecycle_status='active'")
        return [dict(row) for row in operator.db.execute(
            "SELECT record_id,control_name,determination,jurisdiction,"
            "evidence_kind,source_id,report_id,reviewed_by,reviewed_at,"
            "expires_at,notes,supersedes,lifecycle_status,created_at FROM "
            "commercial_readiness_records WHERE " + " AND ".join(where) +
            " ORDER BY control_name,created_at", values).fetchall()]
    finally:
        operator.db.close()


def main(argv=None) -> int:
    result = run(build_parser().parse_args(argv))
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
