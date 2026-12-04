"""brain-v1 + redact-v1 + verify-out-v1: scripted/local/remote
backends, refusal gates, PII never reaches the remote stub, llm_calls
logging, and output verification."""
import json
import os

import pytest

from ops.brain import BrainClient
from ops.contacts import ContactBook
from ops.kernel import Operator
from ops.redact import Redactor
from ops.verify_out import no_new_facts, verify


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    book.add("v", "person@realmail.com", "warm_operator",
             name="Pat Founder", operator_assertion=True)
    op = Operator(str(tmp_path / "k.sqlite"))
    prices = tmp_path / "prices.yaml"
    prices.write_text("gpt-4o-mini:\n  in_per_1k: 0.00015\n"
                      "  out_per_1k: 0.0006\n", encoding="utf-8")
    return {"book": book, "op": op, "tmp": tmp_path,
            "prices": str(prices), "monkeypatch": monkeypatch}


def test_redact_aliases_known_and_patterns(env):
    red = Redactor(env["book"])
    text = ("Email Pat Founder at person@realmail.com or "
            "call +1 (415) 555-0132; see https://x.com/a?token=secret")
    out, m = red.scrub(text)
    assert "person@realmail.com" not in out
    assert "Pat Founder" not in out
    assert "555-0132" not in out and "token=secret" not in out
    assert "<contact-001>" in out
    for tok in m:
        assert tok in out
    restored = Redactor.restore(out, m)
    assert "Pat Founder" in restored and "555-0132" in restored
    # aliases stay aliases — resolve_email is the ledger-safe path back
    assert "<contact-001>" in restored


def test_remote_refused_without_optin(env):
    env["monkeypatch"].delenv("AEAN_REMOTE_LLM", raising=False)
    brain = BrainClient(env["op"], env["book"])
    r = brain.complete("draft", "hi", backend="remote")
    assert r.status == "refused" and "REMOTE_LLM" in r.detail


def test_remote_refused_without_price(env, monkeypatch):
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    monkeypatch.setenv("AEAN_LLM_DATA_APPROVED", "1")
    monkeypatch.setenv("AEAN_LLM_ENDPOINT", "https://api.example.com")
    monkeypatch.setenv("AEAN_LLM_KEY", "k")
    monkeypatch.setenv("AEAN_LLM_MODEL", "unpriced-model")
    brain = BrainClient(env["op"], env["book"],
                        prices_path=env["prices"])
    r = brain.complete("draft", "hi", backend="remote")
    assert r.status == "refused" and "no price" in r.detail


def test_remote_sends_only_redacted_text(env, monkeypatch):
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    monkeypatch.setenv("AEAN_LLM_DATA_APPROVED", "1")
    monkeypatch.setenv("AEAN_LLM_ENDPOINT", "https://api.example.com")
    monkeypatch.setenv("AEAN_LLM_KEY", "k")
    monkeypatch.setenv("AEAN_LLM_MODEL", "gpt-4o-mini")
    captured = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}],
                    "usage": {"prompt_tokens": 10,
                              "completion_tokens": 5}}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"], captured["json"] = url, json
        return Resp()

    monkeypatch.setattr("ops.brain.httpx.post", fake_post)
    brain = BrainClient(env["op"], env["book"],
                        prices_path=env["prices"])
    r = brain.complete(
        "draft", "Write to Pat Founder <person@realmail.com> about "
        "+1 415 555 0132", backend="remote")
    assert r.status == "completed"
    sent = captured["json"]["messages"][0]["content"]
    assert "person@realmail.com" not in sent
    assert "Pat Founder" not in sent and "555 0132" not in sent
    assert r.redacted_n >= 2
    # cost logged + spend tracks
    assert r.cost_usd > 0
    assert brain.spend_this_month() > 0


def test_remote_budget_cap_blocks(env, monkeypatch):
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    monkeypatch.setenv("AEAN_LLM_DATA_APPROVED", "1")
    monkeypatch.setenv("AEAN_LLM_ENDPOINT", "https://api.example.com")
    monkeypatch.setenv("AEAN_LLM_KEY", "k")
    monkeypatch.setenv("AEAN_LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("AEAN_LLM_BUDGET_USD", "0.000001")
    brain = BrainClient(env["op"], env["book"],
                        prices_path=env["prices"])
    import time as _t
    env["op"].db.execute(
        "INSERT INTO llm_calls(purpose,backend,prompt_sha,redacted_n,"
        "cost_usd,status,created_at) VALUES('x','remote','s',0,1.0,"
        "'completed',?)", (_t.time(),))
    env["op"].db.commit()
    r = brain.complete("draft", "hi", backend="remote")
    assert r.status == "refused" and "budget" in r.detail


def test_scripted_backend_and_logging(env):
    brain = BrainClient(env["op"], env["book"],
                        scripts={"draft": "hello <contact-001>"})
    r = brain.complete("draft", "prompt text", backend="scripted")
    assert r.status == "completed" and r.text == "hello <contact-001>"
    rows = env["op"].db.execute(
        "SELECT * FROM llm_calls WHERE purpose='draft'").fetchall()
    assert len(rows) == 1 and rows[0]["backend"] == "scripted"
    assert rows[0]["prompt_sha"]


def test_local_refuses_when_ram_low(env, monkeypatch):
    class FakeVM:
        available = int(0.5e9)

    monkeypatch.setattr("psutil.virtual_memory", lambda: FakeVM())
    brain = BrainClient(env["op"], env["book"])
    r = brain.complete("draft", "hi", backend="local")
    assert r.status == "refused" and "RAM" in r.detail


ALLOWED = ("The survey of 42 founders found validation is the "
           "hardest part. See https://example.com/report for the "
           "full text.")


def test_verify_out_accepts_grounded_text():
    out = ("The survey of 42 founders found validation is the "
           "hardest part. Source: https://example.com/report")
    r = verify(out, ALLOWED)
    assert r["ok"], r["reasons"]


def test_verify_out_rejects_new_numbers_and_urls():
    r = no_new_facts("87 percent of founders agree — see "
                     "https://evil.example.org", ALLOWED)
    assert not r["ok"]
    assert any("87" in x for x in r["reasons"])
    assert any("evil.example.org" in x for x in r["reasons"])


def test_verify_out_number_and_url_substring_boundaries():
    """A fabricated number/url must not pass by hiding inside a larger
    real one — '42' in evidence does not license output '4' or a url
    that is a strict prefix of the evidence url."""
    allowed = ("In the study, 42000 founders were asked. "
               "See https://example.com/report-full")
    r = no_new_facts("In the study, 42000 founders were asked. "
                     "See https://example.com/report-full",
                     allowed)
    assert r["ok"], r["reasons"]
    r2 = no_new_facts("of the 420 founders asked, 42 agreed — "
                      "see https://example.com/report", allowed)
    assert not r2["ok"]
    assert "420" in r2["missing_numbers"]
    assert "https://example.com/report" in r2["missing_urls"]


def test_verify_out_rejects_banned_copy():
    r = verify("The survey of 42 founders found validation is the "
               "hardest part. Act now, only a few spots left!",
               ALLOWED)
    assert not r["ok"]
    assert any("copylint" in x for x in r["reasons"])
