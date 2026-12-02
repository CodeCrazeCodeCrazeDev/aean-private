"""copylint + send_guard + email_smtp (dry-run): payloads hash-bind
the exact approved body; suppression, caps and lint block at compose;
the executor path resolves alias->address only at send time."""
import os
import time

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


def test_compose_mailbox_self_test_is_auto_and_not_opt_out(book, tmp_path):
    p = send_guard.compose(book, "contact-001", "mailbox-self-test-v1",
                           "peterson", private_dir=str(tmp_path))
    assert p["template_version"] == 1
    assert p["auto_submitted"] == "auto-generated"
    assert "not customer outreach" in p["body"]
    assert "STOP" not in p["body"]

    out = send_email(p, {"contact_book": book,
                         "private_dir": str(tmp_path)})
    assert out["status"] == "completed" and out["dry_run"]
    text = open(out["eml"], encoding="utf-8").read()
    assert "Auto-Submitted: auto-generated" in text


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


def test_daily_cap_does_not_block_future_approval_composition(book, tmp_path):
    """Queueing a hash-bound approval for later is not a send. Execution
    is the boundary that must enforce the daily cap."""
    for _ in range(send_guard.MAX_DAILY_SENDS):
        send_guard.note_send(str(tmp_path))
    assert not send_guard.cap_status(str(tmp_path))["under_cap"]
    payload = send_guard.compose(book, "contact-001", "warm-research-v1",
                                 "peterson", private_dir=str(tmp_path))
    assert payload["to_alias"] == "contact-001"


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


def test_compose_bounds_template_vars(book, tmp_path):
    # vars colliding with reserved fields fail as ValueError, not TypeError
    with pytest.raises(ValueError, match="override"):
        send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", vars={"sender": "mallory"},
                           private_dir=str(tmp_path))
    with pytest.raises(ValueError, match="identifier"):
        send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", vars={1: "x"},
                           private_dir=str(tmp_path))
    # harmless extra vars are still accepted
    p = send_guard.compose(book, "contact-001", "warm-research-v1",
                           "peterson", vars={"extra": "x"},
                           private_dir=str(tmp_path))
    assert p["to_alias"] == "contact-001"


def test_compose_whitespace_name_does_not_crash(book, tmp_path):
    book.add("v", "blank@x.com", "warm_operator", name="   ",
             operator_assertion=True)
    row = book._resolve("contact-002")
    assert row["name"] is None  # whitespace-only normalized at ingest
    p = send_guard.compose(book, "contact-002", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))
    assert p["body"].startswith("Hi,")
    # legacy rows written before normalization still cannot crash compose
    book.db.execute("UPDATE contacts SET name='   ' WHERE alias=?",
                    ("contact-002",))
    book.db.commit()
    p = send_guard.compose(book, "contact-002", "warm-research-v1",
                           "peterson", private_dir=str(tmp_path))
    assert p["body"].startswith("Hi,")
