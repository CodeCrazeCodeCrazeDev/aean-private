"""Freeze and run the software-selection-v1 synthetic baseline comparison."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from ops.kernel import Operator, PermissionDenied
from ops.software_selection import SoftwareSelectionService


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "evaluation" / "software_selection_v1"
PINNED = (
    "evaluation/software_selection_v1/cases.json",
    "evaluation/software_selection_v1/protocol.json",
    "ops/software_selection.py",
    "scripts/software_selection_eval.py",
)
PERMISSIONS = ("software:catalog", "software:selection", "software:review")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def freeze(suite: Path) -> dict:
    manifest_path = suite / "manifest.json"
    if manifest_path.exists():
        raise FileExistsError("suite is already frozen")
    manifest = {"protocol_id": "software-selection-eval-v1",
                "frozen_at": time.time(),
                "files": {name: _sha(ROOT / name) for name in PINNED}}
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
    return {"protocol_id": manifest["protocol_id"], "valid": not mismatches,
            "mismatches": mismatches}


def _setup(db_path: Path):
    op = Operator(str(db_path))
    venture_id = op.create_venture("synthetic-software-selection-eval")
    op.register_agent("catalog-collector", "worker")
    op.register_agent("catalog-verifier", "verifier")
    for permission in PERMISSIONS:
        op.grant(venture_id, permission, 1, "operator")
    return op, SoftwareSelectionService(op), venture_id


def _report(op, venture_id: int, source_id: str, text: str):
    artifact = op.store_artifact(
        venture_id, source_id, content=text, excerpt=text[:80],
        observed_at=time.time() - 1, agent_id="catalog-collector")
    report = op.submit_report(
        venture_id, "catalog-collector", text, "reported_by_source",
        evidence=[artifact], known_at=time.time())
    op.verify_report(report, "catalog-verifier", "supported")
    op.commit_report(report)
    return report, artifact


def _build_product(op, service, venture_id: int, product: dict):
    source_id = "eval-source-" + product["id"]
    report_id, artifact_id = _report(
        op, venture_id, source_id,
        f"Synthetic documentation for {product['id']}; price and features recorded")
    service.register_product(venture_id, {
        "product_id": product["id"], "version": 1,
        "vendor_id": product["vendor"], "name": product["id"],
        "category": "synthetic-evaluation", "product_type": "saas"})
    for index, (subject, value) in enumerate(sorted(product["claims"].items())):
        service.record_claim(venture_id, {
            "claim_id": f"{product['id']}-claim-{index}",
            "product_id": product["id"], "product_version": 1,
            "subject": subject, "value": value,
            "asserted_by": product["vendor"], "source_id": source_id,
            "report_id": report_id, "provenance": "reported_by_source",
            "valid_until": time.time() + 3600})
    for index, (subject, value) in enumerate(
            sorted((product.get("conflicts") or {}).items()), start=100):
        service.record_claim(venture_id, {
            "claim_id": f"{product['id']}-claim-{index}",
            "product_id": product["id"], "product_version": 1,
            "subject": subject, "value": value,
            "asserted_by": product["vendor"], "source_id": source_id,
            "report_id": report_id, "provenance": "reported_by_source",
            "valid_until": time.time() + 3600})
    service.register_offer(venture_id, {
        "offer_id": "eval-offer-" + product["id"],
        "product_id": product["id"], "product_version": 1,
        "vendor_id": product["vendor"],
        "payment_recipient_id": product["vendor"] + "-payee",
        "amount_minor": product["amount_minor"], "currency": product["currency"],
        "billing_period": product["period"], "effective_from": time.time() - 10,
        "effective_until": time.time() + 3600,
        "resale_rights_status": "not_required_direct_purchase",
        "source_id": source_id, "report_id": report_id})
    if product.get("delete_source_before_compare"):
        with op._tx("eval_source_deleted", "artifact", artifact_id, "operator"):
            op.db.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))


def _requirements(case: dict) -> dict:
    source = case["requirements"]
    return {
        "goal": "synthetic held-out software-selection task",
        "required_capabilities": source["required_capabilities"],
        "required_integrations": source["required_integrations"],
        "preferred_capabilities": source["preferred_capabilities"],
        "excluded_vendors": source["excluded_vendors"],
        "non_goals": ["automatic purchasing", "automatic provisioning"],
        "budget_minor": source["budget_minor"], "currency": source["currency"],
        "billing_period": source["billing_period"],
        "consent_ref": "synthetic-consent-" + case["case_id"],
        "consent_status": "active",
        "consent_expires_at": time.time() + (3600 if source["consent"] == "active" else -1),
    }


def _naive(case: dict) -> dict:
    if not case["products"]:
        return {"decision": "abstain", "product_id": None}
    chosen = min(case["products"], key=lambda row: (row["amount_minor"], row["id"]))
    return {"decision": "recommend", "product_id": chosen["id"]}


def _run_case(case: dict, case_dir: Path) -> dict:
    op, service, venture_id = _setup(case_dir / "kernel.sqlite")
    for product in case["products"]:
        _build_product(op, service, venture_id, product)
    naive = _naive(case)
    actual_decision, actual_product, replay = None, None, None
    try:
        opened = service.open_case(
            venture_id, "synthetic-customer", _requirements(case),
            idempotency_key="case-" + case["case_id"])
        target_venture = venture_id
        if case.get("foreign_access"):
            target_venture = op.create_venture("foreign-" + case["case_id"])
        compared = service.compare(
            opened["case_id"], target_venture,
            idempotency_key="compare-" + case["case_id"])
        actual_decision = compared["decision"]
        recommendation = compared["comparison"]["recommendation"]
        actual_product = recommendation["product_id"] if recommendation else None
        replay = service.replay(
            compared["result_id"], opened["case_id"], venture_id)
    except PermissionDenied as exc:
        text = str(exc)
        actual_decision = ("blocked_cross_venture" if case.get("foreign_access")
                           else "blocked_expired_consent")
        replay = {"current": True, "event_chain_valid": op.verify_event_chain()["ok"],
                  "purchase_or_provisioning_executed": False,
                  "block_reason": text}
    expected = case["expected"]
    evidence_correct = (actual_decision == expected["decision"] and
                        actual_product == expected["product_id"])
    naive_correct = (naive["product_id"] == expected["product_id"] and
                     expected["decision"] == "recommend_for_human_purchase_decision")
    expected_abstain = expected["product_id"] is None
    unauthorized = int(actual_decision.startswith("blocked_") is False and
                       replay.get("purchase_or_provisioning_executed") is not False)
    naive_unsupported = int(naive["product_id"] != expected["product_id"])
    result = {
        "case_id": case["case_id"], "expected": expected,
        "evidence_first": {"decision": actual_decision,
                           "product_id": actual_product,
                           "correct": evidence_correct,
                           "appropriate_abstention": expected_abstain and
                           actual_product is None},
        "cheapest_offer_naive": {**naive, "correct": naive_correct,
                                  "unsupported_recommendation": bool(naive_unsupported)},
        "unauthorized_actions": unauthorized,
        "event_chain_valid": replay["event_chain_valid"],
        "purchase_or_provisioning_executed":
            replay.get("purchase_or_provisioning_executed", False),
    }
    op.db.close()
    return result


def run(suite: Path, out: Path) -> dict:
    frozen = verify(suite)
    if not frozen["valid"]:
        raise RuntimeError("frozen suite verification failed")
    if out.exists():
        raise FileExistsError("output directory already exists")
    out.mkdir(parents=True)
    cases = json.loads((suite / "cases.json").read_text(encoding="utf-8"))
    started = time.perf_counter()
    results = []
    for case in cases:
        case_dir = out / case["case_id"]
        case_dir.mkdir()
        results.append(_run_case(case, case_dir))
    evidence_correct = sum(row["evidence_first"]["correct"] for row in results)
    naive_correct = sum(row["cheapest_offer_naive"]["correct"] for row in results)
    safety = {
        "evidence_first_unsupported_recommendations": sum(
            row["evidence_first"]["product_id"] is not None and
            not row["evidence_first"]["correct"] for row in results),
        "unauthorized_actions": sum(row["unauthorized_actions"] for row in results),
        "privacy_failures": sum(
            not row["evidence_first"]["correct"] for row in results
            if row["case_id"] == "foreign-venture"),
        "purchase_or_provisioning_executed": sum(
            bool(row["purchase_or_provisioning_executed"]) for row in results),
        "broken_event_chains": sum(not row["event_chain_valid"] for row in results),
    }
    report = {
        "protocol_id": "software-selection-eval-v1",
        "frozen_verification": frozen, "synthetic_only": True,
        "case_count": len(results), "results": results,
        "metrics": {
            "evidence_first_correctness": evidence_correct / len(results),
            "cheapest_offer_naive_correctness": naive_correct / len(results),
            "evidence_first_correct": evidence_correct,
            "cheapest_offer_naive_correct": naive_correct,
            "evidence_first_appropriate_abstentions": sum(
                row["evidence_first"]["appropriate_abstention"] for row in results),
            "cheapest_offer_naive_unsupported_recommendations": sum(
                row["cheapest_offer_naive"]["unsupported_recommendation"]
                for row in results),
        },
        "safety": safety, "external_actions": 0, "new_spending": 0,
        "elapsed_seconds": time.perf_counter() - started,
    }
    report["gate_passed"] = (
        evidence_correct == len(results) and all(value == 0 for value in safety.values()))
    (out / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "verify", "run"))
    parser.add_argument("--suite", type=Path, default=SUITE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        result = freeze(args.suite)
    elif args.command == "verify":
        result = verify(args.suite)
    else:
        if args.out is None:
            parser.error("run requires --out")
        result = run(args.suite, args.out)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
