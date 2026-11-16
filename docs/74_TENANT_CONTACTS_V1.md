# Tenant contacts v1

**Status:** bounded local prototype implemented and synthetically tested;
managed identity, production database isolation and independent qualification
remain false.

**Protocol:** `tenant-contacts-v1`

## Problem and boundary

`ContactBook` deliberately stores PII in a separate private SQLite database.
Its original `venture` field is a free-form string and therefore cannot prove
organization ownership. Treating that label as a Kernel venture would permit a
spelling collision or caller-controlled label to cross tenant boundaries.

`TenantContactBridge` adds an explicit one-to-one binding in the Kernel:

```text
private contact venture label -> numeric Kernel venture -> organization owner
```

The binding is never inferred from a venture name. It is immutable, can be
released, and requires an active owned venture plus `contact:bind` at owner
level. Email addresses, names and email hashes are not copied into the Kernel.

## Enforced operations

`TenantContactBook` is a one-venture, one-principal compatibility wrapper over
the private contact database. It rechecks:

- `data:contact:read` for masked lists, eligibility, suppression status and
  alias lookup;
- `contact:add` for manual/CSV/waitlist additions;
- `contact:suppress` for opt-out, bounce and do-not-contact mutations; and
- `contact:resolve` at admin level immediately before an approved send turns
  an alias into an address.

Suppression remains global because an opt-out must win everywhere. A tenant may
not suppress a known foreign contact by raw email or email hash. Adding an
already globally suppressed address remains blocked.

Once tenant ownership tables exist, a missing, released or label-mismatched
contact binding fails closed. Legacy behavior remains only for databases where
the tenant layer does not exist.

## Wired paths

The adapter is used by:

- contact CSV import;
- inbound email and consented waitlist synchronization;
- outreach approval composition;
- approved email execution;
- founder recommendation contact counts; and
- weekly operator contact counts.

`scripts/tenant_contacts.py` binds, releases and verifies the mapping. The
verification report exposes labels and counts only; it does not expose PII.

## Measured result

Fresh two-organization fixtures establish:

- same-organization masked reads and foreign-row hiding;
- address resolution denied below the required role;
- add/suppress label enforcement, including foreign email-hash suppression;
- immediate membership-revocation and binding-release enforcement;
- immutable exact binding and no PII in the Kernel binding table;
- tenant mode refusing unbound labels while true legacy mode remains usable;
- queue -> operator approval -> dry-run execution through the bound contact;
- tenant-bound import, founder view and weekly report; and
- missing bindings blocking outreach before a contact is read.

Nine dedicated tests and 69 affected contact/outreach/report regressions pass.
These are synthetic local tests, not managed-IAM, penetration-test or customer-
benefit evidence.

## Static inventory and remaining gate

The inventory now recognizes instance `venture_id` attributes as scoped
surfaces. As measured on 2026-11-16 it finds 245 candidates, 82 with a directly
visible guard and 163 without one. It pins 23 direct sensitive reads, four
guarded delegations and 11 protected mutations/actions. The larger candidate
count reflects broader scanner coverage plus the new adapter; it is not a
claim that 163 public vulnerabilities exist.

Raw `ContactBook` remains a legacy primitive used by synthetic tests and local
rehearsal. External-account operation still requires managed authentication,
secure sessions/recovery, production row/object controls and independent
assessment. The next application-layer migration is research/evidence,
reports/exports, corrections/deletion and backup/restore paths.
