# Final remediation handoff — REL-01, REL-03, REL-04

**Implementation owner:** devin — NOT independent verification.
**Independent reviewer:** Codex (`codex/v1-final-acceptance` at
`8edd695b7b46943c0268f6947d5193f0c7afaabe`).
**Verdict status:** NO_GO stands until the independent reviewer changes it.
Nothing in this document is a release acceptance claim.

## Candidate

| item | value |
|---|---|
| frozen candidate commit | `e981f162853e6b1b495feb27cf3d8c94c6ab8862` |
| branch | `devin/integration-v1` |
| REL-03 fix revision | `c989d59` |
| REL-04/REL-01 machinery revision | `78ff1ae` |
| freeze revision | `e981f16` |

## REL-03 — exact effect authorization

**Defect (reviewer):** durable approval omitted the effect envelope — tool
and normalized measurement arguments were not bound to operator approval.

**Repair:** `ops/effect_envelope.py` — versioned immutable envelope binding
venture identity, run identity, proposal identity, candidate identity +
canonical digest, candidate-specific challenge outcome, execution mode, tool
identity, normalized tool arguments, metric identity, approved budget
constraints and effect idempotency identity. The envelope is constructed
BEFORE operator approval; its canonical digest is embedded in the
hash-chained approval record (`aean/memory.py` review event), the kernel
task payload, and the outcome record. Immediately before registry invocation
the digest is recomputed from the actual invocation inputs and verified
against the durable approval; any mismatch — or a legacy approval without a
binding — fails closed with zero registry invocations.

**Evidence:**
- `tests/test_effect_envelope_binding.py` — 15/15: valid bound approval
  permits exact invocation; rejection for changed tool, normalized argument,
  measurement value, metric, candidate, venture/proposal/run identity,
  budget; recomputed task+challenge corruption cannot override durable
  approval; legacy unbound approval rejected; replay preserves approved
  effect identity; restart produces no duplicate completed effect; outcome
  lineage identifies exact effect; all rejections prove zero registry
  invocations.
- Reviewer observation `observe_binding.py` rerun against corrected code:
  `effect_envelope_sha256` now present in review fields and task payload with
  identical request hash — `audit/rel03_binding_observation_corrected.json`.
- Focused adversarial lane at frozen candidate: 31/31
  (`audit/final_acceptance/lane_focused_adversarial.log`).

**Original reproduction commands:** `python -m pytest
tests/test_execution_binding.py` against detached `3378d54` reproduces the
original three failures; against the candidate all pass.

## REL-04 — mandatory release inventory

**Inventory:** `release/mandatory_release_inventory_v1.json` — 695 exact
test node ids (672 reviewer positive selection + 15 REL-03 + 8 REL-01
remediation amendments), node_ids_sha256 `ad0458fc…`, dependency identity
(`release/requirements-v1.txt` pin + pytest 9.1.0 / pytest-timeout 2.4.0),
zero external mandatory artifacts, explicit optional research exclusions in
`release/optional_research_exclusions_v1.json` (33 failures preserved with
original identities — none deleted, skipped or weakened).

**Clean-checkout acceptance [MEASURED Windows native]:** fresh
`git clone` + fresh venv at exact commit `e981f16`:
**695 passed / 0 failed / 0 errors** in 286.30 s
(`audit/final_acceptance/lane_mandatory_sweep.log`). No gitignored artifact
was required; nothing was restored, invented or substituted. Pre-freeze smoke
at `c989d59`: 686/687 with the sole failure being the pre-repair manifest —
confirming the failure was the manifest defect and nothing else.

**Full-suite research failures:** preserved separately in
`audit/final_acceptance/lane_full_suite.log` with dispositions in
`release/optional_research_exclusions_v1.json`.

## REL-01 — detached candidate-bound attestation

**Structural repair:** manifest schema v2 separates frozen documentation
(in-tree canonical pins) from attestation-bound mutable evidence (declared
in-tree, pinned only in the detached attestation) — eliminating the
guaranteed-staleness defect. `revision` records generation-time parent
source honestly; exact candidate identity is bound only by the detached
attestation (a commit cannot contain its own hash).

**Attestation:** `release/attestation/aean_v1_attestation_v1.json` —
candidate commit, tree hash, mandatory inventory hash, dependency hash,
frozen document hashes, evidence hashes, verification log hashes,
environment, lifecycle results, restricted profile, limitations, review
status. Verifier `scripts/verify_release_attestation.py` rejects incorrect
source identity, modified artifacts, stale documentation, invalid evidence
hashes and unexplained substitution — 8/8 rejection tests
(`tests/test_release_attestation.py`), including LF/CRLF equivalence.

## Verification lanes at the frozen candidate (clean checkout, fresh venv, Windows native)

| lane | result | log |
|---|---|---|
| focused adversarial (envelope + binding + substitution + attestation) | 31/31 | `lane_focused_adversarial.log` |
| manifest verification | VERIFIED exit 0 | `lane_manifest.log` |
| native lifecycle qualification | 20/20 qualified, zero evidence gaps | `lane_lifecycle.log` |
| startup (import chain + runtime + cockpit construction) | verified | `lane_startup.log` |
| frozen mandatory inventory sweep | **695/695** | `lane_mandatory_sweep.log` |
| full suite incl. research failures | 2951 passed / 20 failed / 4 errors / 11 skipped — every failure identity reconciled to `release/optional_research_exclusions_v1.json`, zero unexplained | `lane_full_suite.log` |

Linux native verification remains the independent reviewer's lane; Windows
is the supported implementation platform captured here at the identical
executable tree.

## What is NOT claimed

- No independent acceptance. NO_GO stands.
- No real-world validation; all lifecycle evidence is synthetic wiring evidence.
- SEM-01/REM-01/RES-01/ADP-01 remain activation blockers: remote inference,
  live research, adaptation promotion and neural learning stay disabled.
- DATA-01/STR-01 remain accepted scoped limitations.
- DCA-01 suspension untouched; no neural research reopened.

## Independent verification procedure

```sh
git checkout e981f162853e6b1b495feb27cf3d8c94c6ab8862   # exact candidate
# place the attestation at release/attestation/aean_v1_attestation_v1.json
# (it is committed detached in c5c774e — copy it into the candidate checkout)
PYTHONPATH=. python scripts/verify_release_attestation.py
```

Lane logs are committed at `audit/final_acceptance/lane_*.log`; the
attestation records each lane's exact sha256 under `verify_logs/lane_*.log`
path keys — the hashes, not the paths, are the binding. Verifying a lane log
is `sha256sum` against the attestation entry. The verifier correctly reports
"incorrect source identity" on any checkout other than the candidate,
including the later detached-evidence commits.
