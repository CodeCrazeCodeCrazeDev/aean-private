"""go-live-preflight-v1: read-only readiness; go only when every
required input check passes; never authorizes anything."""
import json
import os
import sqlite3

import pytest

from aean.memory import VentureWorkspace
from ops.approvals import Approvals
from ops.kernel import Operator
from scripts.go_live_preflight import preflight, main


@pytest.fixture
def world(tmp_path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    site = tmp_path / "site"
    for d in (ventures, private, site):
        d.mkdir()
    ws = VentureWorkspace(str(ventures / "aean-beta.jsonl"),
                          "aean-beta", business_type="svc")
    ev = ws.add_evidence("ten owners answered", "survey-1",
                         "2026-01-01", "2026-01-01", basis="observed")
    prop = ws.draft_experiment(
        "callbacks cut no-shows", "reply_rate", 0.4, 10.0,
        "stop after 20 sends", ["do nothing"], [ev["id"]],
        what_would_change="reply_rate below 0.05",
        failure_modes=["list too small"],
        permissions_needed=["email_send"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=10.0)
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    appr = Approvals(op)
    appr.request(op.create_venture("aean-beta"), "email_send",
                 {"to_alias": "contact-001", "subject": "s",
                  "body": "b"}, requested_by="system")
    op.db.close()
    c = sqlite3.connect(str(private / "contacts.sqlite"))
    c.execute("CREATE TABLE contacts("
              "id INTEGER PRIMARY KEY, venture TEXT, alias TEXT,"
              " email TEXT, email_sha TEXT, basis TEXT,"
              " name TEXT, proof_ref TEXT, notes TEXT,"
              " created_at REAL)")
    c.execute("CREATE TABLE suppressions("
              "id INTEGER PRIMARY KEY, email_sha TEXT, reason TEXT,"
              " detail TEXT, created_at REAL)")
    c.execute("INSERT INTO contacts VALUES(1,'aean-beta','contact-001',"
              "'a@b.c','sha','warm_operator',NULL,NULL,NULL,0.0)")
    c.commit()
    c.close()
    # minimal clean site
    (site / "manifest.json").write_text("{}")
    for n in ("index.html", "thanks.html", "privacy.html"):
        (site / n).write_text("<html><body>hello</body></html>")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".env").write_text(
        "\n".join(k + "=x" for k in (
            "AEAN_SMTP_HOST", "AEAN_SMTP_PORT", "AEAN_SMTP_USER",
            "AEAN_SMTP_PASS", "AEAN_FROM", "AEAN_IMAP_HOST",
            "AEAN_IMAP_PORT", "AEAN_IMAP_USER", "AEAN_IMAP_PASS",
            "AEAN_IMAP_MAILBOX", "NETLIFY_AUTH_TOKEN",
            "NETLIFY_SITE_ID")) + "\n")
    return {"ventures": str(ventures), "private": str(private),
            "kernel": kdb, "repo": str(repo), "site": str(site)}


def _pf(world):
    return preflight(world["ventures"], world["private"],
                     world["kernel"], world["repo"], world["site"])


def test_go_when_all_inputs_present(world):
    doc = _pf(world)
    assert doc["go"] is True, doc["reasons"]
    assert doc["mutates"] is False and doc["authorizes"] is False


def test_no_go_lists_reasons(world):
    os.remove(os.path.join(world["repo"], ".env"))
    doc = _pf(world)
    assert doc["go"] is False
    assert any("env_credentials" in r for r in doc["reasons"])


def test_paused_flag_blocks(world):
    open(os.path.join(world["private"], "PAUSED"), "w").close()
    doc = _pf(world)
    assert doc["go"] is False
    assert any("not_paused" in r for r in doc["reasons"])


def test_missing_manifest_blocks(world):
    os.remove(os.path.join(world["site"], "manifest.json"))
    doc = _pf(world)
    assert doc["go"] is False
    assert any("landing_manifest" in r for r in doc["reasons"])


def test_cli(world, capsys):
    rc = main(["--ventures-dir", world["ventures"],
               "--private-dir", world["private"],
               "--kernel-db", world["kernel"],
               "--repo-root", world["repo"],
               "--site-dir", world["site"]])
    assert rc == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["protocol_id"] == "go-live-preflight-v1"
    assert doc["go"] is True
