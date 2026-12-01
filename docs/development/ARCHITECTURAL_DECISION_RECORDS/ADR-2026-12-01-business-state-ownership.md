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

The contract design and smallest owner implementation are complete. The next bounded task is evidence-gated qualification and integration review: connect real authoritative source readers without migration, test crash/failure recovery honestly, update the UCR qualification evidence, and only then consider a separately reviewed backfill or operational-use protocol. No autonomous writer expansion is implied.

## Implementation addendum — bounded v1 owner

The operator accepted the six v1 contract decisions on 2026-12-01. The implementation is `ops/business_state.py`, registered as `sqlite:kernel.business_state` in `ops/canonical_ownership.py` for versioned normalized venture economic/operating state assertions only. The semantic gate is `tests/test_business_state_contract.py`.

This addendum does not reverse the rejection of the donor lifecycle-projection patch and does not close migration/backfill, production qualification, cross-store atomicity, real-source operational integration, multi-currency representation, autonomous writing or external-action authority. `canonical_ownership_complete` remains false because forecast, observation and capability ownership gaps remain.
