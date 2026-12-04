# AEAN restricted V1 targeted acceptance contract

This continuation is for Devin and the release owner. Deliver the corrected immutable candidate SHA, the proposed mandatory test and artifact inventory, and the detached attestation on the private repository. The independent reviewer must ratify the inventory before a final qualification run. Source baseline is `25fe0304d11a083c833aa4526170c2c552a1afb7`. Independent baseline is `8edd695b7b46943c0268f6947d5193f0c7afaabe`. Only REL-01, REL-03 and REL-04 are in scope.

## Inventory review before measurement

The existing [restricted positive selection](../evidence/run_mandatory.sh) is ratified as the minimum test surface. At the rejected candidate it selected 672 tests. The frozen inventory for a corrected candidate must expand globs to resolved test files and collected node IDs, include the new exact-effect regression cases, and identify applicable mandatory fixture and runtime dependencies. Record additions and justify any removed or skipped node by operating-profile reachability. Preserve the complete separate research test collection and its failures, errors and skips. Exclusions may not be decided after the candidate sweep.

For each mandatory artifact supply path, SHA-256, hash policy, producing source tree or tracked blob, and a deterministic retrieval or restoration procedure. Include the release manifest, remediation register, required fixtures, dependency inputs and platform evidence. Test the complete inventory from a clean checkout without a populated worktree. The positive selection does not ratify artifacts or changes that have yet to be proposed.

## REL-01 — release evidence identity

Pass only when a detached attestation identifies the immutable candidate commit and executable tree, the ratified test and artifact inventory, locked dependencies and platform scope, and the commands, exit codes and raw evidence hashes for both platform runs. Independently recompute canonical LF text and exact binary digests. The verifier must accept the pristine package, reject stale or inconsistent source/artifact/evidence references, and verify equivalent text across LF and CRLF. The remediation-register pin must match. Explain and verify any evidence-only changes against the executable tree rather than requiring a self-referential manifest.

## REL-03 — exact synthetic effect authorization

Bind authenticated durable approval to a versioned immutable envelope for venture, run, proposal, selected candidate, registered tool, and schema-normalized arguments. Verify exact approved identity immediately before the registry boundary. Preserve separate approved and executed identities in receipts and link outcomes to the approved effect and actual result. The normal zero-external-effect fixture must produce one approved local synthetic invocation. Acceptance evidence must cover rejection for mismatch in every bound field, legacy approvals with absent effect binding, replay and restart, and show zero invocations for rejected requests. Replaying an already executed, approved effect must retain the same identity and yield one total invocation. A downstream request hash alone cannot establish what the operator approved.

## REL-04 — mandatory regression

After ratification, run the frozen mandatory node list, native lifecycle runner and applicable security/registry/tenant/recovery regressions in a fresh Linux checkout. Require zero mandatory failures, errors, missing prerequisites or unapproved skips. Require the 20 mapped native scenarios to pass with all 16 operation assertions intact. Inspect Windows raw evidence against the same executable tree and attested inventory. Record full research outcomes separately. Keep REL-02 closed absent regression, DATA-01 and STR-01 scoped, DCA-01 suspended, and SEM-01, REM-01, RES-01 and ADP-01 activation-blocked.

## Current checkpoint

The GitHub integration tip still advertises the rejected revision. No corrected frozen candidate, proposed final mandatory test/artifact inventory or detached attestation was available in the reviewed release refs. Final inventory ratification and all corrected-candidate measurements are pending. Existing V1.0 NO_GO remains in force. This document publishes coordination and acceptance criteria and does not certify a new candidate.

The minimum selection has been expanded with pytest collection only at the rejected candidate. [Baseline node IDs](baseline_mandatory_nodeids.txt) records 672 unique IDs, sorted in the C locale. To regenerate, add `--collect-only` to the existing positive-selection runner's pytest invocation, run from the pinned source using its clean environment, then sort the lines matching `^tests/.*::`. Use this list to review additions and omissions in Devin's proposed inventory. It is not a frozen inventory for the corrected candidate.
