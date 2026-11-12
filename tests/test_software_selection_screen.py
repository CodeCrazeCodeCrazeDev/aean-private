"""Read-only cockpit coverage for software-selection-v1."""

import os
import tempfile
import time

from fastapi.testclient import TestClient

from cockpit import CockpitSettings, create_app
from ops.kernel import Operator
from ops.software_selection import SoftwareSelectionService
from ops.software_selection_screen import build_selection_screen
from scripts.software_selection import build_parser as cli_parser, run as cli_run


def _source_report(op, venture_id, source_id, text):
    artifact = op.store_artifact(
        venture_id, source_id, content=text, excerpt=text,
        observed_at=time.time() - 1, agent_id="catalog-collector")
    report = op.submit_report(
        venture_id, "catalog-collector", text, "reported_by_source",
        evidence=[artifact], known_at=time.time())
    op.verify_report(report, "catalog-verifier", "supported")
    op.commit_report(report)
    return report


def _fixture(path=":memory:"):
    op = Operator(path)
    venture_id = op.create_venture("selection-screen-fixture")
    op.register_agent("catalog-collector", "worker")
    op.register_agent("catalog-verifier", "verifier")
    for permission in ("software:catalog", "software:selection",
                       "software:review"):
        op.grant(venture_id, permission, 1, "operator")
    service = SoftwareSelectionService(op)
    service.register_product(venture_id, {
        "product_id": "scheduler", "version": 1,
        "vendor_id": "vendor-a", "name": "Scheduler",
        "category": "operations", "product_type": "saas",
    })
    old_report = _source_report(op, venture_id, "vendor-doc-old",
                                "calendar integration supported")
    service.record_claim(venture_id, {
        "claim_id": "claim-old", "product_id": "scheduler",
        "product_version": 1, "subject": "integration:calendar",
        "value": True, "asserted_by": "vendor-a",
        "source_id": "vendor-doc-old", "report_id": old_report,
        "provenance": "reported_by_source",
        "valid_until": time.time() + 3600,
    })
    new_report = _source_report(op, venture_id, "vendor-doc-new",
                                "calendar integration no longer supported")
    service.record_claim(venture_id, {
        "claim_id": "claim-new", "product_id": "scheduler",
        "product_version": 1, "subject": "integration:calendar",
        "value": False, "asserted_by": "vendor-a",
        "source_id": "vendor-doc-new", "report_id": new_report,
        "provenance": "reported_by_source", "supersedes": "claim-old",
        "valid_until": time.time() + 3600,
    })
    price_report = _source_report(op, venture_id, "vendor-price",
                                  "monthly price KES 1200")
    service.register_offer(venture_id, {
        "offer_id": "offer-monthly", "product_id": "scheduler",
        "product_version": 1, "vendor_id": "vendor-a",
        "payment_recipient_id": "vendor-a-payee", "amount_minor": 120000,
        "currency": "KES", "billing_period": "month",
        "effective_from": time.time() - 10,
        "effective_until": time.time() + 3600,
        "resale_rights_status": "not_required_direct_purchase",
        "source_id": "vendor-price", "report_id": price_report,
    })
    opened = service.open_case(
        venture_id, "customer-001", {
            "goal": "choose appointment software",
            "required_capabilities": [],
            "required_integrations": ["calendar"],
            "preferred_capabilities": [], "excluded_vendors": [],
            "non_goals": ["automatic purchase"],
            "budget_minor": 150000, "currency": "KES",
            "billing_period": "month", "consent_ref": "consent-001",
            "consent_status": "active",
            "consent_expires_at": time.time() + 3600,
        }, idempotency_key="case-001")
    result = service.compare(
        opened["case_id"], venture_id, idempotency_key="compare-001")
    service.review(result["result_id"], opened["case_id"], venture_id,
                   decision="approve", notes="abstention correctly preserves gate")
    return op, service, venture_id, opened["case_id"], result["result_id"]


def test_screen_preserves_correction_consent_and_authority_boundary():
    op, service, venture_id, case_id, result_id = _fixture()
    screen = build_selection_screen(service, case_id, venture_id, result_id)
    assert screen["decision"] == "abstain_no_eligible_product"
    assert screen["consent"]["current"] is True
    assert screen["corrections"][0]["claim_id"] == "claim-new"
    assert screen["corrections"][0]["supersedes"] == "claim-old"
    assert screen["acceptance"]["decision"] == "approve"
    assert screen["purchase_authorized"] is False
    assert screen["purchase_or_provisioning_executed"] is False
    assert screen["event_chain_valid"] is True
    op.db.close()


def test_cockpit_lists_and_renders_selection_case(monkeypatch):
    # This Windows test environment denies traversal of newly-created temp
    # directories, so use one temporary file in the existing tests directory.
    handle = tempfile.NamedTemporaryFile(
        prefix=".selection-screen-", suffix=".sqlite", dir="tests",
        delete=False)
    db_path = handle.name
    handle.close()
    try:
        private = "tests"
        marketplace = os.path.join("tests", ".absent-marketplace")
        op, _, venture_id, case_id, _ = _fixture(db_path)
        op.db.close()
        # Authentication has dedicated cockpit coverage. Keep this test focused
        # on the read-only selection listing, rendering and ownership boundary.
        monkeypatch.setattr(
            "cockpit.app._session",
            lambda request, settings: {"u": "operator", "csrf": "test"})
        app = create_app(CockpitSettings(
            private_dir=private, kernel_db=db_path,
            marketplace_dir=marketplace))
        client = TestClient(app)
        route = f"/software-selection/{venture_id}/{case_id}"
        listing = client.get("/marketplace")
        assert listing.status_code == 200
        assert case_id in listing.text and "customer-001" in listing.text
        rendered = client.get(route)
        assert rendered.status_code == 200
        assert "choose appointment software" in rendered.text
        assert "claim-new" in rendered.text and "corrects claim-old" in rendered.text
        assert "purchase authority" in rendered.text and ">none<" in rendered.text
        assert "abstain_no_eligible_product" in rendered.text
        assert client.post(route).status_code == 405
        assert client.get(
            f"/software-selection/{venture_id + 1}/{case_id}").status_code == 404
    finally:
        try:
            os.unlink(db_path)
        except FileNotFoundError:
            pass


def test_normal_operator_commands_show_replay_and_list_cases():
    handle = tempfile.NamedTemporaryFile(
        prefix=".selection-cli-", suffix=".sqlite", dir="tests",
        delete=False)
    db_path = handle.name
    handle.close()
    try:
        op, _, venture_id, case_id, result_id = _fixture(db_path)
        op.db.close()
        parser = cli_parser()
        common = ["--db", db_path, "--venture", str(venture_id)]
        replay = cli_run(parser.parse_args(
            ["replay", *common, "--case", case_id, "--result", result_id]))
        assert replay["current"] is True
        assert replay["purchase_authorized"] is False
        listing = cli_run(parser.parse_args(["list-cases", *common]))
        assert [row["case_id"] for row in listing] == [case_id]
        rendered = cli_run(parser.parse_args(
            ["show", *common, "--case", case_id, "--result", result_id]))
        assert "Purchase authority: **none**" in rendered
        assert "claim-new" in rendered and "corrects claim-old" in rendered
    finally:
        try:
            os.unlink(db_path)
        except FileNotFoundError:
            pass
