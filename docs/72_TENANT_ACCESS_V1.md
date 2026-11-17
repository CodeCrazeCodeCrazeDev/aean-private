# Kernel tenant access v1

**Status:** implemented and synthetically tested local enforcement prototype.

**Protocol:** `tenant-access-v1`

**Authority:** this component does not authenticate people, create accounts,
grant external access, or qualify AEAN for production.

## Decision

AEAN now has one canonical local organization boundary inside the Kernel
database. A protected action on an owned venture must pass both existing
Kernel permission checks and all of these tenant checks:

1. the venture has one active, immutable organization binding;
2. the organization is active;
3. the acting principal has an active, unexpired membership;
4. the organization has an exact policy for the requested action class; and
5. the membership role meets both the policy level and the action's requested
   level.

Any failed check denies the action and records a Kernel audit event. A released
venture binding stays present and denied; it cannot silently become an
unowned legacy venture or be rebound to another organization.

```text
principal alias + action + venture
              |
              v
     Kernel permission check
              |
              v
  venture -> organization binding ---- released? -> DENY
              |
              v
       organization active? -------- suspended? -> DENY
              |
              v
 active, unexpired membership ------- foreign? -> DENY
              |
              v
 exact action policy + role level --- missing/low? -> DENY
              |
              v
       bounded Kernel operation
```

The older JSON organization and role-policy directories remain useful as
legacy intake or display artifacts. They are not the enforcement source. The
Kernel tables are authoritative for local tenant decisions.

## Canonical records

| Record | Meaning |
|---|---|
| `tenant_organizations` | Organization name and active/suspended state |
| `tenant_principals` | Opaque local principal alias; not an authenticated account |
| `tenant_memberships` | Organization, role, status, expiry and version |
| `tenant_venture_ownership` | Single permanent venture-to-organization binding and release state |
| `tenant_action_policies` | Exact action class, minimum role level and data class |
| `tenant_mutation_requests` | Payload-bound idempotency result for organization mutations |
| `tenant_settings` | `legacy_optional` or `strict` migration mode |

Role levels are `viewer=0`, `member=1`, `admin=2`, and `owner=3`. The last
active owner cannot be revoked or demoted. Organization suspension, membership
revocation and membership expiry take effect on the next Kernel check.

## Interfaces

`ops/tenant_access.py` provides organization creation, membership add/change/
revoke, organization suspension/reactivation, policy updates, venture binding/
release, scoped organization views, decisions and verification.

`Operator.require(...)` automatically invokes the tenant guard after its
normal permission check. `Operator.execute_tool(...)` rechecks tenant access
under the execution reservation lock and checks it again after the side effect.
If access changes during a call, the receipt is retained as
`completed_after_revocation`; AEAN does not hide an effect that may already
have occurred.

`scripts/tenant_access.py` exposes operator commands for the lifecycle and
read-only decisions. All mutation results state `authorizes: false`: recording
an organization or policy does not grant money movement, legal clearance,
provider access or managed identity.

## Migration modes

- `legacy_optional` permits an unowned legacy venture to continue using the
  old Kernel permission model. This exists only to avoid silently breaking
  existing local research records.
- `strict` denies every unowned venture. Strict mode is required before any
  external account or multi-tenant deployment is considered.
- Once a venture has ever been bound, both modes enforce the binding. Release
  never falls back to legacy access.

## Verified behavior

The synthetic suite covers:

- same-organization membership and exact-policy success;
- foreign-principal, missing-policy and insufficient-role denial;
- immediate revocation, expiry and organization-suspension denial;
- last-owner protection;
- payload-bound mutation idempotency;
- immutable binding, release denial and rebind/hijack rejection;
- strict-mode denial of unowned ventures;
- restricted organization views; and
- execution-time recheck plus auditable completion after revocation.

These tests establish local software behavior only. They do not establish
production isolation or the identity of any real user or organization.

## Known gaps and next gate

Production qualification remains **false** because:

- principal identifiers are aliases, not managed authentication;
- there is no secure session, MFA, account recovery or verified organization
  ownership process;
- entitlement, financial, order, selection, approval, authorization and
  marketplace-aggregate reads now call the canonical guard; approval and
  authorization mutations are also tenant-gated, but the executable inventory
  still finds 163 expanded-inventory database surfaces without a directly visible
  guard;
- SQLite has no production row-level-security boundary here;
- backup, export, cache and derived-summary isolation need end-to-end tests;
- administrative separation and independent security testing are absent.

The inventory and bounded migrations are recorded in
`docs/73_TENANT_DATA_SURFACE_V1.md`. The contact bridge is now implemented and
measured in `docs/74_TENANT_CONTACTS_V1.md`. Research/evidence, report/export
and registered correction/deletion paths are now covered by the bounded
`tenant-research-evidence-v1` migration in
`docs/75_TENANT_RESEARCH_EVIDENCE_V1.md`. The next migration must cover
backup/restore, cached exports, analytics and lifecycle projections, then
continue through the remaining inventoried surfaces with zero disclosures or
unauthorized mutations. Managed identity and production RLS can be selected
only after application-layer coverage is explicit and tested.
