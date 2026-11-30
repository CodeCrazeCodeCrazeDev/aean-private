"""cockpit /program — read-only program status view."""
import pytest
from fastapi.testclient import TestClient

from cockpit import CockpitSettings, create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(CockpitSettings(
        ventures_dir=str(tmp_path / "ventures"),
        private_dir=str(tmp_path / "private"),
        kernel_db=str(tmp_path / "kernel.sqlite")))
    (tmp_path / "ventures").mkdir()
    (tmp_path / "private").mkdir()
    return TestClient(app)


def _login(c):
    c.post("/login", data={"passphrase": "correct horse",
                           "passphrase2": "correct horse"})


def test_program_requires_login(client):
    r = client.get("/program", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_program_renders_blocked_state(client):
    _login(client)
    r = client.get("/program")
    assert r.status_code == 200
    assert "Gate B checklist" in r.text
    assert "blocked_on_operator" in r.text
    assert "env_credentials" in r.text
    assert "program-status-v1" in r.text
    assert "Real-world outcome gate" in r.text
    assert "Canonical ownership" in r.text


def test_program_is_get_only(client):
    _login(client)
    assert client.post("/program").status_code == 405
