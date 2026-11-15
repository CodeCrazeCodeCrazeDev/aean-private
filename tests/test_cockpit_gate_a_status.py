"""Cockpit /gate-a/status — read-only readiness matrix view."""

import os

import pytest
from fastapi.testclient import TestClient

from cockpit.app import CockpitSettings, create_app


@pytest.fixture
def client(tmp_path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    ventures.mkdir()
    app = create_app(CockpitSettings(
        ventures_dir=str(ventures), private_dir=str(private),
        kernel_db=os.path.join(str(ventures), "absent-kernel.sqlite")))
    return TestClient(app)


def _login(client, passphrase="correct horse"):
    return client.post("/login",
                       data={"passphrase": passphrase,
                             "passphrase2": passphrase})


def test_gate_a_status_requires_login(client):
    r = client.get("/gate-a/status", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_gate_a_status_renders_matrix(client):
    _login(client)
    r = client.get("/gate-a/status")
    assert r.status_code == 200
    assert "gate_a_passed" in r.text
    assert "control" in r.text
    # the matrix must show the real current state — blocked controls
    assert "blocked" in r.text
    # read-only honesty text
    assert "authorizes nothing" in r.text
