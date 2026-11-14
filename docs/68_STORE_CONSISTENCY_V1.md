# Store consistency v1

Date: 2026-11-14. Contract: `store-consistency-v1`.

AEAN currently has three authoritative storage families, not one atomic
enterprise ledger:

| Record family | System of record |
|---|---|
| kernel authority, execution, reports and Outcome Orders | SQLite Kernel |
| venture experiment history | venture-owned hash-chained JSONL |
| legacy marketplace registries | each named JSON registry |
| lifecycle/evidence unions | derived read-only views; never authoritative |

`ops/store_consistency.py` performs a read-only structural audit. It hashes
each supplied file before and after reading, verifies Kernel and venture event
chains, requires a declared catalog contract, rejects duplicate physical stores
or ownership labels, and constructs the existing read-only union view. The CLI
is `python -m scripts.store_consistency`.

This is a partial mitigation for adversarial finding AR-005. It establishes a
declared system of record per current record family and a fail-closed structural
consistency protocol. It does **not** provide semantic cross-store
reconciliation, cross-store atomic commits, crash recovery qualification, or a
tested migration/rollback plan. AR-005 therefore remains open and continues to
block multi-user production and financial commerce.

Executable checks: `tests/test_store_consistency.py` (6). All fixtures are
local and synthetic; no external action, spending or migration occurs.

