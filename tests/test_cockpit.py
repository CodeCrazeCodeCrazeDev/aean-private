"""cockpit-v1: auth gates every page, bad ids are rejected, a tampered
ledger renders as BROKEN (not a crash), and the app performs no writes
beyond its own private session state."""
import json
import os

import pytest
from fastapi.testclient import TestClient

from aean.memory import VentureWorkspace
from cockpit import CockpitSettings, create_app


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
        "stop after 20 sends", ["do nothing", "hire staff"],
        [ev["id"]], what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=10.0)
    return {"ventures": str(ventures), "private": str(private)}


@pytest.fixture
def client(env):
    app = create_app(CockpitSettings(
        ventures_dir=env["ventures"], private_dir=env["private"]))
    return TestClient(app)


def _login(client, passphrase="correct horse"):
    return client.post("/login",
                       data={"passphrase": passphrase,
                             "passphrase2": passphrase})


def test_everything_requires_login(client):
    for path in ("/", "/v/v-test", "/v/v-test/decisions",
                 "/v/v-test/audit"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/login"


def test_first_run_setup_then_login(client):
    r = client.get("/login")
    assert "First-run setup" in r.text
    # mismatched confirm rejected
    r = client.post("/login", data={"passphrase": "correct horse",
                                    "passphrase2": "different"})
    assert r.status_code == 400
    r = _login(client)
    assert r.status_code == 200  # followed redirect to /
    # now setup is gone; wrong passphrase rejected
    r = client.post("/login", data={"passphrase": "wrong"},
                    follow_redirects=False)
    assert r.status_code == 403


def test_passphrase_stored_hashed(client, env):
    _login(client)
    state = json.load(open(os.path.join(
        env["private"], "console.json"), encoding="utf-8"))
    assert "passphrase_pbkdf2" in state
    assert "correct horse" not in json.dumps(state)
    assert state["session_secret"]


def test_venture_pages_render(client):
    _login(client)
    r = client.get("/")
    assert "v-test" in r.text and "verified" in r.text
    r = client.get("/v/v-test")
    assert "ten owners answered" in r.text and "observed" in r.text
    r = client.get("/v/v-test/decisions")
    assert "callbacks cut no-shows" in r.text
    assert "approved_pending" in r.text or "approved pending" in r.text
    r = client.get("/v/v-test/audit")
    assert "genesis" in r.text or "verified" in r.text


def test_bad_and_unknown_ids_rejected(client):
    _login(client)
    assert client.get("/v/..%2Fetc").status_code in (400, 404, 422)
    assert client.get("/v/nope").status_code == 404
    assert client.get("/v/A BAD ID!").status_code in (400, 404, 422)


def test_tampered_ledger_renders_broken(client, env):
    _login(client)
    p = os.path.join(env["ventures"], "v-test.jsonl")
    evs = [json.loads(l) for l in open(p, encoding="utf-8")]
    evs[1]["claim"] = "edited after the fact"
    with open(p, "w", encoding="utf-8") as f:
        for e in evs:
            f.write(json.dumps(e, sort_keys=True) + "\n")
    r = client.get("/v/v-test/audit")
    assert "CHAIN BROKEN" in r.text
    r = client.get("/")
    assert "BROKEN" in r.text


def test_no_mutation_routes(client):
    _login(client)
    # GET-only surface: arbitrary POSTs are 405 (only login/logout exist)
    for path in ("/", "/v/v-test", "/v/v-test/audit"):
        assert client.post(path).status_code == 405
