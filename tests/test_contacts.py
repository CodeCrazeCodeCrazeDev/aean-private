"""contacts-v1: basis-required adds, operator attestation for warm,
suppression always wins, aliases hide PII, CSV import."""
import csv
import os

import pytest

from ops.contacts import ContactBook, mask_email, sha256_email


@pytest.fixture
def book(tmp_path):
    b = ContactBook(str(tmp_path / "contacts.sqlite"))
    yield b
    b.close()


def test_add_requires_valid_email_and_basis(book):
    with pytest.raises(ValueError):
        book.add("v", "not-an-email", "warm_operator",
                 operator_assertion=True)
    with pytest.raises(ValueError):
        book.add("v", "a@b.com", "met_at_a_party_once",
                 operator_assertion=True)


def test_warm_needs_operator_assertion(book):
    with pytest.raises(ValueError):
        book.add("v", "pal@x.com", "warm_operator")
    r = book.add("v", "pal@x.com", "warm_operator",
                 operator_assertion=True)
    assert r["alias"].startswith("contact-")
    assert r["email_sha"] == sha256_email("pal@x.com")


def test_public_invite_needs_proof(book):
    with pytest.raises(ValueError):
        book.add("v", "open@y.com", "public_invite")
    r = book.add("v", "open@y.com", "public_invite",
                 proof_ref="https://example.com/contact")
    assert r["basis"] == "public_invite"


def test_email_normalized_and_deduped(book):
    book.add("v", "PAL@x.com", "warm_operator",
             operator_assertion=True)
    with pytest.raises(ValueError):
        book.add("v", "pal@x.com", "inbound_optin")


def test_suppression_wins_everywhere(book):
    book.add("v", "a@b.com", "inbound_optin")
    book.suppress("a@b.com", "opt_out")
    assert book.eligibility("a@b.com")["ok"] is False
    with pytest.raises(PermissionError):
        book.add("v", "a@b.com", "inbound_optin")


def test_suppress_by_hash_only(book):
    book.add("v", "h@x.com", "inbound_optin")
    sha = sha256_email("h@x.com")
    book.suppress(sha, "do_not_contact")
    assert book.is_suppressed("h@x.com")


def test_eligibility(book):
    book.add("v", "ok@x.com", "inbound_optin")
    e = book.eligibility("ok@x.com")
    assert e["ok"] and e["basis"] == "inbound_optin"
    assert "@" not in e["email_sha"]
    assert book.eligibility("ghost@x.com")["ok"] is False


def test_list_masks_pii(book):
    book.add("v", "visible@example.com", "inbound_optin",
             name="Real Name")
    rows = book.list("v")
    assert rows[0]["email"].startswith("v***@e***")
    assert "visible@example.com" not in rows[0]["email"]
    rows = book.list("v", unmask=True)
    assert rows[0]["email"] == "visible@example.com"


def test_resolve_email_only_for_executor(book):
    r = book.add("v", "send@x.com", "inbound_optin")
    assert book.resolve_email(r["alias"]) == "send@x.com"
    assert book.resolve_email("contact-999") is None


def test_import_csv(book, tmp_path):
    p = tmp_path / "list.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["email", "name", "basis",
                                          "note"])
        w.writeheader()
        w.writerow({"email": "one@x.com", "name": "One",
                    "basis": "warm_operator", "note": "met 2024"})
        w.writerow({"email": "two@x.com", "basis": "warm_operator"})
        w.writerow({"email": "bad", "basis": "warm_operator"})
        w.writerow({"email": "one@x.com", "basis": "warm_operator"})
    out = book.import_csv(str(p), "v", operator_assertion=True)
    assert out["added"] == 2 and len(out["skipped"]) == 2
    # warm without assertion refuses everything
    out = book.import_csv(str(p), "v")
    assert out["added"] == 0


def test_import_csv_malformed_file_bounded(book, tmp_path):
    p = tmp_path / "huge.csv"
    p.write_text("email,name\nhuge@x.com," + "x" * 200_000 + "\n")
    with pytest.raises(ValueError, match="malformed csv"):
        book.import_csv(str(p), "v", operator_assertion=True)
    bad = tmp_path / "bad.csv"
    bad.write_bytes(b"email,name\n\xff\xfex@x.com,y\n")
    with pytest.raises(ValueError, match="malformed csv"):
        book.import_csv(str(bad), "v", operator_assertion=True)
