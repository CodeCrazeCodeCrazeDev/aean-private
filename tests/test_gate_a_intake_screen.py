"""Authenticated, browser-local coverage for the Gate-A intake screen."""

from html import unescape
import json
from pathlib import Path
import re

from fastapi.testclient import TestClient

from cockpit import CockpitSettings, create_app


ROOT = Path(__file__).resolve().parents[1]


def cockpit(tmp_path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    ventures.mkdir()
    app = create_app(CockpitSettings(
        ventures_dir=str(ventures), private_dir=str(private),
        kernel_db=str(tmp_path / "absent.sqlite")))
    return TestClient(app), private


def login(client):
    response = client.post("/login", data={
        "passphrase": "correct horse",
        "passphrase2": "correct horse",
    })
    assert response.status_code == 200


def config_from(response):
    match = re.search(
        r'<script id="gate-a-config" type="application/json">(.*?)</script>',
        response.text, re.S)
    assert match
    return json.loads(unescape(match.group(1)))


def test_gate_a_screen_requires_auth_and_sets_strict_browser_policy(tmp_path):
    client, _ = cockpit(tmp_path)
    denied = client.get("/gate-a/intake", follow_redirects=False)
    assert denied.status_code == 303
    assert denied.headers["location"] == "/login"
    login(client)
    response = client.get("/gate-a/intake")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    policy = response.headers["content-security-policy"]
    assert "connect-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "Gate-A operator facts" in response.text


def test_screen_embeds_exact_blank_non_authorizing_contract(tmp_path):
    client, _ = cockpit(tmp_path)
    login(client)
    config = config_from(client.get("/gate-a/intake"))
    assert len(config["fields"]) == 46
    assert len(config["contract"]["answers"]) == 46
    assert all(value is None for value in config["contract"]["answers"].values())
    assert [field["key"] for field in config["fields"]] == list(
        config["contract"]["answers"])
    for field in ("professional_review_completed", "owner_consent_recorded",
                  "gate_a_passed", "recruitment_authorized",
                  "pilot_execution_authorized", "external_actions_authorized",
                  "payment_authorized", "legal_clearance"):
        assert config["contract"][field] is False


def test_screen_get_does_not_mutate_private_state_and_has_no_post(tmp_path):
    client, private = cockpit(tmp_path)
    login(client)
    before = {path.name: path.read_bytes() for path in private.iterdir()}
    assert client.get("/gate-a/intake").status_code == 200
    after = {path.name: path.read_bytes() for path in private.iterdir()}
    assert after == before
    assert client.post("/gate-a/intake").status_code == 405


def test_client_code_has_local_import_export_but_no_network_or_storage():
    script = (ROOT / "cockpit/static/gate_a_intake.js").read_text(
        encoding="utf-8")
    for forbidden in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon",
                      "localStorage", "sessionStorage", "document.cookie"):
        assert forbidden not in script
    for required in ("File", "Blob", "createObjectURL", "download",
                     "professional_review_completed", "gate_a_passed",
                     "processors_or_external_services",
                     "processorsConfirmedNone"):
        assert required in script


def test_cockpit_default_port_is_documented_consistently():
    from scripts.serve_cockpit import DEFAULT_HOST, DEFAULT_PORT
    assert DEFAULT_HOST == "127.0.0.1"
    assert DEFAULT_PORT == 8765
    for relative in ("docs/OPERATOR_RUNBOOK.md",
                     "docs/dataroom/demo-script.md",
                     "docs/60_GATE_A_OPERATOR_INTAKE_V1.md",
                     "scripts/build_dataroom.py"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert "8787" not in text
        assert "8765" in text
