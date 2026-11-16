# Tenant data surface v1

**Status:** first sensitive-read migration implemented and synthetically
tested; complete application coverage and production isolation are false.

**Protocol:** `tenant-data-surface-v1`

## Hypothesis and acceptance rule

Hypothesis: binding a venture to an organization is insufficient unless every
tenant-bearing data entry point also checks the acting principal immediately
before reading or writing. The first bounded migration targets the records with
the clearest customer, commercial or financial impact:

- subscriptions, licenses and entitlements;
- financial accounts, entries, balances and reconciliation queues;
- Outcome Package order replay and the operator order screen; and
- software-selection customer cases, evidence and recommendations.

Acceptance requires the same-organization reader to see only its venture,
foreign/missing/revoked principals to receive no record, successful sensitive
reads to produce a metadata-only Kernel event, the Kernel event chain to remain
valid, and the static inventory to keep production qualification false while
unmigrated surfaces remain.

## Canonical read gate

`Operator.require_tenant_read(venture_id, principal_id, data_class)` maps the
request to one exact action policy:

```text
data:entitlement:read
data:financial:read
data:order:read
data:selection:read
```

The gate reuses `tenant-access-v1`: active ownership, organization,
membership, expiry, exact policy and role are checked. An authorized read
attempt on an owned venture appends `tenant_read_authorized` with only action class,
organization and role. Query results, customer identifiers and financial
values are not copied into that audit event. Denials retain the existing
`tenant_access_denied` event.

The operator CLIs now pass their explicit `--actor`. The authenticated local
cockpit passes the signed session's `operator` principal to the software-
selection and outcome-order screens. This remains a single-operator local
session, not production authentication.

## Runtime result

Fresh in-memory organization A and B fixtures contain distinct entitlement,
financial-account, order and software-selection records. Tests establish:

- Alice reads only A and Bob reads only B;
- a missing principal, unknown principal and Bob-as-foreign-reader are denied
  on all four service families before a record is returned;
- membership revocation blocks all four families immediately;
- allowed-read audit records contain no customer or result payload; and
- the Kernel event chain remains valid.

These are synthetic application tests. They are not an independent
penetration test, managed-IAM test or database-RLS test.

## Executable surface inventory

`ops/tenant_surface.py` parses Python under `ops/`, `scripts/` and `cockpit/`.
It inventories functions with venture-like database access, records locally
visible guard calls, and pins twelve direct high-impact read gates plus the
order screen's guarded delegation. `scripts/tenant_surface.py verify` fails if
one of those required guards or paths disappears.

As measured on 2026-11-16:

- 220 candidate venture-related database surfaces were found;
- 60 contained some visible Kernel/tenant guard call;
- 160 had no directly visible guard call;
- all 12 required sensitive reads and the one delegated screen were present;
- `complete_query_coverage` was false; and
- `production_isolation_qualified` was false.

The scanner intentionally over-approximates. It includes private helpers,
schema setup, synthetic experiment scripts and functions guarded by their
caller. A visible call also cannot prove control-flow dominance or correct
runtime identity. The inventory is therefore a migration ledger and drift
alarm, not a security proof.

## Remaining gate

Migrate and test the remaining externally reachable surfaces in risk order:

1. approval, authorization, customer/contact and cockpit aggregate reads;
2. research/evidence, reports, exports and derived summaries;
3. correction, deletion, backup and restore paths;
4. analytics, weekly reports and lifecycle projections; and
5. all tenant-bearing writes that do not already enter through
   `Operator.require(...)`.

Before external accounts, replace local aliases with managed authentication,
bind sessions to verified principals, enable strict mode, add production
row/object controls, test cache/export/backup isolation, and obtain an
independent security assessment. Until then MKT-01, SGC-01 and AR-006 remain
open and commerce/scale flags remain false.
