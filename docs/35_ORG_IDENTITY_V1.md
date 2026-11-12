# Org identity v1

Contract: `org-identity-v1`. Status: implemented as a directory;
explicitly **not** an enforcement or policy layer.

## Scope

The smallest honest piece of the Stage-3/4 "organization identity,
roles and policy" service (`docs/21` §11): an operator-maintained
directory recording which organizations exist, their member aliases
with roles, and the ventures each org spans.

```text
operator -> OrgDirectory (JSON or in-memory)
             orgs: members{alias: role}, ventures[]
             role_of() / orgs_for_venture()  (informational reads)
```

## Records

- Org: slug `org_id`, name, creator, members map, venture list.
- Roles: `owner | admin | member | viewer` — a recorded label only.

## Rules

1. Only `by="operator"` mutates; every mutation emits a hash-chained
   kernel event when an Operator is bound.
2. `role_of` reports what was recorded — permission decisions remain
   kernel-side; this module authorizes nothing (`authorizes:false`
   structural in spirit and doc).
3. Last-owner removal is refused; malformed orgs fail closed on load
   into `load_report`.
4. Read-only queries: `get`, `list`, `members`, `role_of`,
   `orgs_for_venture`.

## Non-goals

- No authentication, federation, SSO, billing, or enforcement.
- No policy engine — role→permission mapping is future work gated on
  real org usage.
