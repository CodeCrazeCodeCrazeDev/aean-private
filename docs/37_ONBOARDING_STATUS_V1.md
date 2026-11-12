# Onboarding status v1

Contract: `onboarding-status-v1`. Status: implemented as a derived
rollup; explicitly **not** an onboarding workflow or state machine.

## Scope

`ops/onboarding.py::onboarding_status(packages, orgs)` answers "where
does each expert stand in the marketplace lifecycle?" for the
operator recruiting vendors — the binding constraint on the pilot is
consenting experts, so this view exists to make that pipeline visible.

Per `expert_id` (from package entries):

- `packages_total`, `by_state` histogram, `listed` count,
  `stale_listed` count (listed versions with invalidated evidence)
- `furthest_stage` — the deepest lifecycle state reached
- `orgs` — org memberships where a member alias exactly matches the
  expert_id (a hint, never an identity proof)
- `blockers` — derived hints: `no_packages`, `nothing_listed`,
  `stale_evidence_on_listed`

Top level: `sources` (which registries were bound), `experts_total`,
`advisory_only: true`, `mutates: false`, `authorizes: false`.

## Honesty rules

1. Pure derivation — it records nothing and advances nothing;
   onboarding actions stay operator-side.
2. Org joins are exact-alias matches reported as hints; they are not
   identity verification.
3. `stale_listed` counts listed versions whose evidence deps are
   invalidated — the same staleness `package-search-v1` gates on.
