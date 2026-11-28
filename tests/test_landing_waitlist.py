"""landing-v1 + netlify-api-v1 (dry-run) + waitlist-v1: deterministic
build, hash-bound deploy, consent gate, dedup, honeypot, grant check."""
import hashlib
import json
import os

import pytest

from aean.memory import VentureWorkspace
from ops import landing, waitlist
from ops.contacts import ContactBook
from ops.kernel import Operator
from ops.providers import netlify_api

POSITIONING = """# draft

## Product (one line)

AEAN is an operator-controlled AI co-founder for solo founders.

## Who it is for

- Solo online founders doing validation alone.

## The honest pitch (what we may claim)

- You stay in control: every external action is a discrete approval.
- Evidence, not vibes: every claim carries a source and a date.

## Call to action (landing page)

Join the design-partner waitlist. At most one follow-up email.
"""


@pytest.fixture
def env(tmp_path):
    pos = tmp_path / "pos.md"
    pos.write_text(POSITIONING, encoding="utf-8")
    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), "v",
                          business_type="svc")
    return {"pos": str(pos), "book": book, "ws": ws,
            "private": str(tmp_path / "private"),
            "out": str(tmp_path / "site"), "tmp": tmp_path}


def test_build_deterministic_and_linted(env):
    r1 = landing.build("v", env["pos"], env["out"], ["e1", "e2"])
    files = os.listdir(env["out"])
    assert sorted(files) == ["index.html", "manifest.json",
                             "privacy.html", "thanks.html"]
    # byte-identical rebuild
    r2 = landing.build("v", env["pos"], env["out"], ["e2", "e1"])
    assert r1["manifest"]["content_hash"] == \
        r2["manifest"]["content_hash"]
    assert r1["manifest"]["files"]["index.html"] == \
        r2["manifest"]["files"]["index.html"]
    idx = open(os.path.join(env["out"], "index.html"),
               encoding="utf-8").read()
    assert 'data-netlify="true"' in idx
    assert 'name="consent" required' in idx
    assert 'bot-field' in idx                       # honeypot
    assert "one follow-up email" in idx


def test_build_rejects_banned_copy(env):
    bad = env["tmp"] / "bad.md"
    bad.write_text(POSITIONING.replace(
        "Join the design-partner waitlist",
        "Act now — only a few spots left!"), encoding="utf-8")
    with pytest.raises(ValueError, match="copylint"):
        landing.build("v", str(bad), env["out"], [])


def test_deploy_dry_run_and_hash_binding(env, monkeypatch):
    monkeypatch.delenv("NETLIFY_AUTH_TOKEN", raising=False)
    landing.build("v", env["pos"], env["out"], [])
    payload = netlify_api.prepare_deploy_payload(env["out"], "site-1")
    out = netlify_api.deploy(payload, {"private_dir": env["private"]})
    assert out["dry_run"] is True and out["status"] == "completed"
    assert open(out["zip"], "rb").read()  # zip actually written
    # tamper with a page after approval -> deploy refuses
    with open(os.path.join(env["out"], "index.html"), "a",
              encoding="utf-8") as f:
        f.write("<!-- tampered -->")
    with pytest.raises(PermissionError, match="diverged"):
        netlify_api.deploy(payload, {"private_dir": env["private"]})


def test_deploy_refuses_wrong_manifest(env):
    landing.build("v", env["pos"], env["out"], [])
    payload = netlify_api.prepare_deploy_payload(env["out"], "site-1")
    payload["manifest_sha"] = "0" * 64
    with pytest.raises(PermissionError, match="manifest"):
        netlify_api.deploy(payload, {"private_dir": env["private"]})


def test_waitlist_ingest_dedup_honeypot_noconsent(env):
    ctx = {"contact_book": env["book"], "ws": env["ws"],
           "private_dir": env["private"], "venture": "v"}
    good = {"email": "a@b.com", "consent": "yes",
            "source_id": "netlify-form:1",
            "fields": {"building": "newsletter"}}
    r = waitlist.ingest(good, ctx)
    assert r["action"] == "ingested" and r["alias"] == "contact-001"
    ev = env["ws"].events[-1]
    assert "contact-001" in ev["claim"]
    assert "a@b.com" not in json.dumps(ev)           # no PII in ledger
    # dedup by email_sha and by source_id
    assert waitlist.ingest(good, ctx)["action"] == "duplicate"
    r2 = waitlist.ingest({"email": "a@b.com", "consent": "yes",
                          "source_id": "netlify-form:2"}, ctx)
    assert r2["action"] == "duplicate"
    # honeypot
    assert waitlist.ingest(
        {"email": "bot@x.com", "consent": "yes",
         "fields": {"bot-field": "spam"}, "source_id": "s3"},
        ctx)["action"] == "spam_dropped"
    # no consent -> quarantine, no contact, no evidence
    n_ev = len([e for e in env["ws"].events
                if e["kind"] == "evidence"])
    r3 = waitlist.ingest({"email": "n@x.com", "source_id": "s4"}, ctx)
    assert r3["action"] == "quarantined"
    assert len([e for e in env["ws"].events
                if e["kind"] == "evidence"]) == n_ev


def test_no_consent_quarantine_does_not_block_later_consent(env):
    """Absence of consent is not a refusal: a row quarantined for a
    missing/empty consent column must not permanently block the email —
    a later submission that does consent ingests normally."""
    ctx = {"contact_book": env["book"], "ws": env["ws"],
           "private_dir": env["private"], "venture": "v"}
    r1 = waitlist.ingest({"email": "later@x.com", "consent": "",
                          "source_id": "old-export:9"}, ctx)
    assert r1["action"] == "quarantined"
    # same submission id still dedupes — no re-quarantine spam
    assert waitlist.ingest(
        {"email": "later@x.com", "consent": "yes",
         "source_id": "old-export:9"}, ctx)["action"] == "duplicate"
    # a NEW submission that does consent must ingest
    r3 = waitlist.ingest({"email": "later@x.com", "consent": "yes",
                          "source_id": "form:42"}, ctx)
    assert r3["action"] == "ingested"
    ev = env["ws"].events[-1]
    assert ev["fields"]["waitlist_signup"]["value"] is True


def test_waitlist_csv_import(env):
    csv_path = env["tmp"] / "subs.csv"
    csv_path.write_text(
        "Number,Email,Name,Consent,Created At\n"
        "1,c@d.com,Cat,yes,2026-01-01\n"
        "2,d@e.com,Dan,,2026-01-02\n", encoding="utf-8")
    out = waitlist.import_csv(str(csv_path), {
        "contact_book": env["book"], "ws": env["ws"],
        "private_dir": env["private"], "venture": "v"})
    assert out["ingested"] == 1
    actions = {r["action"] for r in out["results"]}
    assert actions == {"ingested", "quarantined"}


def test_forms_pull_requires_grant(env):
    op = Operator(":memory:")
    vid = op.create_venture("v")
    ctx = {"contact_book": env["book"], "ws": env["ws"],
           "private_dir": env["private"], "venture": "v",
           "op": op, "vid": vid,
           "netlify": {"site_id": "s"}}
    with pytest.raises(Exception):
        waitlist.poll_netlify(ctx)
    # with a grant but no token -> empty, no crash
    op.grant(vid, "forms_pull", 1, "operator")
    assert waitlist.poll_netlify(ctx) == []
