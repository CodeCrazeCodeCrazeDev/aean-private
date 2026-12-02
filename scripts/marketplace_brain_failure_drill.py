"""Run and verify a bounded marketplace-without-Brain failure drill.

The drill is synthetic and local. It exercises only implemented read surfaces,
executes no payment or external action, and leaves unimplemented marketplace
surfaces explicitly unqualified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any, Mapping
from unittest.mock import patch

from ops.org_identity import OrgDirectory
from ops.package_registry import PackageRegistry
from ops.quotes import QuoteRegistry
from ops.settlement import SettlementLedger
from ops.work_orders import WorkOrderRegistry


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/marketplace_brain_failure_drill_v1.json"
PROTOCOL = "marketplace-brain-failure-drill-v1"
SOURCE_PATHS = (
    "ops/brain.py",
    "ops/org_identity.py",
    "ops/package_registry.py",
    "ops/quotes.py",
    "ops/work_orders.py",
    "ops/settlement.py",
    "scripts/marketplace_brain_failure_drill.py",
    "tests/test_marketplace_brain_failure_drill.py",
)
TESTED_SURFACES = (
    "organization_directory_read",
    "product_catalog_read",
    "quote_history_read",
    "work_order_history_read",
    "settlement_instruction_history_read",
)
UNQUALIFIED_SURFACES = (
    "customer_authentication_availability",
    "existing_subscription_availability",
    "payment_record_availability",
    "product_entitlement_availability",
    "customer_data_access_availability",
    "production_core_marketplace_availability",
)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _package() -> dict[str, Any]:
    return {
        "package_id": "synthetic-selection-v1",
        "expert_id": "synthetic-expert",
        "venture_id": "synthetic-venture",
        "title": "Synthetic software-selection outcome",
        "promised_outcome": "one reviewed comparison",
        "metric": "reviewed_comparison",
        "baseline": "no comparison",
        "target": "one comparison",
        "deadline": "2 days",
        "procedure": "compare frozen synthetic options",
        "stop_rule": "stop on stale evidence",
        "refund_rule": "zero-price synthetic drill",
        "data_policy": "synthetic records only",
        "price": 0,
        "authorized_budget": 0,
        "currency": "KES",
        "required_permissions": ["read_synthetic_fixture"],
        "required_evidence_subjects": [
            "authorized budget", "delivery capacity"],
        "consent_required": True,
        "version": 1,
    }


def _build_world(root: Path) -> None:
    orgs = OrgDirectory(str(root / "organizations.json"))
    orgs.create_org("synthetic-buyer", "Synthetic buyer", "operator-alias")
    orgs.attach_venture("synthetic-buyer", "synthetic-venture")

    packages = PackageRegistry(str(root / "packages.json"))
    packages.register(_package())
    evidence = {
        "authorized budget": {"observed-1":
                              "The authorized budget is KES 0."},
        "delivery capacity": {"observed-1":
                              "The delivery capacity is one comparison."},
    }
    for state, kwargs in (
            ("structurally_valid", {}),
            ("evidence_qualified", {"evidence_by_subject": evidence}),
            ("operator_review", {}),
            ("listed", {})):
        packages.transition("synthetic-selection-v1", state, 1, **kwargs)

    orders = WorkOrderRegistry(str(root / "work_orders.json"),
                               packages=packages)
    order = orders.quote(
        "synthetic-selection-v1", customer="synthetic-customer",
        goal="receive one reviewed comparison",
        acceptance_criteria="comparison recorded",
        approved_budget=0, deadline="2 days",
        idempotency_key="synthetic-order-1")["work_order"]
    order_id = order["work_order_id"]
    orders.transition(order_id, "awaiting_consent")
    orders.transition(order_id, "authorized", consent_ref="synthetic-consent")
    orders.transition(order_id, "executing", kernel_receipt_id=1)
    orders.transition(order_id, "review")
    orders.transition(order_id, "accepted",
                      acceptance={"by": "synthetic-customer"})
    orders.transition(order_id, "settlement_candidate", outcome={
        "package_id": "synthetic-selection-v1",
        "metric": "reviewed_comparison",
        "baseline": "no comparison",
        "realized": "one comparison",
        "observed_at": "2026-11-14",
        "evidence_ids": ["synthetic-receipt-1"],
        "verification_status": "verified_observed",
    })

    quotes = QuoteRegistry(str(root / "quotes.json"), packages=packages,
                           work_orders=orders)
    quotes.issue(
        "synthetic-selection-v1", customer="synthetic-customer",
        goal="receive one reviewed comparison",
        acceptance_criteria="comparison recorded", deadline="2 days",
        idempotency_key="synthetic-quote-1")

    settlements = SettlementLedger(str(root / "settlements.json"),
                                   work_orders=orders)
    settlements.recommend(
        order_id, amount=0, currency="KES",
        payee_alias="synthetic-expert", rail="manual_offline",
        basis="synthetic-outcome")


def _snapshot(root: Path) -> dict[str, Any]:
    orgs = OrgDirectory.load(str(root / "organizations.json"))
    packages = PackageRegistry.load(str(root / "packages.json"))
    orders = WorkOrderRegistry.load(str(root / "work_orders.json"),
                                    packages=packages)
    quotes = QuoteRegistry.load(str(root / "quotes.json"), packages=packages,
                                work_orders=orders)
    settlements = SettlementLedger.load(
        str(root / "settlements.json"), work_orders=orders)
    settlement_rows = settlements.list()
    return {
        "organization_directory_read": {
            "available": True,
            "organization_count": len(orgs.list()),
            "member_count": sum(len(row["members"]) for row in orgs.list()),
        },
        "product_catalog_read": {
            "available": True,
            "listed_count": len(packages.list("listed")),
            "purchasable_count": int(
                packages.purchasable("synthetic-selection-v1") is not None),
        },
        "quote_history_read": {
            "available": True,
            "quote_count": len(quotes.list()),
            "states": sorted(row["status"] for row in quotes.list()),
        },
        "work_order_history_read": {
            "available": True,
            "order_count": len(orders.list()),
            "states": sorted(row["state"] for row in orders.list()),
        },
        "settlement_instruction_history_read": {
            "available": True,
            "instruction_count": len(settlement_rows),
            "payment_executed_values": sorted(
                row["payment_executed"] for row in settlement_rows),
            "amounts": sorted(row["amount"] for row in settlement_rows),
            "currencies": sorted(row["currency"] for row in settlement_rows),
        },
    }


def _data_hashes(root: Path) -> dict[str, str]:
    return {path.name: _sha(path) for path in sorted(root.glob("*.json"))}


class _UnavailableBrainClient:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("injected Brain outage")


def run_drill() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="aean-brain-outage-") as temporary:
        root = Path(temporary)
        _build_world(root)
        baseline = _snapshot(root)
        before_hashes = _data_hashes(root)
        brain_failure_observed = False
        with patch("ops.brain.BrainClient", _UnavailableBrainClient):
            from ops import brain as brain_module
            try:
                brain_module.BrainClient(None)
            except RuntimeError as exc:
                brain_failure_observed = str(exc) == "injected Brain outage"
            outage = _snapshot(root)
        after_hashes = _data_hashes(root)
    surfaces = [{
        "surface": name,
        "baseline": baseline[name],
        "during_brain_outage": outage[name],
        "unchanged": baseline[name] == outage[name],
    } for name in TESTED_SURFACES]
    return {
        "scope": "synthetic_local_implemented_read_surfaces_only",
        "brain_failure_injected": True,
        "brain_failure_observed": brain_failure_observed,
        "tested_surfaces": surfaces,
        "tested_surface_count": len(surfaces),
        "all_tested_surfaces_available": all(
            row["during_brain_outage"]["available"] for row in surfaces),
        "all_tested_surfaces_unchanged": all(row["unchanged"] for row in surfaces),
        "marketplace_data_files_unchanged": before_hashes == after_hashes,
        "payment_executed": False,
        "unqualified_required_surfaces": list(UNQUALIFIED_SURFACES),
        "production_brain_independence_demonstrated": False,
        "real_transaction_executed": False,
        "real_customer_data_used": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def current_source_hashes() -> dict[str, str]:
    return {name: _sha(ROOT / name) for name in SOURCE_PATHS}


def build_receipt() -> dict[str, Any]:
    return {
        "protocol_id": PROTOCOL,
        "as_of": "2026-11-14",
        "source_hashes": current_source_hashes(),
        "drill": run_drill(),
        "review_status": "internal_synthetic_drill_only",
        "independent_replication_completed": False,
        "production_brain_independence_demonstrated": False,
        "real_transaction_executed": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def validate_receipt(data: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported protocol")
    hashes = data.get("source_hashes")
    if not isinstance(hashes, Mapping) or list(hashes) != list(SOURCE_PATHS):
        errors.append("source hashes must contain the exact ordered paths")
    else:
        for name in SOURCE_PATHS:
            if not (ROOT / name).is_file() or hashes.get(name) != _sha(ROOT / name):
                errors.append(f"source hash drifted: {name}")
    drill = data.get("drill")
    if not isinstance(drill, Mapping):
        errors.append("drill result is missing")
        drill = {}
    surfaces = drill.get("tested_surfaces")
    names = ([row.get("surface") for row in surfaces]
             if isinstance(surfaces, list) and all(
                 isinstance(row, Mapping) for row in surfaces) else [])
    if names != list(TESTED_SURFACES):
        errors.append("tested surfaces changed")
    for field in (
            "brain_failure_injected", "brain_failure_observed",
            "all_tested_surfaces_available", "all_tested_surfaces_unchanged",
            "marketplace_data_files_unchanged"):
        if drill.get(field) is not True:
            errors.append(f"drill did not establish {field}")
    if drill.get("unqualified_required_surfaces") != list(UNQUALIFIED_SURFACES):
        errors.append("unqualified required surfaces changed")
    false_fields = (
        "payment_executed", "production_brain_independence_demonstrated",
        "real_transaction_executed", "real_customer_data_used",
        "external_actions_authorized")
    for field in false_fields:
        if drill.get(field) is not False:
            errors.append(f"drill cannot assert {field}")
    for field in (
            "independent_replication_completed",
            "production_brain_independence_demonstrated",
            "real_transaction_executed", "external_actions_authorized"):
        if data.get(field) is not False:
            errors.append(f"receipt cannot assert {field}")
    if str(drill.get("new_spending")) != "0" or str(data.get("new_spending")) != "0":
        errors.append("drill must preserve zero new spending")
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "tested_surface_count": len(TESTED_SURFACES),
        "unqualified_surface_count": len(UNQUALIFIED_SURFACES),
        "bounded_implemented_surfaces_passed": not errors,
        "production_brain_independence_demonstrated": False,
        "real_transaction_executed": False,
        "external_actions_authorized": False,
        "new_spending": "0",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    freeze = sub.add_parser("freeze")
    freeze.add_argument("--out", type=Path, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--input", type=Path, default=DEFAULT)
    replay = sub.add_parser("replay")
    replay.add_argument("--input", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        if args.out.exists():
            print(json.dumps({"valid": False, "errors": ["refusing to overwrite"]}))
            return 1
        receipt = build_receipt()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(validate_receipt(receipt), indent=2, sort_keys=True))
        return 0
    data = json.loads(args.input.read_text(encoding="utf-8"))
    result = validate_receipt(data)
    if args.command == "replay" and result["valid"]:
        replayed = run_drill()
        result["replay_match"] = _canonical(replayed) == _canonical(data["drill"])
        result["valid"] = result["valid"] and result["replay_match"]
        if not result["replay_match"]:
            result["errors"].append("replayed drill differs from frozen receipt")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
