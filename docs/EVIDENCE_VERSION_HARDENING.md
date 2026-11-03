# Evidence version hardening — 2 November 2026

This follow-up preserves the safeguards already described in
[EVIDENCE_CHAIN_PROTECTIONS.md](EVIDENCE_CHAIN_PROTECTIONS.md). On entry, the
focused evidence-chain, business-decision, commercial and operator suites
passed 331 tests. The older audit failures should not be described as still
present without retesting: many had already been repaired in the working tree.

Eight additional regression cases reproduced gaps in review versions, memory
dependencies, research freshness, privacy and evaluation isolation before the
changes below. Positive and negative integration checks also cover rejection
after source deletion, legitimate retrieval, unrelated research, synthetic
commercial receipts and legacy review migration.

## Changes in this follow-up

| Boundary | Behaviour now enforced |
|---|---|
| Source → review | A supported review records a SHA-256 fingerprint of the owned artifact versions, report author and supplied confidence. A changed excerpt, locator, timestamp, artifact hash or report metadata needs a fresh review. Rejection remains possible after source deletion. |
| Review → research / execution / commercial results | These paths share the same current-review check. Recomputing an artifact hash after editing it cannot preserve the old review. A status label alone is insufficient. |
| Memory → task | Binding freezes fingerprints of every registered premise and dependency edge under the execution reservation lock. Added premises or changed content invalidate the old binding; retrieval counters do not. |
| Research → deliverable | A brief freezes the contract, linked claims, source versions, latest reviews, hypothesis board, challenges, replication records and external-search summary. A changed support source makes it stale even if the verdict remains supported. Unrelated contracts do not. Version changes during synthesis prevent saving a mixed-version brief. |
| Privacy → belief view | Belief promotion checks ownership, current premises and the requested clearance before returning claim content. Default clearance is internal. |
| Privacy → deletion manifest | Scoped deletion reports only artifact locations belonging to the deleted memories' venture. Explicit unscoped operator maintenance retains its documented global view. |
| Evaluation → later releases | A previously declared development case cannot become a fresh held-out case in the same release scope. Previously used holdouts remain excluded. |

New task bindings store IDs and fingerprints rather than duplicate source
excerpts or private artifact locators. The original material stays in its
registered store. This reduces extra copies; it does not erase existing exports
or backups.

## Compatibility

`verifications.context_hash` is an additive, nullable migration. Existing review
rows remain historical records. Rows without a source-version fingerprint must
receive a fresh review before serving as current reviewed evidence. No migration
invents that review. Existing real-owner journals were not opened for mutation
by this follow-up.

Old evidence-bound tasks without a frozen memory-graph snapshot fail closed and
need a new reviewed task. Old research briefs with verdict-only snapshots are
treated as stale. New checks do not grant a tool permission, owner consent,
spending authorization or deployment authority.

`MemorySystem.promote_to_belief(id, clearance='internal')` accepts explicit higher
clearance for an authorized runtime caller. Clearance strings and the operator
label are not an authentication system: the local runtime must keep privileged
APIs and direct database access away from untrusted workers.

## What remains bounded

Source fingerprints identify reviewed versions; they do not prove authenticity,
independence, causal explanations or market demand. Research-origin attribution,
review time and operating constraints are reported records whose substance still
requires checking. The prose constraint recognizer is deliberately narrow.

The existing zero-spending commercial and callback protocols remain manual.
Delayed outcomes, expired constraints, review capacity and source corrections
can stop further actions. An already admitted external side effect cannot be
undone by this local code. No external adapters were enabled.

Several legacy components still require a dedicated venture database. Registered
dependencies are checked; arbitrary undeclared dependencies cannot be inferred.
Self-improvement rollback still rehearses a local version pointer, not a deployed
system. No owner consent, human review, real outcomes, training, spending or
general entrepreneurial ability is established by the synthetic checks.
