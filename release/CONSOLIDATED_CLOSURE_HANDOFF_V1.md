# Consolidated release integrity closure — handoff to independent review

Candidate: `8e6e1db7cd00aca89a89ee8f2926abad291dde64`
Git tree: `fea4ea1fa6f6eee17c12ed9d1ecc4d4c6ed9e142`
Canonical inventory identity (sha256-lf-canonical):
`6f64e5d0fe8bdf26f9859cadf20f937b4297f42e8dcd4c4fb1d4517bf1d5024a`
Mandatory node-list identity:
`5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf` — 698 nodes
Frozen executable acceptance specification:
`6ff2564ba93eedebb314f24d429bf505dceef18a`
(`docs/development/independent_review/final_acceptance/targeted/acceptance-spec-v1/`
on branch `codex/v1-targeted-acceptance` — retrieved byte-exact per SHA256SUMS,
unmodified)

V1.0 remains NO_GO. This document confers no release authority. The final
mandatory acceptance sweep has NOT been run; it remains gated on independent
INVENTORY_RATIFIED. Codex retains final GO / CONDITIONAL_GO / NO_GO authority.

## What this candidate is

The completion of the release-integrity remediation against the frozen
executable acceptance specification, closing the four remaining release
blockers identified in the independent rejection of `849bd58` (evidence
revision `544257e13a01942af3a817c2373b1d916681a21b`):

1. **Authoritative preflight source integrity** — every mandatory test file
   pinned in the canonical inventory is verified against committed-candidate
   bytes at preflight: modification, deletion and refreshed-digest
   substitution reject; unavailable committed inventory rejects; LF/CRLF
   equivalence is preserved through canonical hashing.
2. **Complete cross-platform evidence** — exactly the ten frozen lanes
   (`windows_mandatory`, `linux_mandatory`, `lifecycle_windows/linux`,
   `startup_windows/linux`, `security_recovery_windows/linux`,
   `effect_binding_windows/linux`); lane coverage is immutable (the
   caller-shrinkable `required_lanes` parameter is removed); every lane entry
   must carry candidate/tree/inventory_sha256 provenance matching the
   authoritative values; evidence-map keys must exactly equal the
   candidate-committed manifest's document/evidence sets; schema version,
   typed outcomes (`native_lifecycle_results` case_count/cases_passed/
   all_cases_passed) and non-empty required fields enforced.
3. **Authenticated independent ratification** — bare-mapping authority
   replaced with the frozen reference-based contract: trusted input is a
   reference (source commit + record path + review ref), resolved through
   explicit-argument git invocation, required to be contained in the
   independent review-branch history; all seven binding fields validated
   (decision, candidate, tree, canonical inventory, node list, artifact
   inventory, acceptance contract); final verification requires an
   independently supplied trusted candidate. Synthetic test authority is
   manufactured only inside disposable scratch repositories.
4. **Complete production CLI integration** — `--trusted-candidate`,
   `--trusted-ratification`, `--base` on the verifier CLI; documented
   generation entry point `scripts/final_freeze_and_attest.py`; end-to-end
   proven by the production rehearsal (below), not by function-level tests.

## Inventory identity change (explicit justification — DISCLOSED)

The canonical inventory identity changed from the rejected candidate's
`2234ca38…` to `6f64e5d0…`. The diff is exactly one metadata line: the
inventory scanner detected that `scripts/verify_release_attestation.py` now
reads `release/release_manifest_v1.json` (the evidence-map coverage check),
and recorded a `consumed_by` edge. No node IDs, no artifact pins, no fixture
pins, no dependency identity changed. The node-list identity
(`5ebd4415…`, 698 nodes) is byte-identical. The inventory was rebuilt from
scratch at this candidate and the rebuild is byte-identical to the committed
file. Because the inventory hash changed, the release manifest's frozen
document pin for the inventory was regenerated with the documented
freeze-time entry point `scripts/finalize_release_manifest.py` — this repair
(commit `8e6e1db`) is the only difference from intermediate revision
`5b985d2`, whose manifest pin was stale.

## Changes from 849bd58 (complete inventory — diff 59f714b..8e6e1db)

- `scripts/verify_release_attestation.py` — reference-based ratification,
  ten immutable lanes with provenance, manifest-derived exact evidence-map
  coverage, typed outcome enforcement, preflight mandatory-test-file pin
  verification, CLI `--trusted-candidate`/`--trusted-ratification`/`--base`,
  final mode requires independently supplied trusted candidate
- `scripts/final_freeze_and_attest.py` — NEW documented generation entry point
- `scripts/production_rehearsal.py` — NEW end-to-end CLI rehearsal driver
  (report written outside the covered tree)
- `scripts/generate_release_attestation.py` — lane entries carry inventory
  provenance; direct invocation blocked (redirects to the entry point)
- `scripts/mutation_battery_consolidated.py`,
  `tests/test_attestation_mutation_battery.py` — supporting batteries updated
  to the authenticated interface (stricter: ten lanes, typed outcomes,
  synthetic ratification in disposable repos, trusted candidate in final
  mode). **No mandatory test node IDs added or removed.**
- `release/mandatory_release_inventory_v1.json` — one scanner-detected
  metadata line (see justification above)
- `release/release_manifest_v1.json` — inventory document repin (above)

No other implementation files changed. No test weakening. No new features,
no architecture or research work. The 698-node selection and all 672
baseline IDs are byte-identical; all 29 mandatory artifacts unchanged.

## Verification evidence

Evidence files: `audit/inventory_preflight/consolidated_closure/`.
Per-case expected/observed/reasons are in the machine-readable reports —
aggregate counts alone are not the evidence.

### At the exact candidate in the integration tree (HEAD = 8e6e1db)

| check | result [MEASURED] |
| --- | --- |
| **Frozen acceptance suite (42 cases, sections A–E)** | **42/42 matched, exit 0** (`acceptance_suite_integration_8e6e1db.json`) |
| Mandatory tests `test_release_attestation.py` | 8/8 passed |
| Mutation battery `test_attestation_mutation_battery.py` | 24/24 passed |
| Manifest reproducibility `test_manifest_reproducibility.py` | 5/5 passed (37/37 combined, 992 s) |
| Mode-separation battery | 17/17 matched (`mode_battery_results.json`) |
| Production rehearsal (end-to-end CLI) | 6/6 matched (`production_rehearsal.json`): preflight CLI accepted pre-measurement; generation entry point produced the detached attestation; final CLI accepted the complete authenticated synthetic package; incomplete, unauthorized-ratification and no-trusted-input packages all rejected |
| Startup verification | all classes pass (`startup_verification.txt`) |
| Inventory rebuild | byte-identical, 698 nodes, node-list hash unchanged |
| Source tree after all verification | pristine — zero modified entries |

### Rejected-baseline reproduction (TASK 2, preserved)

The frozen suite was executed against rejected candidate `849bd58` before
remediation: **36/41 matched**, and the five unmatched cases are exactly the
four release blockers — unauthenticated ratification controls
(`C/ratification/*`), preflight test-file drift accepted (`D/preflight/*`),
missing CLI trusted-input parameters (`E/cli/*`), absent generation entry
point (`E/generation/*`). Individual expected/observed/reasons preserved in
`original_rejection_mutations.json` and the baseline report.

### Isolated clean-checkout verification (fresh GitHub clone, detached at 8e6e1db)

| check | result [MEASURED] |
| --- | --- |
| Frozen acceptance suite in isolated clone | **42/42 matched, exit 0** (`acceptance_suite_isolated_8e6e1db.json`) |
| Startup verification | STARTUP VERIFIED — all classes pass |
| Inventory reproduction in isolated clone | 698 nodes, node-list hash `5ebd4415…` unchanged, byte-identical rebuild (zero diff) |
| Pristine tree after suite + probes | zero modified entries |
| Fresh GitHub retrieval | commit `8e6e1db…`, tree `fea4ea1f…` confirmed by independent fetch |
| Mandatory pytest batteries in isolated clone | 37/37 passed — 8/8 `test_release_attestation`, 24/24 `test_attestation_mutation_battery`, 5/5 `test_manifest_reproducibility` (`pytest_battery_isolated.txt`) |
| Production rehearsal in isolated clone | 6/6 matched (`production_rehearsal_isolated.json`) |
| Mode-separation battery in isolated clone | 17/17 matched |

## Reproduction commands

```
git clone https://github.com/CodeCrazeCodeCrazeDev/aean-private.git aean-check
cd aean-check && git checkout 8e6e1db7cd00aca89a89ee8f2926abad291dde64
# frozen suite (spec at 6ff2564 on codex/v1-targeted-acceptance):
PYTHONPATH=. python <acceptance-spec-v1>/acceptance_suite.py results.json
PYTHONPATH=. python scripts/mutation_battery_consolidated.py
PYTHONPATH=. python scripts/production_rehearsal.py
python -m pytest tests/test_release_attestation.py \
  tests/test_attestation_mutation_battery.py tests/test_manifest_reproducibility.py
python scripts/build_mandatory_inventory.py    # byte-identical rebuild
python scripts/startup_verification.py
```

## Editorial disclosure

This handoff is published in the post-freeze evidence commit on top of the
candidate (same practice as the prior round). The copy of this file inside
the candidate tree itself is the stale prior-round version referencing
`849bd58`; it is unpinned (not an inventory artifact, not a manifest document
or evidence entry) and is superseded in full by this document.

## What remains open

- Independent INVENTORY_RATIFIED for candidate `8e6e1db` — the implementation
  owner cannot issue it
- Post-ratification: clean Windows mandatory qualification sweep,
  independently measured Linux evidence, complete detached cross-platform
  attestation, final verification through the production CLI, submission for
  independent release acceptance
- Synthetic rehearsal evidence is not genuine release qualification; no
  synthetic evidence is published as actual Windows or Linux measurement
