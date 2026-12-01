# ADR 2026-12-01 — business-state ownership boundary

## Status

Accepted as an explicit architectural boundary. The donor lifecycle-projection patch remains rejected. A bounded v1 kernel-SQLite owner has since been implemented under the operator-accepted contract; see the addendum. No production-qualified or operationally integrated business-state capability is claimed.

## Context

The donor branch proposed `ops/business_state.py` as a canonical owner. Review found that the proposed record materializes the venture lifecycle *position projection* into a versioned kernel artifact. It does not own or reconcile the economic business state required by the architecture: cash, obligations, customers, inventory, capacity, participants, commitments and operational constraints. The same donor patch also removed semantic ledger validation from canonical ownership audit behavior.

## Decision

Reject the donor business-state patch for this integration. Preserve the active branch's stronger semantic audit and keep `canonical_ownership_complete:false` until a real authoritative owner is designed and implemented.

## Consequences

- UCR remains only partially qualified; full program advancement is `HOLD_FOR_EVIDENCE`.
- No forecast, learning or executive component may treat the lifecycle projection as business-state truth.
- A future implementation must define record ownership, migration/backfill behavior, semantic invariants, temporal validity, failure recovery and cross-store reconciliation before any claim of closure.

## Next bounded task

The contract design, smallest owner implementation and bounded source-reader integration review are complete. The next bounded task is not backfill or production use. It is a separately reviewed normalization-policy design for automatic economic reduction and broader logical-source coverage, followed by explicit crash/cross-store recovery qualification if the operator chooses to open that gate. No autonomous writer expansion, migration/backfill or operational reliance is implied.

## Implementation addendum — bounded v1 owner

The operator accepted the six v1 contract decisions on 2026-12-01. The implementation is `ops/business_state.py`, registered as `sqlite:kernel.business_state` in `ops/canonical_ownership.py` for versioned normalized venture economic/operating state assertions only. The semantic gate is `tests/test_business_state_contract.py`.

This addendum does not reverse the rejection of the donor lifecycle-projection patch and does not close migration/backfill, production qualification, cross-store atomicity, real-source operational integration, multi-currency representation, autonomous writing or external-action authority. `canonical_ownership_complete` remains false because forecast, observation and capability ownership gaps remain.

## Integration-review addendum — bounded real source readers

`ops/business_state_sources.py` now supplies explicit read-only real source-state resolution for selected physical kernel-SQLite, kernel-artifact and venture-JSONL records. `ops/business_state.py` requires such a reader, rejects stale/corrected/superseded source tips on new writes, and reconciles the full payload evidence union at current-read time. The integration regression covers kernel tip staleness, journal reversal, JSONL correction, append-only recovery, unsupported/cross-venture failure and corrupted-ledger failure.

This is still not operational integration of economic truth. The owner and reader do not automatically calculate accounting balances or other normalized values; callers supply those assertions and derivation claims. Many logical source kinds deliberately fail closed because they have no authoritative physical resolver. The addendum does not close migration/backfill, cross-store atomicity, crash-recovery qualification, production use, autonomous writing, external action or canonical ownership completeness.
