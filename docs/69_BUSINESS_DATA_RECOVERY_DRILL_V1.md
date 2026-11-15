# Business-data recovery drill v1

Date: 2026-11-15. Contract: `business-recovery-drill-v1`.

AEAN now has a bounded local recovery control for its three declared store
families. `ops/recovery.py` accepts an explicit inventory, requires the existing
store-consistency audit to pass, uses SQLite's online backup API for the Kernel,
checks that JSON/JSONL inputs did not change while copied, and creates a new
AES-256-GCM authenticated archive. The passphrase is requested privately by
`python -m scripts.recovery_drill`; it is never accepted as a command-line
argument or written to a receipt.

Restore is allowed only into a path that does not exist. Files are decrypted
into a temporary staging directory, matched exactly to the signed inventory,
hash-checked, and passed through the store-consistency verifier before the
directory is published. Wrong passphrases, changed ciphertext, unsafe archive
paths, excessive KDF work, undeclared or oversized members, invalid chains,
duplicate stores and existing targets fail closed without publishing a partial
restore. A separate SQLite probe applies a schema change
inside a transaction, rolls it back, and verifies the logical schema hash.

Receipts measure the local snapshot window as an RPO proxy and the isolated
restore duration as RTO. Objectives are supplied by the operator or test; they
are not approved production objectives. The control does not provide a backup
schedule, off-site copy, key management, backup retention/erasure, cross-store
atomic snapshot, full application migration, service failover, communications
plan or independent recovery review. It therefore partially mitigates AR-017
and SGC-04 but does not close either finding or qualify production recovery.

Executable checks: `tests/test_recovery.py`. All fixtures are local and
synthetic. No external action, deployment, customer data or spending occurs.
