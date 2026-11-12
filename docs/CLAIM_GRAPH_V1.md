# claim-graph-v1 — shared evidence claims and invalidation

Protocol id: `claim-graph-v1`. Implements the Evidence Claim contract
of `docs/21_UNIVERSAL_AEAN_DESIGN.md` §4.3 and the Stage-1 bullet
"block eligibility on stale/conflicting/deleted dependencies".
Module: `ops/claim_graph.py`. First consumer:
`ops/package_registry.py` (`PackageRegistry(claims=...)`).

## Claim lifecycle

```text
reported -> verified | contradicted | unresolved
unresolved -> verified | contradicted
verified | contradicted | unresolved -> expired | superseded |
                                             retracted | deleted
expired / superseded / retracted / deleted : terminal
```

- Claims are **immutable** once registered — `claim_id` is a slug,
  duplicate registration is an error. A correction is a NEW claim
  registered via `correct()`, which sets `supersedes` and marks the
  antecedent `superseded` in one operator action.
- `retracted` and `deleted` are tombstones, not erasure: the record
  and its history stay (append-only), the status is what invalidates.
- `INVALIDATING = {expired, superseded, retracted, deleted,
  contradicted}` — 21 §4.3 says conclusions depending on superseded /
  retracted / deleted claims become stale and cannot authorize work;
  `contradicted` is included as the "conflicting" case and `expired`
  as the time-bound case.

## Dependency index

`add_dependency(owner_kind, owner_id, claim_id)` records that a
package / work_order / experiment / report relies on a claim.
`dependents_of(claim_id)` returns the blast radius;
`stale_claims(owner_kind, owner_id)` returns that owner's invalidated
dependencies — including **missing** claims (a dependency whose claim
cannot be found fails closed: freshness is unverifiable, so it cannot
authorize).

## Wiring (package-registry-v1)

`PackageRegistry(path, claims=ClaimStore(path))`:

- At the `evidence_qualified` transition, every supplied evidence
  document becomes a `reported_by_source` claim
  (`{package_id}@v{version}:{subject-slug}:{doc-key}`) plus a
  `("package", "{package_id}@v{version}")` dependency. Claim ids are
  version-scoped — a corrected re-list under a new package version
  never collides with the old claims.
- `purchasable()` returns `None` for a listed package whose
  dependencies are invalidated — the same gate `quote()` already
  hits, now with a stale-evidence reason instead of "no listed
  version".
- `staleness(package_id, version)` reports the invalidated
  dependencies for operator diagnosis.
- Remediation is deliberately a **new package version**: a listed
  contract pinned to stale evidence cannot silently ride on a
  correction claim — only a new version re-earns qualification with
  fresh evidence (consistent with "only a new version can change a
  listed contract", 21 §4.1).

## Persistence

JSON document `{"contract": "claim-graph-v1", "claims": {...},
"dependencies": {...}}`. On load every claim is re-validated
(provenance enum, required fields, known status); failures fail closed
to `retracted` with a `catalog-load` history note — an invalid claim
invalidates, it is never trusted.

## Explicit non-goals (v1)

- No automatic expiry timers (`valid_until` is recorded, not
  enforced); no claim content hashing beyond what callers supply.
- Work orders / experiments can register dependencies but nothing
  consumes their staleness yet — packages are the first consumer.
- `ops/memory.py`'s kernel-bound memory links are a separate,
  venture-scoped mechanism; unifying the two graphs is later work.
