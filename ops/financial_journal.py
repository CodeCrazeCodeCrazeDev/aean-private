"""Brain-independent double-entry journal and reconciliation prototype.

The module records accounting evidence in the Kernel database.  It never
moves money, calls a provider, infers that a payment occurred, or lets a model
grant financial authority.  Amounts are integer minor units and corrections
are new reversing entries; posted records are immutable by SQLite trigger.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sqlite3
import time
import uuid
from typing import Any, Mapping, Sequence

from .kernel import PermissionDenied


PROTOCOL = "financial-journal-v1"
ACCOUNT_TYPES = ("asset", "liability", "equity", "revenue", "expense")
ENTRY_TYPES = (
    "opening_balance", "customer_payment", "vendor_settlement", "refund",
    "expense", "provider_fee", "adjustment", "reversal",
)
PROVIDER_DIRECTIONS = ("inbound", "outbound")
SOURCE_STATUSES = (
    "reported_by_provider", "verified_commercial_record",
    "operator_verified_opening_balance", "synthetic_fixture",
)
MAX_MINOR = 9_000_000_000_000_000
_CODE = re.compile(r"[a-z][a-z0-9_]{1,63}\Z")
_CURRENCY = re.compile(r"[A-Z]{3}\Z")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}\Z")


SCHEMA = """
CREATE TABLE IF NOT EXISTS financial_accounts(
  account_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  account_type TEXT NOT NULL,
  currency TEXT NOT NULL,
  minimum_balance_minor INTEGER NOT NULL DEFAULT 0,
  authorization_id INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,code,currency),
  UNIQUE(venture_id,idempotency_key));
CREATE TABLE IF NOT EXISTS financial_periods(
  venture_id INTEGER NOT NULL,
  currency TEXT NOT NULL,
  period TEXT NOT NULL,
  status TEXT NOT NULL,
  opened_by TEXT NOT NULL,
  opened_authorization_id INTEGER NOT NULL,
  open_idempotency_key TEXT NOT NULL,
  open_request_hash TEXT NOT NULL,
  opened_at REAL NOT NULL,
  closed_by TEXT,
  closed_authorization_id INTEGER,
  close_idempotency_key TEXT,
  close_request_hash TEXT,
  closed_at REAL,
  PRIMARY KEY(venture_id,currency,period),
  UNIQUE(venture_id,open_idempotency_key),
  UNIQUE(venture_id,close_idempotency_key));
CREATE TABLE IF NOT EXISTS financial_journal_entries(
  entry_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  entry_type TEXT NOT NULL,
  reference_type TEXT NOT NULL,
  reference_id TEXT NOT NULL,
  currency TEXT NOT NULL,
  period TEXT NOT NULL,
  occurred_at REAL NOT NULL,
  total_minor INTEGER NOT NULL,
  reconciliation_required INTEGER NOT NULL,
  reversal_of TEXT,
  authorization_id INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  source_json TEXT NOT NULL,
  source_hash TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key),
  UNIQUE(reversal_of));
CREATE TABLE IF NOT EXISTS financial_journal_lines(
  entry_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  account_id TEXT NOT NULL,
  debit_minor INTEGER NOT NULL,
  credit_minor INTEGER NOT NULL,
  memo TEXT NOT NULL,
  PRIMARY KEY(entry_id,line_no));
CREATE TABLE IF NOT EXISTS financial_provider_records(
  provider_record_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  provider_id TEXT NOT NULL,
  statement_id_hash TEXT NOT NULL,
  external_reference_hash TEXT NOT NULL,
  business_reference_type TEXT NOT NULL,
  business_reference_id TEXT NOT NULL,
  account_code TEXT NOT NULL,
  direction TEXT NOT NULL,
  amount_minor INTEGER NOT NULL,
  currency TEXT NOT NULL,
  occurred_at REAL NOT NULL,
  retrieved_at REAL NOT NULL,
  evidence_hash TEXT NOT NULL,
  verification_status TEXT NOT NULL,
  authorization_id INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,provider_id,external_reference_hash),
  UNIQUE(venture_id,idempotency_key));
CREATE TABLE IF NOT EXISTS financial_reconciliations(
  reconciliation_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  provider_record_id TEXT NOT NULL UNIQUE,
  entry_id TEXT NOT NULL,
  status TEXT NOT NULL,
  reason TEXT NOT NULL,
  authorization_id INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  reviewed_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key));
CREATE UNIQUE INDEX IF NOT EXISTS financial_reconcile_entry_unique
ON financial_reconciliations(entry_id);

CREATE TRIGGER IF NOT EXISTS financial_accounts_no_update
BEFORE UPDATE ON financial_accounts
BEGIN SELECT RAISE(ABORT,'financial accounts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_accounts_no_delete
BEFORE DELETE ON financial_accounts
BEGIN SELECT RAISE(ABORT,'financial accounts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_entries_no_update
BEFORE UPDATE ON financial_journal_entries
BEGIN SELECT RAISE(ABORT,'posted journal entries are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_entries_no_delete
BEFORE DELETE ON financial_journal_entries
BEGIN SELECT RAISE(ABORT,'posted journal entries are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_lines_no_update
BEFORE UPDATE ON financial_journal_lines
BEGIN SELECT RAISE(ABORT,'posted journal lines are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_lines_no_delete
BEFORE DELETE ON financial_journal_lines
BEGIN SELECT RAISE(ABORT,'posted journal lines are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_provider_no_update
BEFORE UPDATE ON financial_provider_records
BEGIN SELECT RAISE(ABORT,'provider records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_provider_no_delete
BEFORE DELETE ON financial_provider_records
BEGIN SELECT RAISE(ABORT,'provider records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_reconciliation_no_update
BEFORE UPDATE ON financial_reconciliations
BEGIN SELECT RAISE(ABORT,'reconciliation records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS financial_reconciliation_no_delete
BEFORE DELETE ON financial_reconciliations
BEGIN SELECT RAISE(ABORT,'reconciliation records are immutable'); END;
"""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _nonempty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is required")
    return value.strip()


def _minor(value: Any, name: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be integer minor units")
    if value < (1 if positive else 0) or value > MAX_MINOR:
        qualifier = "positive" if positive else "nonnegative"
        raise ValueError(f"{name} must be {qualifier} and bounded")
    return value


def _currency(value: Any) -> str:
    if not isinstance(value, str) or not _CURRENCY.fullmatch(value):
        raise ValueError("currency must be a three-letter uppercase code")
    return value


def _timestamp(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or \
            not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative timestamp")
    return float(value)


def _period(occurred_at: float) -> str:
    return dt.datetime.fromtimestamp(
        occurred_at, tz=dt.timezone.utc).strftime("%Y-%m")


class FinancialJournal:
    """Kernel-owned accounting records with no payment execution path."""

    def __init__(self, operator, authorization_ledger, *, clock=time.time):
        self.op = operator
        self.auth = authorization_ledger
        self.clock = clock
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    def _venture(self, venture_id: int) -> None:
        row = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?", (venture_id,)).fetchone()
        if row is None or row["status"] != "active":
            raise PermissionDenied("venture is missing or inactive")

    def _authorize(self, authorization_id: int, venture_id: int,
                   action: str, expected_scope: Mapping[str, Any]) -> dict:
        verdict = self.auth._verify_for_enforcement(
            authorization_id, venture_id=venture_id, action_class=action)
        if not verdict["valid"]:
            raise PermissionDenied(
                "financial authorization invalid: " + verdict["reason"])
        receipt = verdict["receipt"]
        scope = receipt.get("scope") or {}
        missing = [key for key, value in expected_scope.items()
                   if scope.get(key) != value]
        if missing:
            raise PermissionDenied(
                "financial authorization scope mismatch: " + ", ".join(missing))
        return receipt

    @staticmethod
    def _request_hash(payload: Mapping[str, Any]) -> str:
        return _hash(payload)

    def create_account(self, venture_id: int, *, code: str, name: str,
                       account_type: str, currency: str,
                       minimum_balance_minor: int,
                       authorization_id: int, idempotency_key: str,
                       actor: str = "operator") -> dict:
        self.op.require(venture_id, "finance:account:manage", 1, actor)
        self._venture(venture_id)
        if not isinstance(code, str) or not _CODE.fullmatch(code):
            raise ValueError("account code must be lowercase snake-case")
        name = _nonempty(name, "account name")
        if account_type not in ACCOUNT_TYPES:
            raise ValueError("unsupported account type")
        currency = _currency(currency)
        reserve = _minor(minimum_balance_minor, "minimum balance")
        if reserve and account_type != "asset":
            raise ValueError("only asset accounts may have a minimum balance")
        key = _nonempty(idempotency_key, "idempotency key")
        payload = {"code": code, "name": name, "account_type": account_type,
                   "currency": currency, "minimum_balance_minor": reserve}
        request_hash = self._request_hash(payload)
        existing = self.op.db.execute(
            "SELECT * FROM financial_accounts WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("account idempotency key reused")
            return {"account": dict(existing), "replayed": True}
        scope = {"code": code, "currency": currency,
                 "account_type": account_type,
                 "minimum_balance_minor": reserve}
        self._authorize(authorization_id, venture_id,
                        "finance:account:manage", scope)
        account_id = "acct-" + uuid.uuid4().hex[:16]
        now = self.clock()
        try:
            self.op.db.execute("BEGIN IMMEDIATE")
            existing = self.op.db.execute(
                "SELECT * FROM financial_accounts WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, key)).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise ValueError("account idempotency key reused")
                self.op.db.rollback()
                return {"account": dict(existing), "replayed": True}
            with self.op._tx("financial_account_created", "financial_account",
                             None, actor, account_id=account_id, code=code,
                             currency=currency):
                self.op.db.execute(
                    "INSERT INTO financial_accounts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (account_id, venture_id, code, name, account_type, currency,
                     reserve, authorization_id, key, request_hash, now))
        except sqlite3.IntegrityError as exc:
            self.op.db.rollback()
            row = self.op.db.execute(
                "SELECT * FROM financial_accounts WHERE venture_id=? AND code=? "
                "AND currency=?", (venture_id, code, currency)).fetchone()
            if row and row["request_hash"] == request_hash:
                return {"account": dict(row), "replayed": True}
            raise ValueError("account code or idempotency key already used") from exc
        return {"account": self._get_account_unchecked(
                    venture_id, code, currency),
                "replayed": False}

    def _get_account_unchecked(self, venture_id: int, code: str,
                               currency: str) -> dict:
        row = self.op.db.execute(
            "SELECT * FROM financial_accounts WHERE venture_id=? AND code=? "
            "AND currency=?", (venture_id, code, currency)).fetchone()
        if row is None:
            raise PermissionDenied("account is missing or belongs to another venture")
        return dict(row)

    def get_account(self, venture_id: int, code: str, currency: str, *,
                    principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "financial")
        return self._get_account_unchecked(venture_id, code, currency)

    def set_period(self, venture_id: int, *, currency: str, period: str,
                   target: str, authorization_id: int,
                   idempotency_key: str, actor: str = "operator") -> dict:
        action = "finance:period:manage"
        self.op.require(venture_id, action, 1, actor)
        self._venture(venture_id)
        currency = _currency(currency)
        if not isinstance(period, str) or not re.fullmatch(r"\d{4}-\d{2}", period):
            raise ValueError("period must be YYYY-MM")
        try:
            dt.datetime.strptime(period, "%Y-%m")
        except ValueError as exc:
            raise ValueError("period must be a real calendar month") from exc
        if target not in ("open", "closed"):
            raise ValueError("period target must be open or closed")
        key = _nonempty(idempotency_key, "idempotency key")
        payload = {"currency": currency, "period": period, "target": target}
        request_hash = self._request_hash(payload)
        row = self.op.db.execute(
            "SELECT * FROM financial_periods WHERE venture_id=? AND currency=? "
            "AND period=?", (venture_id, currency, period)).fetchone()
        if target == "open" and row:
            if row["open_idempotency_key"] == key and \
                    row["open_request_hash"] == request_hash:
                return {"period": dict(row), "replayed": True}
            raise ValueError("posting period already exists and cannot be reopened")
        if target == "closed" and row and row["status"] == "closed":
            if row["close_idempotency_key"] == key and \
                    row["close_request_hash"] == request_hash:
                return {"period": dict(row), "replayed": True}
            raise ValueError("posting period is already closed")
        if target == "closed" and row is None:
            raise ValueError("posting period must be opened before closing")
        if target == "closed":
            unresolved = self.op.db.execute(
                "SELECT COUNT(*) FROM financial_journal_entries e LEFT JOIN "
                "financial_reconciliations r ON r.entry_id=e.entry_id AND "
                "r.status='matched' WHERE e.venture_id=? AND e.currency=? AND "
                "e.period=? AND e.reconciliation_required=1 AND "
                "r.reconciliation_id IS NULL",
                (venture_id, currency, period)).fetchone()[0]
            if unresolved:
                raise PermissionDenied(
                    "posting period has unresolved reconciliation items")
        self._authorize(authorization_id, venture_id, action, payload)
        now = self.clock()
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("financial_period_" + target, "financial_period", None,
                         actor, currency=currency, period=period):
            if target == "open":
                self.op.db.execute(
                    "INSERT INTO financial_periods(venture_id,currency,period,"
                    "status,opened_by,opened_authorization_id,open_idempotency_key,"
                    "open_request_hash,opened_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (venture_id, currency, period, "open", actor,
                     authorization_id, key, request_hash, now))
            else:
                self.op.db.execute(
                    "UPDATE financial_periods SET status='closed',closed_by=?,"
                    "closed_authorization_id=?,close_idempotency_key=?,"
                    "close_request_hash=?,closed_at=? WHERE venture_id=? AND "
                    "currency=? AND period=? AND status='open'",
                    (actor, authorization_id, key, request_hash, now,
                     venture_id, currency, period))
        row = self.op.db.execute(
            "SELECT * FROM financial_periods WHERE venture_id=? AND currency=? "
            "AND period=?", (venture_id, currency, period)).fetchone()
        return {"period": dict(row), "replayed": False}

    def _validate_source(self, source: Mapping[str, Any]) -> dict:
        if not isinstance(source, Mapping):
            raise ValueError("source evidence must be an object")
        required = ("source_kind", "source_id", "business_reference_type",
                    "business_reference_id", "provenance",
                    "verification_status", "content_hash", "observed_at",
                    "retrieval_time")
        missing = [key for key in required if source.get(key) in (None, "")]
        if missing:
            raise ValueError("source evidence missing: " + ", ".join(missing))
        clean = dict(source)
        for key in ("source_kind", "source_id", "business_reference_type",
                    "business_reference_id", "provenance"):
            clean[key] = _nonempty(clean[key], key)
        if clean["verification_status"] not in SOURCE_STATUSES:
            raise ValueError("unsupported source verification status")
        if not isinstance(clean["content_hash"], str) or not \
                _SHA256.fullmatch(clean["content_hash"]):
            raise ValueError("source content_hash must be SHA-256 hex")
        clean["observed_at"] = _timestamp(clean["observed_at"], "observed_at")
        clean["retrieval_time"] = _timestamp(
            clean["retrieval_time"], "retrieval_time")
        if clean["retrieval_time"] < clean["observed_at"]:
            raise ValueError("source retrieval cannot precede observation")
        return clean

    def _validate_lines(self, venture_id: int, currency: str,
                        lines: Sequence[Mapping[str, Any]]) -> tuple[list[dict], int]:
        if not isinstance(lines, Sequence) or isinstance(lines, (str, bytes)) \
                or len(lines) < 2:
            raise ValueError("at least two journal lines are required")
        clean, seen = [], set()
        debit_total = credit_total = 0
        for index, line in enumerate(lines):
            if not isinstance(line, Mapping):
                raise ValueError("each journal line must be an object")
            code = line.get("account_code")
            if not isinstance(code, str) or not _CODE.fullmatch(code):
                raise ValueError("journal line account_code is invalid")
            if code in seen:
                raise ValueError("one entry may reference an account only once")
            seen.add(code)
            debit = _minor(line.get("debit_minor"), "debit_minor")
            credit = _minor(line.get("credit_minor"), "credit_minor")
            if (debit > 0) == (credit > 0):
                raise ValueError("each line needs exactly one positive side")
            account = self._get_account_unchecked(venture_id, code, currency)
            memo = str(line.get("memo") or "").strip()
            clean.append({"line_no": index + 1,
                          "account_id": account["account_id"],
                          "account_code": code, "debit_minor": debit,
                          "credit_minor": credit, "memo": memo,
                          "account_type": account["account_type"],
                          "minimum_balance_minor":
                              account["minimum_balance_minor"]})
            debit_total += debit
            credit_total += credit
        if debit_total <= 0 or debit_total != credit_total:
            raise ValueError("journal entry debits and credits must balance")
        if debit_total > MAX_MINOR:
            raise ValueError("journal entry total exceeds bound")
        return clean, debit_total

    def _account_balance(self, account_id: str) -> int:
        row = self.op.db.execute(
            "SELECT COALESCE(SUM(debit_minor-credit_minor),0) AS balance "
            "FROM financial_journal_lines WHERE account_id=?",
            (account_id,)).fetchone()
        return int(row["balance"])

    def _reserve_check(self, lines: Sequence[Mapping[str, Any]]) -> None:
        for line in lines:
            if line["account_type"] != "asset":
                continue
            projected = self._account_balance(line["account_id"]) + \
                line["debit_minor"] - line["credit_minor"]
            if projected < line["minimum_balance_minor"]:
                raise PermissionDenied(
                    f"entry would breach reserve for {line['account_code']}")

    def post_entry(self, venture_id: int, *, entry_type: str,
                   reference_type: str, reference_id: str, currency: str,
                   occurred_at: float, lines: Sequence[Mapping[str, Any]],
                   source_evidence: Mapping[str, Any],
                   reconciliation_required: bool, authorization_id: int,
                   idempotency_key: str, actor: str = "operator",
                   reversal_of: str | None = None) -> dict:
        action = "finance:journal:reverse" if reversal_of else \
            "finance:journal:post"
        self.op.require(venture_id, action, 1, actor)
        self._venture(venture_id)
        if entry_type not in ENTRY_TYPES:
            raise ValueError("unsupported journal entry type")
        if bool(reversal_of) != (entry_type == "reversal"):
            raise ValueError("reversal entry and reversal_of must be supplied together")
        reference_type = _nonempty(reference_type, "reference type")
        reference_id = _nonempty(reference_id, "reference id")
        currency = _currency(currency)
        occurred = _timestamp(occurred_at, "occurred_at")
        if occurred > self.clock():
            raise ValueError("journal occurrence cannot be in the future")
        period = _period(occurred)
        period_row = self.op.db.execute(
            "SELECT status FROM financial_periods WHERE venture_id=? AND "
            "currency=? AND period=?", (venture_id, currency, period)).fetchone()
        if period_row is None or period_row["status"] != "open":
            raise PermissionDenied("journal posting period is not open")
        if type(reconciliation_required) is not bool:
            raise ValueError("reconciliation_required must be boolean")
        source = self._validate_source(source_evidence)
        if source["business_reference_type"] != reference_type or \
                source["business_reference_id"] != reference_id:
            raise ValueError(
                "source evidence must bind the journal business reference")
        clean_lines, total = self._validate_lines(venture_id, currency, lines)
        key = _nonempty(idempotency_key, "idempotency key")
        line_contract = [{key: line[key] for key in
                          ("account_code", "debit_minor", "credit_minor", "memo")}
                         for line in clean_lines]
        payload = {"entry_type": entry_type,
                   "reference_type": reference_type,
                   "reference_id": reference_id, "currency": currency,
                   "occurred_at": occurred, "lines": line_contract,
                   "source": source,
                   "reconciliation_required": reconciliation_required,
                   "reversal_of": reversal_of}
        request_hash = self._request_hash(payload)
        source_hash = _hash(source)
        existing = self.op.db.execute(
            "SELECT * FROM financial_journal_entries WHERE venture_id=? AND "
            "idempotency_key=?", (venture_id, key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("journal idempotency key reused")
            return {"entry": self._get_entry_unchecked(
                        existing["entry_id"], venture_id),
                    "replayed": True, "payment_executed": False}
        scope = {"entry_type": entry_type,
                 "reference_type": reference_type,
                 "reference_id": reference_id, "currency": currency,
                 "total_minor": total, "source_hash": source_hash,
                 "reconciliation_required": reconciliation_required,
                 "reversal_of": reversal_of}
        self._authorize(authorization_id, venture_id, action, scope)
        if reversal_of:
            original = self._get_entry_unchecked(reversal_of, venture_id)
            if self.op.db.execute(
                    "SELECT 1 FROM financial_journal_entries WHERE reversal_of=?",
                    (reversal_of,)).fetchone():
                raise ValueError("journal entry already has a reversal")
            if original["currency"] != currency:
                raise ValueError("reversal currency must match original")
        entry_id = "je-" + uuid.uuid4().hex[:16]
        now = self.clock()
        try:
            self.op.db.execute("BEGIN IMMEDIATE")
            existing = self.op.db.execute(
                "SELECT * FROM financial_journal_entries WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, key)).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise ValueError("journal idempotency key reused")
                self.op.db.rollback()
                return {"entry": self._get_entry_unchecked(
                            existing["entry_id"], venture_id),
                        "replayed": True, "payment_executed": False}
            self._reserve_check(clean_lines)
            with self.op._tx("financial_journal_posted", "financial_journal",
                             None, actor, entry_id=entry_id,
                             total_minor=total, currency=currency,
                             reversal_of=reversal_of):
                self.op.db.execute(
                    "INSERT INTO financial_journal_entries VALUES(?,?,?,?,?,?,?,?,"
                    "?,?,?,?,?,?,?,?,?,?)",
                    (entry_id, venture_id, entry_type, reference_type,
                     reference_id, currency, period, occurred, total,
                     int(reconciliation_required), reversal_of,
                     authorization_id, key, request_hash, _canonical(source),
                     source_hash, actor, now))
                for line in clean_lines:
                    self.op.db.execute(
                        "INSERT INTO financial_journal_lines VALUES(?,?,?,?,?,?)",
                        (entry_id, line["line_no"], line["account_id"],
                         line["debit_minor"], line["credit_minor"],
                         line["memo"]))
        except sqlite3.IntegrityError as exc:
            self.op.db.rollback()
            existing = self.op.db.execute(
                "SELECT * FROM financial_journal_entries WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, key)).fetchone()
            if existing and existing["request_hash"] == request_hash:
                return {"entry": self._get_entry_unchecked(
                            existing["entry_id"], venture_id),
                        "replayed": True, "payment_executed": False}
            raise ValueError("journal entry conflicts with an existing record") from exc
        return {"entry": self._get_entry_unchecked(entry_id, venture_id),
                "replayed": False, "payment_executed": False}

    def reverse_entry(self, entry_id: str, venture_id: int, *,
                      occurred_at: float, reason: str,
                      authorization_id: int, idempotency_key: str,
                      actor: str = "operator") -> dict:
        original = self._get_entry_unchecked(entry_id, venture_id)
        reason = _nonempty(reason, "reversal reason")
        lines = [{"account_code": line["account_code"],
                  "debit_minor": line["credit_minor"],
                  "credit_minor": line["debit_minor"],
                  "memo": "reversal: " + reason} for line in original["lines"]]
        source = {"source_kind": "journal_reversal",
                  "source_id": entry_id, "provenance": "derived_from_posted_entry",
                  "business_reference_type": "journal_entry",
                  "business_reference_id": entry_id,
                  "verification_status": "verified_commercial_record",
                  "content_hash": original["request_hash"],
                  "observed_at": original["occurred_at"],
                  "retrieval_time": self.clock()}
        return self.post_entry(
            venture_id, entry_type="reversal", reference_type="journal_entry",
            reference_id=entry_id, currency=original["currency"],
            occurred_at=occurred_at, lines=lines, source_evidence=source,
            reconciliation_required=False, authorization_id=authorization_id,
            idempotency_key=idempotency_key, actor=actor,
            reversal_of=entry_id)

    def _get_entry_unchecked(self, entry_id: str, venture_id: int) -> dict:
        row = self.op.db.execute(
            "SELECT * FROM financial_journal_entries WHERE entry_id=? AND "
            "venture_id=?", (entry_id, venture_id)).fetchone()
        if row is None:
            raise PermissionDenied("journal entry is missing or foreign")
        result = dict(row)
        result["reconciliation_required"] = bool(
            result["reconciliation_required"])
        result["source"] = json.loads(result.pop("source_json"))
        lines = self.op.db.execute(
            "SELECT l.line_no,a.code AS account_code,a.account_type,"
            "l.debit_minor,l.credit_minor,l.memo FROM financial_journal_lines l "
            "JOIN financial_accounts a ON a.account_id=l.account_id "
            "WHERE l.entry_id=? ORDER BY l.line_no", (entry_id,)).fetchall()
        result["lines"] = [dict(line) for line in lines]
        reconciliation = self.op.db.execute(
            "SELECT * FROM financial_reconciliations WHERE entry_id=?",
            (entry_id,)).fetchone()
        result["reconciliation"] = dict(reconciliation) \
            if reconciliation else None
        result["payment_executed_by_aean"] = False
        return result

    def get_entry(self, entry_id: str, venture_id: int, *,
                  principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "financial")
        return self._get_entry_unchecked(entry_id, venture_id)

    def import_provider_record(self, venture_id: int, *, provider_id: str,
                               statement_id_hash: str,
                               external_reference_hash: str,
                               business_reference_type: str,
                               business_reference_id: str,
                               account_code: str, direction: str,
                               amount_minor: int, currency: str,
                               occurred_at: float, retrieved_at: float,
                               evidence_hash: str, verification_status: str,
                               authorization_id: int, idempotency_key: str,
                               actor: str = "operator") -> dict:
        action = "finance:statement:import"
        self.op.require(venture_id, action, 1, actor)
        self._venture(venture_id)
        provider_id = _nonempty(provider_id, "provider id")
        for value, name in ((statement_id_hash, "statement_id_hash"),
                            (external_reference_hash,
                             "external_reference_hash"),
                            (evidence_hash, "evidence_hash")):
            if not isinstance(value, str) or not _SHA256.fullmatch(value):
                raise ValueError(f"{name} must be SHA-256 hex")
        business_reference_type = _nonempty(
            business_reference_type, "business reference type")
        business_reference_id = _nonempty(
            business_reference_id, "business reference id")
        currency = _currency(currency)
        self._get_account_unchecked(venture_id, account_code, currency)
        if direction not in PROVIDER_DIRECTIONS:
            raise ValueError("provider direction must be inbound or outbound")
        amount = _minor(amount_minor, "provider amount", positive=True)
        occurred = _timestamp(occurred_at, "occurred_at")
        retrieved = _timestamp(retrieved_at, "retrieved_at")
        if retrieved < occurred or retrieved > self.clock():
            raise ValueError("provider retrieval time is inconsistent")
        if verification_status not in (
                "reported_by_provider", "operator_verified_statement_export"):
            raise ValueError("unsupported provider verification status")
        key = _nonempty(idempotency_key, "idempotency key")
        payload = {"provider_id": provider_id,
                   "statement_id_hash": statement_id_hash,
                   "external_reference_hash": external_reference_hash,
                   "business_reference_type": business_reference_type,
                   "business_reference_id": business_reference_id,
                   "account_code": account_code, "direction": direction,
                   "amount_minor": amount, "currency": currency,
                   "occurred_at": occurred, "retrieved_at": retrieved,
                   "evidence_hash": evidence_hash,
                   "verification_status": verification_status}
        request_hash = self._request_hash(payload)
        existing = self.op.db.execute(
            "SELECT * FROM financial_provider_records WHERE venture_id=? AND "
            "idempotency_key=?", (venture_id, key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("provider-record idempotency key reused")
            return {"provider_record": dict(existing), "replayed": True}
        scope = {"provider_id": provider_id,
                 "statement_id_hash": statement_id_hash,
                 "record_hash": request_hash}
        self._authorize(authorization_id, venture_id, action, scope)
        record_id = "pr-" + uuid.uuid4().hex[:16]
        now = self.clock()
        try:
            self.op.db.execute("BEGIN IMMEDIATE")
            with self.op._tx("financial_provider_record_imported",
                             "financial_provider_record", None, actor,
                             provider_record_id=record_id,
                             provider_id=provider_id):
                self.op.db.execute(
                    "INSERT INTO financial_provider_records VALUES(?,?,?,?,?,?,?,?,"
                    "?,?,?,?,?,?,?,?,?,?,?)",
                    (record_id, venture_id, provider_id, statement_id_hash,
                     external_reference_hash, business_reference_type,
                     business_reference_id, account_code, direction, amount,
                     currency, occurred, retrieved, evidence_hash,
                     verification_status, authorization_id, key, request_hash,
                     now))
        except sqlite3.IntegrityError as exc:
            self.op.db.rollback()
            existing = self.op.db.execute(
                "SELECT * FROM financial_provider_records WHERE venture_id=? "
                "AND provider_id=? AND external_reference_hash=?",
                (venture_id, provider_id, external_reference_hash)).fetchone()
            if existing and existing["request_hash"] == request_hash:
                return {"provider_record": dict(existing), "replayed": True}
            raise ValueError("duplicate or conflicting provider record") from exc
        row = self.op.db.execute(
            "SELECT * FROM financial_provider_records WHERE provider_record_id=?",
            (record_id,)).fetchone()
        return {"provider_record": dict(row), "replayed": False}

    def reconcile(self, provider_record_id: str, entry_id: str,
                  venture_id: int, *, authorization_id: int,
                  idempotency_key: str, reviewer: str = "operator") -> dict:
        action = "finance:reconcile"
        self.op.require(venture_id, action, 1, reviewer)
        provider = self.op.db.execute(
            "SELECT * FROM financial_provider_records WHERE provider_record_id=? "
            "AND venture_id=?", (provider_record_id, venture_id)).fetchone()
        if provider is None:
            raise PermissionDenied("provider record is missing or foreign")
        entry = self._get_entry_unchecked(entry_id, venture_id)
        key = _nonempty(idempotency_key, "idempotency key")
        payload = {"provider_record_id": provider_record_id,
                   "entry_id": entry_id}
        request_hash = self._request_hash(payload)
        existing = self.op.db.execute(
            "SELECT * FROM financial_reconciliations WHERE venture_id=? AND "
            "idempotency_key=?", (venture_id, key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("reconciliation idempotency key reused")
            return {"reconciliation": dict(existing), "replayed": True,
                    "payment_executed": False}
        self._authorize(authorization_id, venture_id, action, payload)
        reasons = []
        if not entry["reconciliation_required"]:
            reasons.append("entry_not_marked_for_reconciliation")
        if provider["currency"] != entry["currency"]:
            reasons.append("currency_mismatch")
        if provider["business_reference_type"] != entry["reference_type"] or \
                provider["business_reference_id"] != entry["reference_id"]:
            reasons.append("business_reference_mismatch")
        if provider["business_reference_type"] != \
                entry["source"]["business_reference_type"] or \
                provider["business_reference_id"] != \
                entry["source"]["business_reference_id"]:
            reasons.append("source_reference_mismatch")
        line = next((line for line in entry["lines"]
                     if line["account_code"] == provider["account_code"]), None)
        if line is None:
            reasons.append("provider_account_missing_from_entry")
        elif provider["direction"] == "inbound" and \
                line["debit_minor"] != provider["amount_minor"]:
            reasons.append("inbound_amount_mismatch")
        elif provider["direction"] == "outbound" and \
                line["credit_minor"] != provider["amount_minor"]:
            reasons.append("outbound_amount_mismatch")
        status = "matched" if not reasons else "exception"
        reason = "exact_three_way_match" if not reasons else ",".join(reasons)
        reconciliation_id = "rec-" + uuid.uuid4().hex[:16]
        now = self.clock()
        try:
            self.op.db.execute("BEGIN IMMEDIATE")
            with self.op._tx("financial_reconciliation_recorded",
                             "financial_reconciliation", None, reviewer,
                             reconciliation_id=reconciliation_id,
                             status=status):
                self.op.db.execute(
                    "INSERT INTO financial_reconciliations VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (reconciliation_id, venture_id, provider_record_id, entry_id,
                     status, reason, authorization_id, key, request_hash,
                     reviewer, now))
        except sqlite3.IntegrityError as exc:
            self.op.db.rollback()
            existing = self.op.db.execute(
                "SELECT * FROM financial_reconciliations WHERE "
                "provider_record_id=?", (provider_record_id,)).fetchone()
            if existing and existing["entry_id"] == entry_id and \
                    existing["request_hash"] == request_hash:
                return {"reconciliation": dict(existing), "replayed": True,
                        "payment_executed": False}
            raise ValueError("provider record is already reconciled") from exc
        row = self.op.db.execute(
            "SELECT * FROM financial_reconciliations WHERE "
            "reconciliation_id=?", (reconciliation_id,)).fetchone()
        return {"reconciliation": dict(row), "replayed": False,
                "payment_executed": False}

    def reconciliation_queue(self, venture_id: int, *,
                             principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "financial")
        self._venture(venture_id)
        pending = self.op.db.execute(
            "SELECT p.* FROM financial_provider_records p LEFT JOIN "
            "financial_reconciliations r ON r.provider_record_id="
            "p.provider_record_id WHERE p.venture_id=? AND "
            "r.reconciliation_id IS NULL ORDER BY p.created_at",
            (venture_id,)).fetchall()
        exceptions = self.op.db.execute(
            "SELECT * FROM financial_reconciliations WHERE venture_id=? AND "
            "status='exception' ORDER BY created_at", (venture_id,)).fetchall()
        unreconciled = self.op.db.execute(
            "SELECT e.* FROM financial_journal_entries e LEFT JOIN "
            "financial_reconciliations r ON r.entry_id=e.entry_id AND "
            "r.status='matched' WHERE e.venture_id=? AND "
            "e.reconciliation_required=1 AND r.reconciliation_id IS NULL "
            "ORDER BY e.created_at", (venture_id,)).fetchall()
        return {"unreconciled_entries": [dict(row) for row in unreconciled],
                "pending_provider_records": [dict(row) for row in pending],
                "exceptions": [dict(row) for row in exceptions]}

    def trial_balance(self, venture_id: int, currency: str, *,
                      principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "financial")
        self._venture(venture_id)
        currency = _currency(currency)
        rows = self.op.db.execute(
            "SELECT a.code,a.name,a.account_type,a.minimum_balance_minor,"
            "COALESCE(SUM(l.debit_minor),0) AS debits_minor,"
            "COALESCE(SUM(l.credit_minor),0) AS credits_minor "
            "FROM financial_accounts a LEFT JOIN financial_journal_lines l "
            "ON l.account_id=a.account_id WHERE a.venture_id=? AND "
            "a.currency=? GROUP BY a.account_id ORDER BY a.code",
            (venture_id, currency)).fetchall()
        accounts = []
        total_debits = total_credits = 0
        for row in rows:
            item = dict(row)
            item["balance_minor"] = item["debits_minor"] - item["credits_minor"]
            total_debits += item["debits_minor"]
            total_credits += item["credits_minor"]
            accounts.append(item)
        return {"venture_id": venture_id, "currency": currency,
                "accounts": accounts, "debits_minor": total_debits,
                "credits_minor": total_credits,
                "balanced": total_debits == total_credits,
                "payment_execution_enabled": False}

    def verify(self, venture_id: int, *,
               principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "financial")
        self._venture(venture_id)
        errors = []
        currencies = [row[0] for row in self.op.db.execute(
            "SELECT DISTINCT currency FROM financial_accounts WHERE venture_id=?",
            (venture_id,)).fetchall()]
        for currency in currencies:
            if not self.trial_balance(
                    venture_id, currency,
                    principal_id=principal_id)["balanced"]:
                errors.append(f"unbalanced trial balance for {currency}")
        entries = self.op.db.execute(
            "SELECT * FROM financial_journal_entries WHERE venture_id=?",
            (venture_id,)).fetchall()
        for row in entries:
            sums = self.op.db.execute(
                "SELECT COALESCE(SUM(debit_minor),0) d,"
                "COALESCE(SUM(credit_minor),0) c,COUNT(*) n FROM "
                "financial_journal_lines WHERE entry_id=?",
                (row["entry_id"],)).fetchone()
            if sums["n"] < 2 or sums["d"] != sums["c"] or \
                    sums["d"] != row["total_minor"]:
                errors.append(f"entry {row['entry_id']} is not balanced")
            if _hash(json.loads(row["source_json"])) != row["source_hash"]:
                errors.append(f"entry {row['entry_id']} source hash mismatch")
            source = json.loads(row["source_json"])
            if source.get("business_reference_type") != row["reference_type"] or \
                    source.get("business_reference_id") != row["reference_id"]:
                errors.append(
                    f"entry {row['entry_id']} source reference mismatch")
        orphan = self.op.db.execute(
            "SELECT COUNT(*) FROM financial_journal_lines l LEFT JOIN "
            "financial_journal_entries e ON e.entry_id=l.entry_id WHERE "
            "e.entry_id IS NULL").fetchone()[0]
        if orphan:
            errors.append("orphan journal lines")
        chain = self.op.verify_event_chain()
        if not chain["ok"]:
            errors.append("kernel event chain invalid")
        queue = self.reconciliation_queue(
            venture_id, principal_id=principal_id)
        return {"protocol": PROTOCOL, "valid": not errors,
                "errors": errors, "entry_count": len(entries),
                "currency_count": len(currencies),
                "pending_reconciliation_count":
                    len(queue["pending_provider_records"]) +
                    len(queue["unreconciled_entries"]),
                "exception_count": len(queue["exceptions"]),
                "kernel_chain_ok": chain["ok"],
                "live_payment_execution_enabled": False}
