"""Contact book with consent basis + suppression (contacts-v1).

PII lives HERE — ``data/private/contacts.sqlite`` (gitignored), never
in venture ledgers or committed files. Ledger/kernels reference
contacts by alias (``contact-07``) and ``sha256(email)`` only.

Basis vocabulary:
  inbound_optin   - the person submitted a consent-flagged form
  warm_operator   - the operator asserts a prior relationship; requires
                    operator_assertion=True (the attest, not a form)
  public_invite   - the address was publicly offered for contact
                    (e.g. "email me about X"); requires proof_ref URL

Suppression wins over every basis: a suppressed address is never
eligible, and the hash is retained so the address stays blocked even
if the row is re-added.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import time

BASES = {"inbound_optin", "warm_operator", "public_invite"}
SUPPRESSION_REASONS = {"opt_out", "bounce", "do_not_contact",
                       "operator_removed"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts(
  id INTEGER PRIMARY KEY,
  venture TEXT NOT NULL,
  alias TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL,
  email_sha TEXT NOT NULL,
  name TEXT,
  basis TEXT NOT NULL,
  proof_ref TEXT,
  operator_assertion INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  created_at REAL NOT NULL,
  UNIQUE(venture, email));
CREATE TABLE IF NOT EXISTS suppressions(
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL,
  email_sha TEXT NOT NULL,
  reason TEXT NOT NULL,
  detail TEXT,
  created_at REAL NOT NULL,
  UNIQUE(email_sha));
"""


def sha256_email(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def mask_email(email: str) -> str:
    """j***@d***.com — enough for the operator to recognise, not to leak."""
    try:
        local, domain = email.split("@", 1)
        d = domain.split(".")
        dom = d[0][:1] + "***" + ("." + ".".join(d[1:]) if len(d) > 1
                                 else "")
        return local[:1] + "***@" + dom
    except Exception:
        return "***"


class ContactBook:
    def __init__(self, path: str = "data/private/contacts.sqlite"):
        os.makedirs(os.path.dirname(os.path.abspath(path)),
                    exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.executescript(SCHEMA)
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def _next_alias(self) -> str:
        n = self.db.execute(
            "SELECT COUNT(*) FROM contacts").fetchone()[0]
        return f"contact-{n + 1:03d}"

    def add(self, venture: str, email: str, basis: str,
            name: str | None = None, alias: str | None = None,
            proof_ref: str | None = None,
            operator_assertion: bool = False,
            notes: str | None = None) -> dict:
        email = (email or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise ValueError(f"invalid email: {email!r}")
        if basis not in BASES:
            raise ValueError(f"basis must be one of {sorted(BASES)}")
        if basis == "warm_operator" and not operator_assertion:
            raise ValueError(
                "warm_operator basis needs operator_assertion=True — "
                "the operator attests to the relationship")
        if basis == "public_invite" and not proof_ref:
            raise ValueError("public_invite basis needs a proof_ref URL")
        if name is not None:
            name = (name.strip() or None) if isinstance(name, str) \
                else None
        if self.is_suppressed(email):
            raise PermissionError(
                "address is suppressed — suppression wins; remove the "
                "suppression row deliberately if this was a mistake")
        alias = alias or self._next_alias()
        try:
            cur = self.db.execute(
                "INSERT INTO contacts(venture,alias,email,email_sha,"
                "name,basis,proof_ref,operator_assertion,notes,"
                "created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (venture, alias, email, sha256_email(email), name,
                 basis, proof_ref, int(operator_assertion), notes,
                 time.time()))
            self.db.commit()
        except sqlite3.IntegrityError as e:
            raise ValueError(f"duplicate alias or email: {e}")
        return {"id": cur.lastrowid, "alias": alias,
                "email_sha": sha256_email(email), "basis": basis}

    def suppress(self, email_or_sha: str, reason: str,
                 detail: str | None = None) -> dict:
        if reason not in SUPPRESSION_REASONS:
            raise ValueError(
                f"reason must be one of {sorted(SUPPRESSION_REASONS)}")
        email = email_or_sha.strip().lower()
        sha = (email_or_sha if re.fullmatch(r"[0-9a-f]{64}", email_or_sha)
               else sha256_email(email))
        row = self.db.execute(
            "SELECT email FROM contacts WHERE email_sha=?", (sha,)
        ).fetchone()
        real_email = row["email"] if row else (
            email if EMAIL_RE.match(email) else f"hash:{sha[:12]}")
        self.db.execute(
            "INSERT OR IGNORE INTO suppressions(email,email_sha,"
            "reason,detail,created_at) VALUES(?,?,?,?,?)",
            (real_email, sha, reason, detail, time.time()))
        self.db.commit()
        return {"suppressed": sha, "reason": reason}

    def is_suppressed(self, email: str) -> bool:
        return bool(self.db.execute(
            "SELECT 1 FROM suppressions WHERE email_sha=?",
            (sha256_email(email),)).fetchone())

    def _resolve(self, alias_or_email: str):
        key = alias_or_email.strip().lower()
        row = self.db.execute(
            "SELECT * FROM contacts WHERE alias=? OR email=?",
            (alias_or_email, key)).fetchone()
        if row is None and EMAIL_RE.match(key):
            row = self.db.execute(
                "SELECT * FROM contacts WHERE email_sha=?",
                (sha256_email(key),)).fetchone()
        return row

    def eligibility(self, alias_or_email: str) -> dict:
        row = self._resolve(alias_or_email)
        if row is None:
            return {"ok": False, "reason": "unknown contact"}
        if self.is_suppressed(row["email"]):
            return {"ok": False, "reason": "suppressed",
                    "alias": row["alias"]}
        return {"ok": True, "alias": row["alias"], "basis": row["basis"],
                "email_sha": row["email_sha"]}

    def resolve_email(self, alias: str) -> str | None:
        """The send adapter calls this at execute time — the ONLY place
        an alias becomes an address, inside the approved action."""
        row = self.db.execute(
            "SELECT email FROM contacts WHERE alias=?", (alias,)
        ).fetchone()
        return row["email"] if row else None

    def list(self, venture: str | None = None,
             unmask: bool = False) -> list[dict]:
        q = ("SELECT c.*, (SELECT reason FROM suppressions s "
             "WHERE s.email_sha=c.email_sha) AS suppressed "
             "FROM contacts c")
        args: tuple = ()
        if venture:
            q += " WHERE c.venture=?"
            args = (venture,)
        out = []
        for r in self.db.execute(q + " ORDER BY c.id", args):
            d = dict(r)
            d["email"] = d["email"] if unmask else mask_email(d["email"])
            out.append(d)
        return out

    def import_csv(self, path: str, venture: str,
                   operator_assertion: bool = False) -> dict:
        """CSV columns: email,name?,basis,note?,proof_ref?
        basis defaults to warm_operator — meaning the file itself is
        the operator's relationship attestation, so the caller must
        pass operator_assertion=True."""
        import csv
        aliases = {"warm": "warm_operator", "optin": "inbound_optin",
                   "invite": "public_invite"}
        added, skipped = 0, []
        with open(path, encoding="utf-8-sig", newline="") as f:
            i = 1
            try:
                for i, row in enumerate(csv.DictReader(f), start=2):
                    email = (row.get("email") or "").strip()
                    basis = aliases.get(
                        (row.get("basis") or "warm").strip().lower(),
                        (row.get("basis") or "warm_operator").strip())
                    try:
                        self.add(venture, email, basis,
                                 name=row.get("name") or None,
                                 proof_ref=row.get("proof_ref") or None,
                                 operator_assertion=operator_assertion,
                                 notes=row.get("note") or None)
                        added += 1
                    except (ValueError, PermissionError) as e:
                        skipped.append({"line": i,
                                        "email": mask_email(email),
                                        "error": str(e)})
            except (csv.Error, UnicodeDecodeError) as e:
                raise ValueError(f"malformed csv near line {i}: {e}")
        return {"added": added, "skipped": skipped}
