# Autonomous Economic Intelligence v1

Date: 2026-11-14. Contract: `autonomous-economic-intelligence-v1`.
Machine record: `audit/autonomous_economic_intelligence_v1.json`.
Verifier: `scripts/autonomous_economic_intelligence.py`.
Executable checks: `tests/test_autonomous_economic_intelligence.py`.

## Outcome

This contract names AEAN's target identity — **Autonomous Economic
Intelligence** — and binds it to the code that exists today. It answers one
question: *what is the system we are building toward, and what does the
repository already contain toward it?*

The answer is a five-stage venture lifecycle (`discover → create →
validate → operate → manage`) covering `any_economic_venture`, plus one
first business — the universal software marketplace — at
`stage_2_manual_pilot_pending_consent`.

## What is enforced

- The five lifecycle stages must appear exactly once, in order, each with
  responsibility, required functions, existing implementations, system of
  record, entry/exit gates, known limits, implementation status and
  `real_world_evidence`.
- No stage may claim real-world evidence; every stage reports
  `unmeasured`.
- Every `existing_implementations` and `first_business` path must exist in
  the repository — the contract cannot cite code that is not there.
- `first_business` cannot claim a consenting customer, real transactions,
  an accepted real outcome, payment execution or commerce authority; its
  Stage-1 synthetic exit remains the only passed gate.
- The authority model is invariant: the kernel is independent, cognition
  proposes and the kernel disposes, the AI cannot approve its own work,
  autonomy is per action class, external actions require operator
  approval, ownership/consent/permission are rechecked at execution,
  budgets reserve atomically, side effects are idempotent and receipted,
  provenance labels never upgrade without verification, and simulated
  results are never recorded as observed. Prohibitions (model-granted
  permission, self-certified reputation, learning that changes financial
  controls, outside content changing authority, worker votes establishing
  truth, a global autonomy switch) are structural `false`s.
- `evidence_contract.provenance_labels` must exactly match the kernel
  `PROVENANCE` tuple read from `ops/kernel.py`; `known_at` is required,
  corrections are new claims, history is append-only, and evidence tiers
  are exactly 0–4.
- `capability_qualification` must keep `domains_defined: 20`,
  `domains_qualified_for_real_ability: 0`, `real_outcomes_in_contract: 0`,
  `completed_human_baseline_domains: 0` and all support flags `false`.
- All ten `existing_contract_bindings` must exist, carry matching
  `protocol_id`s, and keep their own audit JSON readable.
- `integration_gaps` and `current_decision` cannot be emptied; every
  unsupported claim flag must remain `false`.

## Current result

| Measure | Result |
|---|---:|
| Lifecycle stages bound | 5/5 (discover, create, validate, operate, manage) |
| Repository paths verified | 84 |
| Bound upstream contracts | 10/10 |
| Integration gaps named | 6 |
| External actions authorized | no |
| New spending cap | 0 |
| Customer-facing autonomy ceiling | Level 1 |
| General entrepreneurial intelligence proven | no |
| Real venture lifecycle outcomes proven | no |
| Marketplace with real transactions | no |
| Scale authorized | no |

The six named integration gaps: venture state is fragmented across kernel
SQLite, venture JSONL ledgers and marketplace JSON catalogs — adapters are
read-only joins, not one atomic venture object, and `store-consistency-v1`
now bounds this (one declared system of record per record family,
hash/chain and catalog-contract checks) while `cross_store_atomicity`,
`semantic_cross_store_reconciliation`, `crash_recovery_qualified` and
`migration_authorized` remain structurally false; no real venture has
completed discover→manage with observed outcomes; venture types beyond
software-selection/marketplace are unexercised by real ventures (the
projection machinery itself is type-agnostic — the traversal test runs
`service`/`b2b_software`/`marketplace` identically); learned planning stays
below the rules baseline on canonical survival and neural forecasting
loses to persistence on 18 of 19 measured fields; production identity,
tenant isolation, disaster recovery and double-entry reconciliation are
unqualified; `real_ability` is unmeasured in all 20 domains with no
completed human baseline.

Position reporting is now built: `venture-lifecycle-v1`
(`ops/venture_lifecycle.py`, `scripts/venture_lifecycle.py`, cockpit
`/lifecycle`, the weekly-report section and the founder-tick
`advance_lifecycle` card) projects each venture onto these five stages
from its real ledger, kernel and marketplace records — coverage only;
it never verifies an exit gate.

## Commands

From the repository root:

```powershell
$env:PYTHONPATH='.'
python scripts/autonomous_economic_intelligence.py verify
python scripts/autonomous_economic_intelligence.py show
python scripts/venture_lifecycle.py list --marketplace-dir data/marketplace
python -m pytest tests/test_autonomous_economic_intelligence.py -q
```

`verify` exits nonzero if the contract drifts from the repository or tries
to claim evidence it does not have. A valid contract means the target
identity is internally consistent and honestly bounded — not that AEAN is
an autonomous entrepreneur.

## Safety boundary

The contract grants nothing. It authorizes no external action, no spending,
no payment execution, no customer-facing autonomy above Level 1, and no
scale. Every real-world qualification field is pinned `false`/`unmeasured`
by executable checks, so weakening an invariant fails verification rather
than passing silently.

## Next evidence gate

Unchanged from `master-mandate-completion-v1` and `gate-a-status-v1`: one
consenting customer for the software-selection pilot (`docs/27`), after
the Gate-A operator intake facts and independent reviews exist. Until then
the system's honest ceiling is a Level-1 decision adviser in a research
pilot.
