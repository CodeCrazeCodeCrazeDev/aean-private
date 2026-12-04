# Final remediation handoff — REL-01, REL-03, REL-04 (targeted acceptance round)

**Implementation owner:** devin — NOT independent verification.
**Acceptance contract:** `codex/v1-targeted-acceptance` at
`4002c9a0df3c9078ede80cb7403767b6ea1b4b2e` — checksums verified
(`baseline_mandatory_nodeids.txt` LF-canonical sha256 `cd5112bc…` matches
SHA256SUMS; the blob carries CRLF, the pin is canonical-LF, consistent with
project hashing discipline).
**Verdict status:** NO_GO stands until the independent reviewer changes it.

## Candidate

| item | value |
|---|---|
| frozen corrected candidate | `5e53fe6d49366e6779930edcaab3722da59f4b3a` |
| branch | `devin/integration-v1` (pushed, fetchable) |
| REL-03 completion revisions | `c989d59` envelope binding, `bfe71d7` identity separation |
| inventory publication | `bfc055a` (initial), `5e53fe6` (complete) |

## Mandatory inventory — PROPOSED, AWAITING INDEPENDENT RATIFICATION

`release/mandatory_release_inventory_v1.json`:
- **698 exact node IDs** = 672 baseline (verified **zero missing, zero
  extra** against `baseline_mandatory_nodeids.txt`) + 18 REL-03 exact-effect
  regression nodes + 8 REL-01 attestation rejection nodes — both amendment
  classes required by the acceptance contract itself
- node_ids_sha256 `5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf`
- 17 mandatory artifacts: path, canonical sha256, hash policy, producing git
  blob, provenance, deterministic restoration (all tracked blobs — no
  external or regenerated input; freeze-time-generated artifacts defer hash
  binding to the detached attestation, avoiding circular pinning)
- 126-module static runtime closure + full-tree coverage note
- dependency identity: `release/requirements-v1.txt` pin, pytest 9.1.0,
  pytest-timeout 2.4.0, Python 3.11, CPU torch index
- research exclusions decided pre-sweep:
  `release/optional_research_exclusions_v1.json` — 33 failures preserved
  with original identities; none deleted, skipped or weakened
- **the final mandatory acceptance sweep has NOT been run against this
  inventory — it awaits ratification per the contract**

## REL-03 — exact effect authorization

Envelope: venture, run, proposal, candidate identity+digest+kind,
candidate-specific challenge disposition, execution mode, registered tool,
schema-normalized arguments, metric, budget constraints, idempotency
identity. Constructed before approval, digest embedded in the hash-chained
approval, recomputed from actual invocation inputs before the registry
boundary, cross-verified against the stored kernel receipt post-invocation.

**Receipts preserve separate approved and executed identities:**
`approved_effect_sha256` (envelope digest, matches the durable review record)
and `executed_request_hash` (kernel request hash of the exact invocation) —
distinct commitments, verified to commit to the same effect. Outcome lineage
carries both.

**Acceptance evidence: 18/18** (`tests/test_effect_envelope_binding.py`):
exactly one invocation for a correctly approved request; zero invocations
for every substitution; rejection for change in tool, normalized arguments,
measurement value, metric, candidate, candidate kind, challenge disposition,
execution mode, venture/proposal/run identity, budget constraints;
self-consistent task+challenge corruption cannot override durable approval;
legacy unbound approval rejected; replay preserves effect identity;
**restart + replay produce exactly zero additional registry-boundary
crossings — one total invocation**; outcome lineage identifies the exact
approved and executed effect.

## Verification lanes at the frozen candidate (clean clone + fresh venv, Windows native)

| lane | result | evidence |
|---|---|---|
| manifest verification | VERIFIED exit 0 | `lane_manifest.log` |
| focused adversarial (envelope/binding/substitution/attestation) | 34/34 | `lane_focused_adversarial.log` |
| native lifecycle, non-mutating | 20/20 qualified, zero gaps, tree stays pristine | `lane_lifecycle.log` + `ucr16_results.json` |
| startup (imports + runtime + cockpit) | verified | `lane_startup.log` |
| cross-line-ending | manifest VERIFIED on both CRLF and LF checkouts of the same commit | `lane_lineendings.log` |
| full-suite diagnostic (implementation-side, pre-ratification) | see log | `lane_full_suite_diagnostic.log` |
| **final mandatory acceptance sweep** | **BLOCKED — awaiting inventory ratification** | — |

Logs committed at `audit/final_acceptance/`.

## Attestation status

The first-round attestation (binding superseded candidate `e981f16`) was
removed to prevent confusion. The detached attestation for candidate
`5e53fe6` will be generated immediately after the ratified mandatory
acceptance sweep completes, binding: candidate commit + tree, ratified
inventory hash, dependency identity, artifact hashes, exact lane commands,
exit codes, raw evidence hashes and platform scope.

Lane log provenance: `lane_focused_adversarial.log`, `lane_manifest.log`,
`lane_lifecycle.log`, `lane_startup.log`, `lane_lineendings.log`,
`lane_full_suite_diagnostic.log` and `ucr16_results.json` are at candidate
`5e53fe6`. `lane_mandatory_sweep.log` and `lane_full_suite.log` are
first-round implementation evidence at superseded `e981f16`, retained for
comparison only — they are NOT evidence for the current candidate.

## Independent verification procedure

```sh
git fetch origin devin/integration-v1
git checkout 5e53fe6d49366e6779930edcaab3722da59f4b3a
uv venv --python 3.11 .venv
uv pip install --python .venv/Scripts/python.exe \
  --extra-index-url https://download.pytorch.org/whl/cpu \
  -r release/requirements-v1.txt pytest==9.1.0 pytest-timeout==2.4.0
PYTHONPATH=. python scripts/verify_release_manifest.py
```

## What is NOT claimed

- No independent acceptance; NO_GO stands. No final sweep pre-ratification.
- No real-world validation; lifecycle evidence is synthetic wiring evidence.
- SEM-01/REM-01/RES-01/ADP-01 remain activation blockers; REL-02 closed;
  DATA-01/STR-01 scoped limitations; DCA-01 suspended.

---

## Ratification round 2 — INVENTORY_REJECTED repaired (candidate `c06881001dd6f90fa805745cc9532e7f0fac724a`)

Codex's ratification record at `8334bea` (ratification-5e53fe6) reproduced the 698-node selection and module closure but rejected the inventory on four defect classes. All four are repaired in candidate `c068810` (tree verified in a clean checkout with the reviewer's own `verify_inventory.py`):

| rejection defect | repair | reviewer-verifier result at c068810 |
|---|---|---|
| 44 mismatched test-file pins + CRLF-only dependency pin | canonical-LF committed-blob pin policy (`sha256-lf-canonical`), builder pins `git show HEAD:` blob bytes and fails the build on any working-tree disagreement | 56/56 test files match canonical LF pin; pins equal raw blob hashes (Linux checkout bytes hash identically); zero pins matching neither representation — the `test_objective_pipeline.py` anomaly is gone |
| wrong manifest producing blob | circular manifest entry omits in-tree `producing_blob`/`sha256` per the reviewer's instruction; exact candidate blob + digest resolve in the detached attestation | zero artifact blob mismatches, zero artifact hash mismatches across 25 artifacts |
| 5 mandatory tracked fixture omissions | fixture-read audit over all mandatory tests + full module closure: 8 additions — the 5 reviewer-flagged + `audit/minimum_viable_implementation_v1.json`, `data/llm_prices.yaml`, `docs/63_GATE_A_TECHNICAL_REVIEW_V1.md` | `tracked_mandatory_fixture_omissions`: empty |
| nonexistent `scripts.startup_verification` entry | real `scripts/startup_verification.py` — import chain over the declared closure, runtime construction, cockpit construction; prints STARTUP VERIFIED, exit 0 | `declared_startup_module_present`: true; verified end-to-end in the clean checkout |

Self-verification at `c068810` (clean checkout, reviewer verifier): 698 nodes, sorted collection matches, zero baseline omissions, module closure matches, requirements LF pin correct.

The node selection is unchanged — same 698 IDs, same `node_ids_sha256` (`5ebd4415…`). No test was added, removed or modified. The final mandatory acceptance sweep remains unrun pending re-ratification.

---

## Replacement candidate after inventory-rejection remediation — `6bbdd44e9ae492a0b38d12668269375b9f0d34e4`

Supersedes `5e53fe6` (rejected) and interim `c068810`. All rejection defects repaired; preflight evidence at `audit/inventory_preflight/` (raw reviewer-verifier output + compatibility note + diffstat).

**Ratification inputs for Codex:**

| item | value |
|---|---|
| replacement candidate | `6bbdd44e9ae492a0b38d12668269375b9f0d34e4` |
| inventory sha256 | `8116d9bd919416daa31f68ea522c79c159db670637452d1221eaba96ac91b933` |
| node list sha256 | `5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf` (unchanged — same 698 nodes) |
| artifacts | 29 (17 original + 5 reviewer-flagged + 4 evaluation-evidence + 3 audit-found) |
| closure modules | 135 (from-import-submodule resolution + case-exact filesystem fixes) |
| requirements canonical LF | `cdd90ab8…` — independently recomputed, matches Codex's recorded value |

**Beyond the rejection minimum (per remediation mandate):** machine-generated `consumed_by` records on every artifact; objective_pipeline root cause documented (phantom-dirty working tree at generation — no assertion touched); deferred circular binding now resolved in the attestation generator and enforced in the verifier; startup verification extended to six evidence classes incl. localhost response, public-bind refusal, restricted operating mode — all pass at the exact candidate; 8 generator regression tests (non-mandatory, `tests/test_inventory_generator.py`); closure defects fixed (submodule resolution, Windows case-insensitive phantom modules).

**Compatibility coordination:** the two minimal verify_inventory.py changes are documented in `audit/inventory_preflight/preflight_summary.json` for reviewer approval.

The mandatory acceptance sweep remains unrun pending INVENTORY_RATIFIED. NO_GO unchanged.

---

## REL-01 integrity repair — candidate 5b369e1c0d121a4ae8f9e93b073d8139375d7ece

Repairs the ratification-6bbdd44 rejection. Evidence in audit/inventory_preflight/.

1. **Deferred git blob identity enforced** — verifier resolves each binding blob from the exact attested candidate (argument-list git invocation, explicit repo context, fail-closed, injectable for tests). Reproduced-then-fixed: original repro showed wrong_blob ACCEPTED; corrected verifier rejects wrong blob/digest/missing/malformed/unexpected bindings for both manifest and register; matching content digest no longer compensates wrong blob. Corrected reproduction results: deferred_binding_corrected_results.json.
2. **Canonical inventory identity end to end** — generator and verifier both use sha256-lf-canonical (declared mandatory_inventory_hash_method). CRLF rewriting of the inventory checkout verifies identically (tested). Raw evidence logs remain byte-exact.
3. **Missing-evidence rejection** — missing declared log, missing lane command, non-zero/missing exit code, node-list or dependency identity mismatch: all rejected. The battery additionally exposed node-list and dependency enforcement gaps; both fixed.
4. **Mutation battery** — 24/24 tests pass: positive control verifies, 20 security-field mutations each independently rejected, matrix machine-readable at mutation_matrix.json.

Compatibility coordination for Codex (analogous to round 2): the original check_deferred_binding.py fixture embeds the OLD raw-byte inventory policy and omits node-list/dependency identity — a preliminary incomplete fixture which the corrected verifier rightfully refuses as a complete attestation. check_deferred_binding_corrected.py is the minimal completion (canonical method + two identity fields); with it pristine passes and every mutation rejects. Note: the temp-copy CRLF leg of the original script verifies against a NON-git directory where blob resolution must fail closed per mandate — in real verification the base IS a git checkout and resolution succeeds; CRLF content acceptance is separately proven by test_crlf_inventory_representation_still_verifies.

Candidate frozen at 5b369e1c0d121a4ae8f9e93b073d8139375d7ece; inventory rebuilt (test-file pins updated; 698 nodes unchanged, node hash 5ebd4415 unchanged); manifest regenerated. Sweep still gated on INVENTORY_RATIFIED. NO_GO unchanged.
