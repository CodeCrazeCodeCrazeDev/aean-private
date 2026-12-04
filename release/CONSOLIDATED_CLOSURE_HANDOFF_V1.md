# Consolidated release integrity closure — handoff to independent review

Candidate: `849bd581119817e3ed6fbf370a387770a1aab0ef`
Git tree: `d6258891f42fd33048e6ffb33d8d921149e178df`
Canonical inventory identity (sha256-lf-canonical):
`2234ca38ca8f46bbb5ed82ea164118446acdfedbf69b79727d18386018679bc6`
Mandatory node-list identity:
`5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf` — 698 nodes

V1.0 remains NO_GO. This document confers no release authority. The final
mandatory acceptance sweep has NOT been run; it remains gated on independent
INVENTORY_RATIFIED.

## What this candidate is

One consolidated remediation of the attestation verification contract,
responding to the independent rejection of `5b369e1` (evidence revision
`86ae6dd04294d5a279e837c27a18f5d1c8676414`). All five acceptance boundaries
were implemented as a single batch — not as incremental symptom patches.

## Inventory and node-list identity continuity (explicit justification)

The canonical inventory identity and node-list identity are byte-identical to
the rejected candidate's. This is correct, not stale evidence reuse: the
inventory content is a pure function of the mandatory test selection (698
node IDs, unchanged), the 29 mandatory artifacts (all docs/data/evaluation/
templates — none modified), fixture pins and dependency identity. The
remediation changed only the release *tooling* (verifier/generator scripts)
and one non-mandatory supporting test fixture, none of which are inventory
inputs. The inventory was rebuilt from scratch at this candidate and the
rebuild is byte-identical to the committed file.

## The verification contract (updated)

`scripts/verify_release_attestation.py` implements three explicit modes:

| mode | semantics |
| --- | --- |
| `INVENTORY_PREFLIGHT` | pre-measurement inventory/identity verification; never requires future platform lanes; never acceptance |
| `STRUCTURAL` (default) | full structural completeness for a presented attestation: both platform mandatory lanes, non-empty logs with commands/exit codes/candidate provenance, frozen-document and bound-evidence maps, ratification presence and candidate consistency — the probe contract |
| `FINAL_RELEASE_ATTESTATION` | structural + schema version 2 + required final fields + extended lanes (lifecycle, startup, security/recovery, effect binding) + externally trusted ratification authority |

Trust boundaries: every expectation is derived from the pinned Git candidate
(`git cat-file blob <candidate>:<path>`) and the trusted acceptance contract —
never from caller-supplied digests. Refreshed-digest substitution cannot pass
because both the attestation claims AND the checkout files are compared
against committed candidate bytes. All Git resolution uses one explicit
repository context (`git -C <base>`, argument lists, no shell interpolation).
Missing Git objects fail closed. Path traversal is rejected.

Ratification authority binds to an externally trusted review record
(`trusted_ratification` parameter): source commit, candidate, tree,
canonical inventory, node list. A self-declared reviewer string is never
proof. The implementation owner cannot manufacture acceptance authority.

## Changes from 5b369e1 (complete inventory)

- `scripts/verify_release_attestation.py` — authoritative rewrite (499 lines changed)
- `scripts/generate_release_attestation.py` — schema version 2; lane entries carry candidate commit/tree provenance
- `scripts/mutation_battery_consolidated.py` — new: mode-separation and final-mode battery (17 controls)
- `tests/test_attestation_mutation_battery.py` — fixture aligned with the consolidated contract: lanes renamed to `windows_mandatory`/`linux_mandatory` + synthetic ratification block added. Stricter, not weaker; all 20 mutations unchanged; no test node IDs added or removed
- evidence: probe reproductions, mode battery matrix (this handoff's companions)

No other implementation files changed. No test weakening. No new features.
The 698-node selection is byte-identical.

## Verification evidence (all measured at the exact candidate in a fresh
isolated GitHub clone: `aean-preflight-final`, detached at 849bd58)

Evidence files: `audit/inventory_preflight/consolidated_closure/`

| check | result [MEASURED] |
| --- | --- |
| Codex authoritative probe.py — 28 cases | **28/28 expected outcomes matched** (`probe_results_isolated.json`): pristine/CRLF/foreign-cwd accepted; every refreshed-digest, omission, ratification, substitution and wrong-identity attack rejected |
| CRLF inventory representation | accepted as equivalent (`checkout_inventory_crlf_present: true`) |
| Mode-separation battery — 17 controls | **17/17 matched** (`mode_battery_results.json`): valid preflight without measurements accepted; same package rejected as final; complete synthetic final with trusted test ratification accepted; all 13 final-mode authority/omission attacks rejected |
| Ratified mandatory tests `test_release_attestation.py` | 8/8 passed |
| Mutation battery `test_attestation_mutation_battery.py` | 24/24 passed (see `pytest_battery.txt`) |
| Inventory rebuild | byte-identical, 698 nodes, node-list hash unchanged (`inventory_rebuild.txt`) |
| Startup verification | all six classes pass (`startup_verification.txt`) |
| Source tree during verification | pristine — zero modified entries after all probes |
| Fresh GitHub retrieval | clone at exact candidate `849bd58`, tree `d6258891` confirmed |

### Probe outcome contract per case

Every probe case with expected/observed is in `probe_results_isolated.json`.
Summary of the attack classes now rejected that 5b369e1 accepted
(comparison: `original_rejection_mutations.json`):

- `changed_deferred_rehashed` (manifest + register) — refreshed caller digests no longer authority
- `changed_inventory_rehashed`, `changed_requirements`, `changed_nondeferred_fixture` — committed-content authority from the pinned candidate
- `empty_logs`, `omit_verification_log_hashes`, `omit_windows_lane`, `omit_lane_provenance` — structural completeness
- `omit_frozen_document_hashes`, `omit_attestation_bound_evidence_hashes` — required evidence maps
- `omit_independent_inventory_ratification`, `substitute_ratification` — ratification presence + candidate consistency
- `synthetic_preliminary_as_final` — status vocabulary enforcement
- `unauthorized_binary_policy` — canonical LF required for text artifacts
- `base_checkout_differs_from_cwd` — now correctly ACCEPTED: verification depends only on the supplied target repository

### What remains open

- Independent INVENTORY_RATIFIED for candidate `849bd58` — the implementation owner cannot issue it
- Post-ratification: Windows mandatory sweep, independent Linux evidence, detached cross-platform attestation, FINAL_RELEASE_ATTESTATION verification
- One probe-compat note: in non-git scratch copies the verifier fails closed on blob resolution per the mandate; canonical CRLF acceptance is proven in git context (probe `crlf_checkout`)

## Reproduction commands

```
git clone https://github.com/CodeCrazeCodeCrazeDev/aean-private.git aean-check
cd aean-check && git checkout 849bd581119817e3ed6fbf370a387770a1aab0ef
PYTHONPATH=. python <probe.py>                     # authoritative probe
PYTHONPATH=. python scripts/mutation_battery_consolidated.py
python -m pytest tests/test_release_attestation.py tests/test_attestation_mutation_battery.py
python scripts/build_mandatory_inventory.py        # byte-identical rebuild
python scripts/startup_verification.py
```
