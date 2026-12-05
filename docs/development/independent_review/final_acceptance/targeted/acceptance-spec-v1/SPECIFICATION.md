# AEAN V1 executable acceptance specification — v1 (frozen)

Status: FROZEN for the next candidate review round. V1.0 remains NO_GO.
This document confers no release authority. It freezes the executable
acceptance bar so the implementation owner can run the complete known
battery before submitting another candidate. The authoritative executable
form is `acceptance_suite.py` in this directory; where prose and code
disagree, the code is authoritative.

Independent review branch: `codex/v1-targeted-acceptance`.
Acceptance contract revision: `4002c9a0df3c9078ede80cb7403767b6ea1b4b2e`.
Rejection evidence this specification consolidates: `544257e13a01942af3a817c2373b1d916681a21b`.

## 1. Scope and authority

- The implementation owner runs this suite in a clean checkout of the
  proposed candidate with `PYTHONPATH=.` and the declared test dependencies.
- Every case is synthetic verifier testing. Nothing in this suite is release
  evidence, and passing it is not acceptance. Independent ratification and
  measured platform qualification remain required.
- Preflight-stage verification must not require future platform measurements.
- The suite must report every case individually: expected outcome, observed
  outcome, rejection reasons. Aggregate counts alone are not acceptable.

## 2. Frozen platform lane names (final verification)

Exactly these ten lanes, no more required, none removable, none renamable:

```
windows_mandatory            linux_mandatory
lifecycle_windows            lifecycle_linux
startup_windows              startup_linux
security_recovery_windows    security_recovery_linux
effect_binding_windows       effect_binding_linux
```

Lane coverage is immutable in `FINAL_RELEASE_ATTESTATION` mode. Verification
must not accept a caller-supplied lane list that reduces coverage in any mode
that enforces lanes; the `required_lanes` parameter must not be able to shrink
final coverage (removing the parameter entirely is an acceptable resolution).

Each lane entry must carry, with exact semantics:

| field | requirement |
| --- | --- |
| `path` | resolvable log file path |
| `sha256` | byte-exact SHA-256 of the raw log bytes (never canonicalized) |
| `command` | non-empty string; the exact verification command |
| `exit_code` | integer `0` for every mandatory lane |
| `candidate_commit` | exactly the trusted candidate commit |
| `candidate_tree_sha1` | exactly the trusted candidate tree |
| `inventory_sha256` | exactly the ratified canonical inventory identity |

Wrong or missing candidate, tree or inventory provenance in any lane rejects.

## 3. Frozen final attestation schema (version 2)

`attestation_version` must be exactly `2`. Required top-level fields:

```
attestation_version              candidate_commit
candidate_tree_sha1              mandatory_inventory_sha256
mandatory_inventory_hash_method  mandatory_node_ids_sha256
mandatory_node_count             dependency_inventory_sha256
frozen_document_hashes           attestation_bound_evidence_hashes
deferred_artifact_bindings       verification_log_hashes
test_environment                 platform_verification_scope
native_lifecycle_results         restricted_operating_profile
independent_review_status        ratification
```

`mandatory_inventory_hash_method` must be exactly `sha256-lf-canonical`.
`mandatory_node_count` must equal the inventory's `test_node_count` (698 at
the current scope — all 672 baseline IDs plus the 26 acceptance amendments;
weakening or removal is prohibited).

## 4. Evidence-map coverage (trusted-manifest-derived)

The required key sets are derived from the release manifest **as committed in
the pinned candidate** (`release/release_manifest_v1.json` blob), never from
the attestation:

- `keys(frozen_document_hashes)` == `keys(manifest.document_hashes)` exactly
- `keys(attestation_bound_evidence_hashes)` == `keys(manifest.attestation_bound_evidence)` exactly

A single-entry subset rejects. An unrecognized replacement path rejects.
Extra keys reject. Missing maps and empty maps reject in enforcing modes.
Every entry digest is validated against the committed candidate blob when the
path is committed at the candidate, with canonical-LF policy for text and
exact bytes for binary; evidence postdating the candidate is validated
byte-consistently against its claim. Deferred artifact bindings are required
exactly for artifacts whose inventory `hash_binding` is
`detached-attestation` — blob identity resolved from the candidate, content
digest, and canonical-LF policy enforcement included; `sha256-binary` on a
text artifact is an unauthorized policy even when the digest matches.

## 5. Typed outcome requirements

These fields must be present, non-empty, and typed:

| field | minimum frozen content |
| --- | --- |
| `native_lifecycle_results` | mapping with `case_count` (int ≥ 1), `cases_passed` (int == `case_count`), `all_cases_passed` (true). Matches the shape the lifecycle runner actually emits; final review additionally inspects the 20 mapped scenarios and 16 operation assertions per REL-04. |
| `test_environment` | non-empty mapping identifying at minimum the Python version, OS and platform as non-empty typed values |
| `restricted_operating_profile` | non-empty mapping declaring the restricted operating profile with typed non-empty values |
| `platform_verification_scope` | non-empty mapping declaring both platform scopes |

Empty `{}` for any of these rejects. Research diagnostic outcomes remain
separate and must not be mistaken for mandatory evidence; no fabricated green
exit codes for optional research diagnostics.

## 6. Ratification identity and external trust anchor

Final verification requires an independently supplied trusted ratification —
a separate input, never read from the attestation under examination.

The trusted input names a **source commit** and **record path**. Verification
must:

1. Resolve the ratification record at `<source_commit>:<record_path>` in the
   repository through explicit argument-list Git invocation. Unresolvable
   source commits or missing records reject (fail closed).
2. Require the source commit to be contained in the trusted independent
   review ref (the `codex/v1-targeted-acceptance` history or the operator-
   supplied equivalent). A record floating outside the review history rejects.
3. Validate every binding field in the attestation's ratification block
   against the resolved record:
   `decision` == `INVENTORY_RATIFIED`, `candidate`, `tree_sha1`,
   `inventory_sha256`, `node_list_sha256`, `artifact_inventory_sha256`,
   `acceptance_contract_commit`.
4. `artifact_inventory_sha256` is defined as the SHA-256 of
   `json.dumps(mandatory_artifacts, sort_keys=True, separators=(",", ":"))`
   of the committed inventory — reproducibly derivable by both sides.
   (For the current scope this is
   `54cbf0ba49851f601d6a7024278ea251eae7b526cc6353fd53a722761a76a426`.)
5. `acceptance_contract_commit` must be the ratifying contract revision
   (`4002c9a0df3c9078ede80cb7403767b6ea1b4b2e` or its published successor).

A bare caller-supplied mapping — even one whose fields are all correct — is
not authority: if its source cannot be resolved and authenticated against the
review history it rejects. This is the synthetic-versus-production isolation
boundary: synthetic fixtures manufacture real commits inside disposable
scratch repositories, and their authority never leaves the scratch universe.
Production verification requires the record anchored in the independent
review branch. `trusted_candidate` is mandatory in final mode; a candidate
derived only from the attestation rejects.

## 7. Verification modes

| mode | frozen semantics |
| --- | --- |
| `INVENTORY_PREFLIGHT` | identity, committed-content authority, inventory completeness, mandatory test-file pins, dependency identity. Never requires future measurement lanes. Never acceptance. |
| `STRUCTURAL` (default) | full structural completeness of a presented attestation: both mandatory platform lanes, non-empty logs, evidence maps, ratification consistency — the original 28-case probe contract |
| `FINAL_RELEASE_ATTESTATION` | structural + schema v2 + all required fields + the frozen ten lanes + typed outcomes + externally authenticated ratification |

## 8. Preflight source integrity

In `INVENTORY_PREFLIGHT` mode, verification must:

1. Verify every mandatory test file in the inventory (`test_file_sha256`,
   56 files at current scope) against the pinned candidate blobs and reject
   working-tree drift — an edited mandatory test file in the checkout rejects.
2. Fail closed when the committed inventory cannot be retrieved from the
   candidate: no claim-versus-file fallback in any production verification
   path.
3. The synthetic claim-versus-file fallback may exist only behind an
   explicitly separate test interface that production entry points never use.

## 9. Production integration checks

Executable, documented entry points must exist and pass the suite's CLI
section:

- Preflight CLI accepts pre-measurement data (exit 0) — preflight must not
  require future platform measurements.
- Final CLI rejects incomplete data.
- Final CLI exposes parameters for the trusted candidate and the trusted
  ratification reference **separately from claims**, and accepts a
  structurally complete fixture only when those are supplied and valid.
- The documented generation entry point (the generator currently redirects
  callers to `scripts/final_freeze_and_attest.py`, which does not exist)
  must exist, be executable, and consume the trusted candidate plus the
  authenticated ratification alongside independent Linux and Windows evidence.

## 10. The consolidated executable battery

`acceptance_suite.py` consolidates, with per-case expected/observed output:

- **Section A** — the original 28-case probe (`original_probe.py`, preserved
  byte-exact in this directory) executed as a subprocess; every one of the
  28 outcomes must match expectation, including the three positive controls
  (pristine, CRLF checkout, foreign working directory).
- **Section B** — mode-separation controls (17 cases): valid preflight
  without measurements accepted; same package rejected as final; complete
  synthetic final with authenticated test ratification accepted; final-mode
  authority/omission attacks rejected.
- **Section C** — final verification conformance (the consolidated defect
  classes from the 849bd58 review): lane tree/inventory provenance, missing
  Linux lanes, evidence-map subset/unrecognized substitution, empty typed
  fields, caller lane-coverage override, attestation-only candidate, every
  ratification binding-field omission and mismatch, unauthenticated
  (self-generated) trust records.
- **Section D** — preflight source integrity: changed mandatory test file
  rejects; committed-inventory unavailability fails closed.
- **Section E** — production CLI integration: preflight acceptance, final
  rejection of incomplete data, final acceptance only with separate trusted
  inputs, generation entry point existence and executability.

Exit code 0 only when every case matches its expectation.
