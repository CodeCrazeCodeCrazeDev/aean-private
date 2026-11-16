"""AEAN operator commands for evidence-first software selection.

These commands manage catalog evidence and recommendation records only.  They
cannot purchase, provision, install, contact a vendor or move money.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.kernel import Operator
from ops.software_selection import SoftwareSelectionService
from ops.software_selection_screen import (build_selection_screen,
                                             render_selection_markdown)


def _json_file(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _base(sub, name: str, help_text: str):
    parser = sub.add_parser(name, help=help_text)
    parser.add_argument("--db", required=True)
    parser.add_argument("--venture", required=True, type=int)
    parser.add_argument("--actor", default="operator")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = _base(sub, "product-register", "register an immutable product version")
    p.add_argument("--product", required=True, help="JSON product file")

    p = _base(sub, "claim-record", "record a reviewed product claim or correction")
    p.add_argument("--claim", required=True, help="JSON claim file")

    p = _base(sub, "offer-register", "register a dated evidence-bound offer")
    p.add_argument("--offer", required=True, help="JSON offer file")

    p = _base(sub, "case-open", "open a consenting customer's requirements case")
    p.add_argument("--customer", required=True)
    p.add_argument("--requirements", required=True,
                   help="JSON requirements and consent file")
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "compare", "apply the evidence-first comparison gates")
    p.add_argument("--case", required=True)
    p.add_argument("--idempotency-key", required=True)

    p = _base(sub, "review", "quality-review a current recommendation")
    p.add_argument("--case", required=True)
    p.add_argument("--result", required=True)
    p.add_argument("--decision", choices=("approve", "reject"), required=True)
    p.add_argument("--notes", required=True)

    p = _base(sub, "replay", "recheck evidence, consent and the audit chain")
    p.add_argument("--case", required=True)
    p.add_argument("--result", required=True)

    p = _base(sub, "show", "render the read-only operator view")
    p.add_argument("--case", required=True)
    p.add_argument("--result")
    p.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p = _base(sub, "list-cases", "list venture-scoped selection cases")
    p.add_argument("--limit", type=int, default=100)
    return parser


def run(args) -> dict | list | str:
    operator = Operator(args.db)
    try:
        service = SoftwareSelectionService(operator)
        common = {"actor": args.actor}
        if args.command == "product-register":
            return service.register_product(
                args.venture, _json_file(args.product), **common)
        if args.command == "claim-record":
            return service.record_claim(
                args.venture, _json_file(args.claim), **common)
        if args.command == "offer-register":
            return service.register_offer(
                args.venture, _json_file(args.offer), **common)
        if args.command == "case-open":
            return service.open_case(
                args.venture, args.customer, _json_file(args.requirements),
                idempotency_key=args.idempotency_key, **common)
        if args.command == "compare":
            return service.compare(
                args.case, args.venture,
                idempotency_key=args.idempotency_key, **common)
        if args.command == "review":
            return service.review(
                args.result, args.case, args.venture,
                decision=args.decision, notes=args.notes,
                reviewer=args.actor)
        if args.command == "replay":
            return service.replay(
                args.result, args.case, args.venture,
                principal_id=args.actor)
        if args.command == "show":
            screen = build_selection_screen(
                service, args.case, args.venture, args.result,
                principal_id=args.actor)
            return (screen if args.format == "json"
                    else render_selection_markdown(screen))
        if args.limit < 1 or args.limit > 1000:
            raise ValueError("limit must be between 1 and 1000")
        operator.require_tenant_read(
            args.venture, args.actor, "selection")
        return [dict(row) for row in operator.db.execute(
            "SELECT case_id,venture_id,customer_alias,status,budget_minor,"
            "currency,billing_period,consent_status,consent_expires_at,updated_at "
            "FROM software_selection_cases WHERE venture_id=? "
            "ORDER BY updated_at DESC,case_id LIMIT ?",
            (args.venture, args.limit)).fetchall()]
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
