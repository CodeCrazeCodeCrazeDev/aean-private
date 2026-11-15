"""Bounded tests for financial-journal-v1; all records are synthetic."""
from __future__ import annotations

import hashlib
import sqlite3
import time

import pytest

from ops import Operator
from ops.authorization import AuthorizationLedger
from ops.financial_journal import FinancialJournal
from ops.kernel import PermissionDenied


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def world(path=":memory:"):
    now = time.time()
    op = Operator(path)
    venture = op.create_venture("journal-test")
    other = op.create_venture("other")
    auth = AuthorizationLedger(op)
    journal = FinancialJournal(op, auth, clock=lambda: now)
    actions = ("finance:account:manage", "finance:period:manage",
               "finance:journal:post", "finance:journal:reverse",
               "finance:statement:import", "finance:reconcile")
    for action in actions:
        op.grant(venture, action, 1, "operator")
        op.grant(other, action, 1, "operator")
    return op, auth, journal, venture, other, now


def authorize(auth, venture, action, scope):
    return auth.issue(venture, action, scope)["id"]


def account(journal, auth, venture, code, account_type, currency="KES",
            reserve=0):
    scope = {"code": code, "currency": currency,
             "account_type": account_type,
             "minimum_balance_minor": reserve}
    aid = authorize(auth, venture, "finance:account:manage", scope)
    return journal.create_account(
        venture, code=code, name=code.replace("_", " ").title(),
        account_type=account_type, currency=currency,
        minimum_balance_minor=reserve, authorization_id=aid,
        idempotency_key="account-" + code)


def open_period(journal, auth, venture, now, currency="KES"):
    period = time.strftime("%Y-%m", time.gmtime(now))
    scope = {"currency": currency, "period": period, "target": "open"}
    aid = authorize(auth, venture, "finance:period:manage", scope)
    journal.set_period(
        venture, currency=currency, period=period, target="open",
        authorization_id=aid, idempotency_key="period-open-" + currency)
    return period


def source(now, label="receipt", reference_type="outcome_order",
           reference_id="order-1"):
    return {"source_kind": "synthetic_test_record", "source_id": label,
            "business_reference_type": reference_type,
            "business_reference_id": reference_id,
            "provenance": "simulated", "verification_status":
                "synthetic_fixture", "content_hash": digest(label),
            "observed_at": now - 5, "retrieval_time": now - 1}


def post(journal, auth, venture, now, *, key="entry-1", amount=1000,
         reconciliation=True, reference_id="order-1", cash="cash"):
    lines = [
        {"account_code": cash, "debit_minor": amount,
         "credit_minor": 0, "memo": "synthetic receipt"},
        {"account_code": "revenue", "debit_minor": 0,
         "credit_minor": amount, "memo": "synthetic revenue"},
    ]
    source_record = source(now, key, "outcome_order", reference_id)
    source_hash = hashlib.sha256(
        __import__("json").dumps(source_record, sort_keys=True,
                                 separators=(",", ":"),
                                 allow_nan=False).encode()).hexdigest()
    scope = {"entry_type": "customer_payment",
             "reference_type": "outcome_order",
             "reference_id": reference_id, "currency": "KES",
             "total_minor": amount, "source_hash": source_hash,
             "reconciliation_required": reconciliation,
             "reversal_of": None}
    aid = authorize(auth, venture, "finance:journal:post", scope)
    return journal.post_entry(
        venture, entry_type="customer_payment",
        reference_type="outcome_order", reference_id=reference_id,
        currency="KES", occurred_at=now - 2, lines=lines,
        source_evidence=source_record,
        reconciliation_required=reconciliation,
        authorization_id=aid, idempotency_key=key)


def ready_world():
    op, auth, journal, venture, other, now = world()
    account(journal, auth, venture, "cash", "asset")
    account(journal, auth, venture, "revenue", "revenue")
    account(journal, auth, venture, "expense", "expense")
    open_period(journal, auth, venture, now)
    return op, auth, journal, venture, other, now


def test_balanced_integer_posting_idempotency_and_trial_balance():
    op, auth, journal, venture, _, now = ready_world()
    first = post(journal, auth, venture, now)
    retry = post(journal, auth, venture, now)
    assert first["replayed"] is False and retry["replayed"] is True
    assert first["payment_executed"] is False
    assert first["entry"]["total_minor"] == 1000
    trial = journal.trial_balance(venture, "KES")
    assert trial["balanced"] is True
    assert trial["debits_minor"] == trial["credits_minor"] == 1000
    assert journal.verify(venture)["valid"] is True
    assert op.verify_event_chain()["ok"] is True


def test_unbalanced_float_currency_and_scope_fail_closed():
    _, auth, journal, venture, _, now = ready_world()
    source_record = source(now, reference_type="order", reference_id="x")
    base = [{"account_code": "cash", "debit_minor": 100,
             "credit_minor": 0},
            {"account_code": "revenue", "debit_minor": 0,
             "credit_minor": 90}]
    bad_auth = authorize(auth, venture, "finance:journal:post", {
        "entry_type": "customer_payment", "reference_type": "order",
        "reference_id": "x", "currency": "KES", "total_minor": 100,
        "source_hash": digest("wrong"), "reconciliation_required": True,
        "reversal_of": None})
    with pytest.raises(ValueError, match="balance"):
        journal.post_entry(
            venture, entry_type="customer_payment", reference_type="order",
            reference_id="x", currency="KES", occurred_at=now - 1,
            lines=base, source_evidence=source_record,
            reconciliation_required=True, authorization_id=bad_auth,
            idempotency_key="bad-balance")
    base[1]["credit_minor"] = 100.0
    with pytest.raises(ValueError, match="integer minor"):
        journal.post_entry(
            venture, entry_type="customer_payment", reference_type="order",
            reference_id="x", currency="KES", occurred_at=now - 1,
            lines=base, source_evidence=source_record,
            reconciliation_required=True, authorization_id=bad_auth,
            idempotency_key="bad-float")
    with pytest.raises(ValueError, match="currency"):
        journal.trial_balance(venture, "kes")
    base[1]["credit_minor"] = 100
    with pytest.raises(PermissionDenied, match="scope mismatch"):
        journal.post_entry(
            venture, entry_type="customer_payment", reference_type="order",
            reference_id="x", currency="KES", occurred_at=now - 1,
            lines=base, source_evidence=source_record,
            reconciliation_required=True, authorization_id=bad_auth,
            idempotency_key="scope-fail")


def test_cross_venture_access_and_expired_authorization_are_denied(monkeypatch):
    _, auth, journal, venture, other, now = ready_world()
    posted = post(journal, auth, venture, now)
    with pytest.raises(PermissionDenied):
        journal.get_entry(posted["entry"]["entry_id"], other)
    scope = {"code": "foreign", "currency": "KES", "account_type": "asset",
             "minimum_balance_minor": 0}
    real_now = time.time()
    expired = auth.issue(venture, "finance:account:manage", scope,
                         expires_at=real_now + 60)["id"]
    monkeypatch.setattr("ops.authorization.time.time", lambda: real_now + 120)
    with pytest.raises(PermissionDenied, match="expired"):
        journal.create_account(
            venture, code="foreign", name="Foreign", account_type="asset",
            currency="KES", minimum_balance_minor=0,
            authorization_id=expired, idempotency_key="expired")


def test_reserve_and_closed_period_block_posting():
    _, auth, journal, venture, _, now = world()
    account(journal, auth, venture, "cash", "asset", reserve=500)
    account(journal, auth, venture, "equity", "equity")
    account(journal, auth, venture, "expense", "expense")
    period = open_period(journal, auth, venture, now)
    opening_source = source(now, "opening", "evidence", "opening")
    import json
    source_hash = hashlib.sha256(json.dumps(
        opening_source, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode()).hexdigest()
    scope = {"entry_type": "opening_balance", "reference_type": "evidence",
             "reference_id": "opening", "currency": "KES",
             "total_minor": 1000, "source_hash": source_hash,
             "reconciliation_required": False, "reversal_of": None}
    aid = authorize(auth, venture, "finance:journal:post", scope)
    journal.post_entry(
        venture, entry_type="opening_balance", reference_type="evidence",
        reference_id="opening", currency="KES", occurred_at=now - 2,
        lines=[{"account_code": "cash", "debit_minor": 1000,
                "credit_minor": 0},
               {"account_code": "equity", "debit_minor": 0,
                "credit_minor": 1000}], source_evidence=opening_source,
        reconciliation_required=False, authorization_id=aid,
        idempotency_key="opening")
    spend_source = source(now, "spend", "receipt", "spend")
    spend_hash = hashlib.sha256(json.dumps(
        spend_source, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode()).hexdigest()
    spend_scope = {"entry_type": "expense", "reference_type": "receipt",
                   "reference_id": "spend", "currency": "KES",
                   "total_minor": 600, "source_hash": spend_hash,
                   "reconciliation_required": False, "reversal_of": None}
    spend_auth = authorize(auth, venture, "finance:journal:post", spend_scope)
    with pytest.raises(PermissionDenied, match="reserve"):
        journal.post_entry(
            venture, entry_type="expense", reference_type="receipt",
            reference_id="spend", currency="KES", occurred_at=now - 1,
            lines=[{"account_code": "expense", "debit_minor": 600,
                    "credit_minor": 0},
                   {"account_code": "cash", "debit_minor": 0,
                    "credit_minor": 600}], source_evidence=spend_source,
            reconciliation_required=False, authorization_id=spend_auth,
            idempotency_key="spend")
    close_scope = {"currency": "KES", "period": period, "target": "closed"}
    close_auth = authorize(auth, venture, "finance:period:manage", close_scope)
    journal.set_period(
        venture, currency="KES", period=period, target="closed",
        authorization_id=close_auth, idempotency_key="close")
    with pytest.raises(PermissionDenied, match="period"):
        journal.post_entry(
            venture, entry_type="expense", reference_type="receipt",
            reference_id="spend", currency="KES", occurred_at=now - 1,
            lines=[{"account_code": "expense", "debit_minor": 500,
                    "credit_minor": 0},
                   {"account_code": "cash", "debit_minor": 0,
                    "credit_minor": 500}], source_evidence=spend_source,
            reconciliation_required=False, authorization_id=spend_auth,
            idempotency_key="closed")


def test_posted_rows_are_immutable_and_reversal_is_new_entry():
    op, auth, journal, venture, _, now = ready_world()
    original = post(journal, auth, venture, now)
    entry_id = original["entry"]["entry_id"]
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        op.db.execute(
            "UPDATE financial_journal_entries SET total_minor=1 WHERE entry_id=?",
            (entry_id,))
    op.db.rollback()
    reverse_scope = {"entry_type": "reversal",
                     "reference_type": "journal_entry",
                     "reference_id": entry_id, "currency": "KES",
                     "total_minor": 1000,
                     "source_hash": digest("placeholder"),
                     "reconciliation_required": False,
                     "reversal_of": entry_id}
    # The source hash is derived from the original entry; authorize exact scope.
    original_entry = journal.get_entry(entry_id, venture)
    reversal_source = {"source_kind": "journal_reversal",
                       "source_id": entry_id,
                       "business_reference_type": "journal_entry",
                       "business_reference_id": entry_id,
                       "provenance": "derived_from_posted_entry",
                       "verification_status": "verified_commercial_record",
                       "content_hash": original_entry["request_hash"],
                       "observed_at": original_entry["occurred_at"],
                       "retrieval_time": now}
    import json
    reverse_scope["source_hash"] = hashlib.sha256(json.dumps(
        reversal_source, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode()).hexdigest()
    reverse_auth = authorize(
        auth, venture, "finance:journal:reverse", reverse_scope)
    reversed_result = journal.reverse_entry(
        entry_id, venture, occurred_at=now, reason="synthetic correction",
        authorization_id=reverse_auth, idempotency_key="reverse-1")
    assert reversed_result["entry"]["reversal_of"] == entry_id
    trial = journal.trial_balance(venture, "KES")
    assert trial["debits_minor"] == trial["credits_minor"] == 2000
    cash = next(row for row in trial["accounts"] if row["code"] == "cash")
    assert cash["balance_minor"] == 0
    with pytest.raises(ValueError, match="already has a reversal"):
        journal.reverse_entry(
            entry_id, venture, occurred_at=now,
            reason="second correction", authorization_id=reverse_auth,
            idempotency_key="reverse-2")


def provider_record(journal, auth, venture, now, *, amount=1000,
                    reference="order-1", key="provider-1",
                    external_reference=None):
    payload = {"provider_id": "synthetic-bank",
               "statement_id_hash": digest("statement-1"),
               "external_reference_hash": digest(external_reference or key),
               "business_reference_type": "outcome_order",
               "business_reference_id": reference,
               "account_code": "cash", "direction": "inbound",
               "amount_minor": amount, "currency": "KES",
               "occurred_at": now - 2, "retrieved_at": now - 1,
               "evidence_hash": digest("statement-bytes" + key),
               "verification_status": "reported_by_provider"}
    import json
    record_hash = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode()).hexdigest()
    scope = {"provider_id": "synthetic-bank",
             "statement_id_hash": payload["statement_id_hash"],
             "record_hash": record_hash}
    aid = authorize(auth, venture, "finance:statement:import", scope)
    return journal.import_provider_record(
        venture, **payload, authorization_id=aid, idempotency_key=key)


def test_exact_three_way_reconciliation_and_duplicate_protection():
    _, auth, journal, venture, _, now = ready_world()
    entry = post(journal, auth, venture, now)["entry"]
    provider = provider_record(journal, auth, venture, now)["provider_record"]
    scope = {"provider_record_id": provider["provider_record_id"],
             "entry_id": entry["entry_id"]}
    aid = authorize(auth, venture, "finance:reconcile", scope)
    matched = journal.reconcile(
        provider["provider_record_id"], entry["entry_id"], venture,
        authorization_id=aid, idempotency_key="reconcile-1")
    replay = journal.reconcile(
        provider["provider_record_id"], entry["entry_id"], venture,
        authorization_id=aid, idempotency_key="reconcile-1")
    assert matched["reconciliation"]["status"] == "matched"
    assert matched["reconciliation"]["reason"] == "exact_three_way_match"
    assert replay["replayed"] is True
    assert journal.reconciliation_queue(venture) == {
        "unreconciled_entries": [], "pending_provider_records": [],
        "exceptions": []}
    with pytest.raises(ValueError, match="duplicate|conflicting"):
        provider_record(journal, auth, venture, now, key="provider-duplicate",
                        external_reference="provider-1")


def test_mismatch_is_preserved_in_exception_queue_not_forced_matched():
    _, auth, journal, venture, _, now = ready_world()
    entry = post(journal, auth, venture, now)["entry"]
    provider = provider_record(
        journal, auth, venture, now, amount=999, key="mismatch")[
            "provider_record"]
    scope = {"provider_record_id": provider["provider_record_id"],
             "entry_id": entry["entry_id"]}
    aid = authorize(auth, venture, "finance:reconcile", scope)
    result = journal.reconcile(
        provider["provider_record_id"], entry["entry_id"], venture,
        authorization_id=aid, idempotency_key="reconcile-mismatch")
    assert result["reconciliation"]["status"] == "exception"
    assert "inbound_amount_mismatch" in result["reconciliation"]["reason"]
    queue = journal.reconciliation_queue(venture)
    assert len(queue["exceptions"]) == 1
    assert journal.verify(venture)["exception_count"] == 1


def test_period_close_waits_for_required_reconciliation():
    _, auth, journal, venture, _, now = ready_world()
    entry = post(journal, auth, venture, now)["entry"]
    period = time.strftime("%Y-%m", time.gmtime(now))
    close_scope = {"currency": "KES", "period": period, "target": "closed"}
    close_auth = authorize(auth, venture, "finance:period:manage", close_scope)
    with pytest.raises(PermissionDenied, match="unresolved reconciliation"):
        journal.set_period(
            venture, currency="KES", period=period, target="closed",
            authorization_id=close_auth, idempotency_key="close-unresolved")
    provider = provider_record(
        journal, auth, venture, now, key="close-provider")["provider_record"]
    reconcile_scope = {
        "provider_record_id": provider["provider_record_id"],
        "entry_id": entry["entry_id"]}
    reconcile_auth = authorize(
        auth, venture, "finance:reconcile", reconcile_scope)
    journal.reconcile(
        provider["provider_record_id"], entry["entry_id"], venture,
        authorization_id=reconcile_auth, idempotency_key="close-reconcile")
    closed = journal.set_period(
        venture, currency="KES", period=period, target="closed",
        authorization_id=close_auth, idempotency_key="close-resolved")
    assert closed["period"]["status"] == "closed"


def test_one_entry_cannot_absorb_two_provider_records():
    _, auth, journal, venture, _, now = ready_world()
    entry = post(journal, auth, venture, now)["entry"]
    first = provider_record(
        journal, auth, venture, now, key="provider-a")["provider_record"]
    first_scope = {"provider_record_id": first["provider_record_id"],
                   "entry_id": entry["entry_id"]}
    first_auth = authorize(auth, venture, "finance:reconcile", first_scope)
    journal.reconcile(
        first["provider_record_id"], entry["entry_id"], venture,
        authorization_id=first_auth, idempotency_key="match-a")
    second = provider_record(
        journal, auth, venture, now, key="provider-b")["provider_record"]
    second_scope = {"provider_record_id": second["provider_record_id"],
                    "entry_id": entry["entry_id"]}
    second_auth = authorize(auth, venture, "finance:reconcile", second_scope)
    with pytest.raises(ValueError, match="already reconciled"):
        journal.reconcile(
            second["provider_record_id"], entry["entry_id"], venture,
            authorization_id=second_auth, idempotency_key="match-b")


def test_revoked_authority_blocks_mutation_but_exact_replay_is_read_only():
    _, auth, journal, venture, _, now = ready_world()
    posted = post(journal, auth, venture, now, key="replay-auth")
    authorization_id = posted["entry"]["authorization_id"]
    auth.revoke(authorization_id)
    replay = post(journal, auth, venture, now, key="replay-auth")
    assert replay["replayed"] is True
    with pytest.raises(PermissionDenied, match="revoked"):
        # Same receipt cannot authorize a distinct mutation.
        journal.post_entry(
            venture, entry_type="customer_payment",
            reference_type="outcome_order", reference_id="order-1",
            currency="KES", occurred_at=now - 2,
            lines=[{"account_code": "cash", "debit_minor": 1000,
                    "credit_minor": 0},
                   {"account_code": "revenue", "debit_minor": 0,
                    "credit_minor": 1000}],
            source_evidence=source(now, "new", "outcome_order", "order-1"),
            reconciliation_required=True,
            authorization_id=authorization_id, idempotency_key="new-entry")
