# ADR 2026-12-01 — business-state ownership remains open

## Status

Accepted as an explicit open architectural boundary. No unified business-state owner is claimed.

## Context

The donor branch proposed `ops/business_state.py` as a canonical owner. Review found that the proposed record materializes the venture lifecycle *position projection* into a versioned kernel artifact. It does not own or reconcile the economic business state required by the architecture: cash, obligations, customers, inventory, capacity, participants, commitments and operational constraints. The same donor patch also removed semantic ledger validation from canonical ownership audit behavior.

## Decision

Reject the donor business-state patch for this integration. Preserve the active branch's stronger semantic audit and keep `canonical_ownership_complete:false` until a real authoritative owner is designed and implemented.

## Consequences

- UCR remains only partially qualified; full program advancement is `HOLD_FOR_EVIDENCE`.
- No forecast, learning or executive component may treat the lifecycle projection as business-state truth.
- A future implementation must define record ownership, migration/backfill behavior, semantic invariants, temporal validity, failure recovery and cross-store reconciliation before any claim of closure.

## Next bounded task

Design the canonical business-state contract from the typed venture/market/customer/finance/experiment records already present, then implement the smallest owner with failing semantic tests before migration. Operator review is required because this is an architecture-scale ownership decision.
