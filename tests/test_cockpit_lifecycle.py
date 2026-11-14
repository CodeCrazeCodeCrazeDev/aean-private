"""Cockpit lifecycle views — read-only venture-lifecycle-v1 pages."""

import os

import pytest
from fastapi.testclient import TestClient

from aean.memory import VentureWorkspace
from cockpit.app import CockpitSettings, create_app


@pytest.fixture
def env(tmp_path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    ventures.mkdir()
    ws = VentureWorkspace(str(ventures / "v-test.jsonl"), "v-test",
                          business_type="svc")
    ev = ws.add_evidence("ten owners answered", "survey-1",
                         "2026-01-01", "2026-01-01", basis="observed")
    prop = ws.draft_experiment(
        "callbacks cut no-shows", "reply_rate", 0.4, 10.0,
        "stop after 20 sends", ["do nothing"],
        [ev["id"]], what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=10.0)
    return {"ventures": str(ventures), "private": str(private)}


@pytest.fixture
def client(env):
    app = create_app(CockpitSettings(
        ventures_dir=env["ventures"], private_dir=env["private"],
        kernel_db=os.path.join(env["ventures"], "absent-kernel.sqlite")))
    return TestClient(app)


def _login(client, passphrase="correct horse"):
    return client.post("/login",
                       data={"passphrase": passphrase,
                             "passphrase2": passphrase})


def test_lifecycle_routes_require_login(client):
    for path in ("/lifecycle", "/v/v-test/lifecycle"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/login"


def test_lifecycle_index_and_detail_render(client):
    _login(client)
    r = client.get("/lifecycle")
    assert r.status_code == 200
    assert "v-test" in r.text
    assert "discover" in r.text and "manage" in r.text
    assert "exit gates are never verified" in r.text

    r = client.get("/v/v-test/lifecycle")
    assert r.status_code == 200
    assert "v-test" in r.text
    assert "records_present" in r.text or "no_records" in r.text
    assert "exit gates are never verified" in r.text


def test_lifecycle_detail_unknown_venture_404(client):
    _login(client)
    r = client.get("/v/nope/lifecycle")
    assert r.status_code == 404
