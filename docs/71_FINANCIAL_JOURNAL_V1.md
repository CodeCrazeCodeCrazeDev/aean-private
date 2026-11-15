# D07/D11 — Local financial journal and reconciliation v1

**Status:** implemented and tested local synthetic prototype; not a payment
system, bank ledger, tax record or production accounting qualification.

**Protocol:** `financial-journal-v1`

**Implementation:** `ops/financial_journal.py`

**Operator interface:** `scripts/financial_journal.py`

**Authority:** zero new spending; live payment, refund and provider access are
disabled.

## Purpose and boundary

AEAN previously held commercial observations and settlement candidates but no
balanced accounting record. This module adds a Brain-independent journal to the
Kernel database. It does not convert a settlement candidate into payment, call
a provider, import real financial data, or establish that any synthetic record
is true.

All amounts are integer minor units. Currency is explicit and entries cannot
mix currencies. A model answer, worker agreement, citation or simulation cannot
authorize a posting.

## Records and invariants

The prototype owns:

- a venture-scoped chart of accounts with optional asset reserve floors;
- explicit open and irreversibly closed posting periods;
- balanced journal entries and lines;
- operator-recorded provider-statement records;
- matched or exception reconciliation records.

Each protected mutation requires both a Kernel permission and a current
`AuthorizationLedger` receipt whose scope matches the exact account, period,
entry, statement record or reconciliation payload. Idempotency keys bind to a
canonical request hash.

Posted entries and lines are append-only. SQLite triggers reject update and
delete operations. Corrections use a new entry that swaps the original debits
and credits and names `reversal_of`; a posted entry can be reversed only once.

```text
authorized source evidence
        |
        v
open period -> balanced entry -> immutable lines -> trial balance
                         |
operator-recorded provider statement
                         |
                         v
 provider record + entry + business reference
             exact match / exception queue
```

## Reconciliation

The three-way check requires:

1. the source evidence, provider record and journal entry bind the same business
   reference;
2. the provider record and journal entry belong to the same venture;
3. currency matches;
4. the named provider account exists on the entry;
5. inbound amount equals its debit or outbound amount equals its credit.

Disagreement is preserved as an immutable exception. It is never forced into a
match, silently rounded or retried as a new payment. Duplicate provider
references are rejected. Recorded provider evidence remains untrusted input;
the current suite uses synthetic fixtures only.

A period cannot close while any entry marked reconciliation-required lacks a
matched record. One journal entry cannot absorb two provider records; late or
duplicate evidence remains pending for operator investigation.

## Verification performed

The focused tests cover:

- balanced integer-minor-unit posting and exact replay;
- unbalanced, float, invalid-currency and authorization-scope rejection;
- venture isolation and expired/revoked authority;
- asset reserve floors and closed periods;
- direct update rejection and correction by reversal;
- exact provider/journal/business-reference matching;
- duplicate provider records and mismatch exception preservation;
- unresolved-item period-close blocking and one-to-one reconciliation;
- trial-balance and Kernel event-chain integrity.

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python -m pytest tests/test_financial_journal.py -q -p no:cacheprovider
python -m scripts.financial_journal --help
```

## Remaining gates

MKT-03, SGC-03 and AR-007 remain open. Live commerce still requires:

- executed commercial rights and applicable legal/tax/accounting decisions;
- approved merchant/payment and statement providers;
- provider request idempotency, unknown-effect handling and signed receipts;
- independent chart-of-accounts, posting-policy and reconciliation review;
- production identity, tenant isolation and separate financial roles;
- a production-separated financial database and managed secrets;
- backup, restore, migration, rollback and incident qualification;
- real statement, refund, fee, tax and chargeback scenarios;
- real delivery minutes and independently reviewed unit economics.

Until those gates pass, `financial_integrity_qualified`,
`paid_commerce_authorized` and `scale_authorized` remain false.
