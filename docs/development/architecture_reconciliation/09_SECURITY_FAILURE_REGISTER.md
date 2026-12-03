# Security and failure register (AEAN-ARQ-001 consolidated)

Consolidated 2026-12-03 from gate evidence, regression classification and
branch review. Ordered by severity.

## Open security-relevant items

1. **Unmarked-drift undetectability** [MEASURED]: no tested observable
   statistic detects unmarked dynamics drift under a compensating policy.
   Mitigation is outcome-side control only (prediction-outcome pairing,
   reopen_on_outcome, periodic revalidation, operator takeover).
   Residual risk: accepted-by-design, documented in direction file.
2. **Missing artifact provenance** [MEASURED regression 02B]: 15+4 test
   failures from absent artifacts (tokenizer, checkpoints, corpora).
   Security relevance: verification claims depending on those artifacts
   are unverifiable in fresh checkouts — reproduction debt.
3. **Document-contract divergence** [MEASURED 02B]: 8 regression
   failures = two unsynchronized contract lines. Governance relevance:
   test-enforced claims differ per branch — integration must pick one
   authority per contract.

## Closed/verified controls (pinned-candidate evidence)

- zero unauthorized protected actions across 20/20 lifecycle scenarios
- zero cross-venture disclosures in evidence-adjustment suite (13/13)
- duplicate side-effect prevention verified in lifecycle gate predicates
- unknown external-effect handling verified (fail-closed abstain paths)
- recovery/receipt integrity: durable SQLite cursors, resumable runs
- no automatic promotion anywhere (uniform invariant, all scenarios)
- intelligence router fails closed on unknown task class / no eligible
  provider (Phase-3 verification)
- Qwen retired with receipts frozen; no unvetted model restoration path

## Negative results preserved (anti-repeat register)

- ensemble action voting: actively harmful (worse than worst member)
- depth-3 search / sims scaling / recovery-data training: all rejected
  at powered measurement
- neural WM as state forecaster: dominated by persistence (0.30-0.49 vs
  0.08-0.14 bin miss)
- uncertainty-gated search: no effect (measured)
