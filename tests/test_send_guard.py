"""copylint + send_guard + email_smtp (dry-run): payloads hash-bind
the exact approved body; suppression, caps and lint block at compose;
the executor path resolves alias->address only at send time."""
import os
import time
from unittest.mock import patch

import pytest

from ops import copylint
from ops.contacts import ContactBook
from ops.providers import send_guard
from ops.providers.email_smtp import send_email, smtp_config_from_env


@pytest.fixture
def book(tmp_path):
    b = ContactBook(str(tmp_path / "contacts.sqlite"))
    b.add("v", "friend@x.com", "warm_operator",
          name="Amal Recip", operator_assertion=True)
    yield b
    b.close()


def test_copylint_banned_and_metrics():
    assert copylint.lint("we will 10x your revenue, guaranteed")
    assert copylint.lint("act now, only a few spots left")
    assert copylint.lint("our AI fully autonomous runs your company")
    assert copylint.lint("we have 42 customers")
    # cited stat is allowed when a source marker exists
    assert not copylint.lint(
        "In a sample of 101 startups, 42% cited no market need — "
        "source: Startup company, Wikipedia")
    assert copylint.lint(
        '"This changed everything" — a happy user, testimonials')


def test_compose_happy_path(book, tmp_path):
    p = send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))
    assert p["to_alias"] == "contact-001" and p["subject"]
    assert "STOP" in p["body"] and "peterson" in p["body"]
    assert "Amal" in p["body"]               # first-name greeting
    assert p["template_version"] == 1
    # the payload carries no raw address — hash-bound to alias
    assert "friend@x.com" not in str(p)


def test_compose_warm_research_v2_asks_for_conversation(book, tmp_path):
    p = send_guard.compose(book, "contact-001", "warm-research-v2",
                           "peterson", private_dir=str(tmp_path))
    assert p["template_version"] == 2
    assert "20-minute conversation" in p["body"]
    assert "where did that process break down" in p["body"]
    assert "STOP" in p["body"]


def test_compose_rejects_suppressed(book, tmp_path):
    book.suppress("friend@x.com", "opt_out")
    with pytest.raises(PermissionError):
        send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))


def test_compose_rejects_unknown_template_and_contact(book, tmp_path):
    with pytest.raises(ValueError):
        send_guard.compose(book, "contact-001", "nope-v9",
                           "peterson", private_dir=str(tmp_path))
    with pytest.raises(PermissionError):
        send_guard.compose(book, "contact-999", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))


def test_daily_cap_blocks(book, tmp_path):
    for _ in range(send_guard.MAX_DAILY_SENDS):
        send_guard.note_send(str(tmp_path))
    assert not send_guard.cap_status(str(tmp_path))["under_cap"]
    with pytest.raises(PermissionError):
        send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))


def test_dry_run_writes_eml_not_sends(book, tmp_path):
    p = send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))
    out = send_email(p, {"contact_book": book,
                         "private_dir": str(tmp_path)})
    assert out["status"] == "completed" and out["dry_run"]
    text = open(out["eml"], encoding="utf-8").read()
    assert "To: friend@x.com" in text
    assert "List-Unsubscribe" in text
    assert "STOP" in text


def test_send_rechecks_eligibility(book, tmp_path):
    p = send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))
    book.suppress("friend@x.com", "opt_out")
    out = send_email(p, {"contact_book": book,
                         "private_dir": str(tmp_path)})
    assert out["status"] == "failed" and "suppressed" in out["reason"]


def test_smtp_env_absent_is_dry_run(monkeypatch):
    for k in ("AEAN_SMTP_HOST", "AEAN_SMTP_PORT", "AEAN_SMTP_USER",
              "AEAN_SMTP_PASS", "AEAN_FROM"):
        monkeypatch.delenv(k, raising=False)
    assert smtp_config_from_env() is None


@pytest.mark.parametrize("domain", ["example.com", "sub.example.org", "app.test"])
def test_reserved_recipient_can_preview_but_cannot_send(book, tmp_path, domain):
    address = f"owner@{domain}"
    book.add("v", address, "warm_operator", operator_assertion=True)
    payload = send_guard.compose(book, "contact-002", "warm-research-v1",
                                 "peterson", private_dir=str(tmp_path))
    ctx = {"contact_book": book, "private_dir": str(tmp_path)}
    with patch("ops.providers.email_smtp.smtplib.SMTP") as connect:
        preview = send_email(payload, ctx)
        assert preview["dry_run"]
        ctx["smtp"] = {"host": "smtp.local", "port": 587}
        result = send_email(payload, ctx)
        connect.assert_not_called()
    assert result["status"] == "failed"
    assert not result["sent"]
    assert "reserved test domain" in result["reason"]
    assert send_guard.cap_status(str(tmp_path))["sent_today"] == 0
