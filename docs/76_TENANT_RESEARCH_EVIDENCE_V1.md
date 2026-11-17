# Tenant research and evidence v1

**Status:** bounded organization isolation implemented and synthetically
tested for Kernel evidence, research contracts, hypothesis records, memory,
correction, deletion and derived research exports. Production isolation is
false.

**Protocol:** `tenant-data-surface-v1` (research/evidence migration stage)

## Contract

Every owned-venture research operation now carries an explicit principal. The
tenant layer maps it to these exact policies:

```text
data:research:read   inspect reports, artifacts, memories and research state
research:write       acquire/store evidence and mutate research state
research:correct     invalidate or supersede evidence and memory
research:delete      purge registered memory and derivatives
research:export      synthesize a derived research deliverable
```

Legacy databases retain their single-operator behavior only while the tenant
tables are absent. Once the tenant layer exists, a missing principal, foreign
principal, expired/revoked membership, inactive organization, released
ownership, absent policy or insufficient role fails closed. Unscoped memory
access is rejected rather than becoming an operator-wide tenant query.

## Enforced surfaces

The Kernel now reauthorizes artifact storage/read, report submission,
verification, commit, report-pool reads, evidence bundles and frozen evidence
snapshots. `MemorySystem` binds memories, procedures, prospective reminders
and consolidations to a numeric venture. Its reads, writes, corrections,
deletions and exports recheck the principal. `ResearchEngine` does the same for
contracts, hypotheses, attacks, replications, policy outcomes, invalidation
and synthesis. `ResearchSystem` passes one principal to the composed memory
and research engines and guards every public orchestration entry point.

Auxiliary research commands accept `--actor`. Software-selection,
commercial-readiness and outcome-order services pass their already authorized
actor into evidence verification instead of using an implicit global reader.
Execution-time evidence checks use the executing agent. Successful read audit
events contain only action class, organization and role; claim text, source
excerpts and identifiers are not duplicated into those events.

## Correction, deletion and derived outputs

An explicit correction deprecates the premise and registered dependents,
creates a reported replacement and leaves the old lineage intact. A frozen
task snapshot no longer validates after any premise in its graph changes.
Deletion removes the registered memory graph for that venture and reports
external artifact locators that still require operator-managed removal; it
does not falsely claim those external copies were erased.

Research report invalidation marks only deliverables belonging to the same
venture. `ResearchEngine.is_stale()` now respects the explicit stale marker as
well as dependency-digest drift. Foreign reports cannot be linked into a
hypothesis or included in synthesis.

## Brain fault isolation

`aean.__init__` now lazily loads public components. Importing the deterministic
evidence controller, Outcome Package contracts, outcome orders or marketplace
screens does not initialize Torch or the experimental neural backbone. A
missing model runtime therefore does not take down these commerce paths. This
is a local import-boundary result, not a production availability or disaster-
recovery qualification.

## Measured synthetic result

Fresh organization-A/organization-B cases establish:

- same-organization memory, reports, artifacts and exports are readable;
- foreign, missing and revoked principals are denied before data is returned;
- unscoped tenant memory is denied;
- raw artifact/report writes cannot use a foreign worker identity;
- correction and deletion cannot cross venture ownership;
- a correction invalidates a frozen premise graph and derived conclusion;
- a foreign report cannot enter a hypothesis or synthesized deliverable;
- foreign attack and research-policy outcome mutations are denied;
- access audit events contain metadata only; and
- the Kernel event chain remains valid.

`tests/test_tenant_research.py`: **5 passed**. Brain/commerce import isolation:
`tests/test_brain_fault_isolation.py`: **2 passed**. The combined tenant,
evidence, research and commerce regression receipts are recorded in the
program status for this stage.

The expanded static inventory measured on 2026-11-16 reports 308 candidate
surfaces, 157 with a visible guard and 151 without one. It pins 37 direct
reads, four guarded delegations and 33 protected mutations/actions. The
scanner is a drift alarm, not proof of control-flow dominance or database
isolation. It reports `complete_query_coverage:false` and
`production_isolation_qualified:false`.

## Remaining limits and next gate

- Managed authentication, session recovery, production database RLS/object
  controls and independent penetration testing are absent.
- Backup/restore, cached exports, analytics, lifecycle projections and the
  remaining 151 inventoried surfaces are not completely tenant-qualified.
- Some legacy modules remain safe only because tenant mode fails closed; they
  still need explicit principal propagation before they are usable by
  external accounts.
- Neural runtime independence is proven only for import and tested local
  commerce paths, not process, host or production fault isolation.

Therefore AR-006, MKT-01 and SGC-01 remain open. Paid commerce, external
accounts, production readiness and scale remain unauthorized.
