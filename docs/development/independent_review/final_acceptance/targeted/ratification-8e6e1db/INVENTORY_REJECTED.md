# INVENTORY_REJECTED — AEAN candidate 8e6e1db

**Release verdict: NO_GO.** The frozen suite passed. Separate independent checks reproduced material violations of the existing acceptance specification §§2, 5 and 6. Inventory ratification is withheld.

| Binding | Independently resolved value |
| --- | --- |
| Candidate | `8e6e1db7cd00aca89a89ee8f2926abad291dde64` |
| Candidate tree | `fea4ea1fa6f6eee17c12ed9d1ecc4d4c6ed9e142` |
| Canonical inventory | `6f64e5d0fe8bdf26f9859cadf20f937b4297f42e8dcd4c4fb1d4517bf1d5024a` |
| Mandatory node list | `5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf` |
| Artifact inventory | `0bd7c5c49f18fde3251317af89f15d87e38ec29e792c9eeca3977e112456bef6` |
| Dependency manifest | `cdd90ab847c03c2ee3a9f9db0083b959389f18871464467f22454a606ba6c27f` |
| Frozen executable specification | `6ff2564ba93eedebb314f24d429bf505dceef18a` |
| Acceptance contract named in that specification | `4002c9a0df3c9078ede80cb7403767b6ea1b4b2e` |
| Implementation evidence, direct child of candidate | `9a02fbf42de8893d0aeffdd2cd2b6a48c65f3748` |
| Prior independent rejection | `544257e13a01942af3a817c2373b1d916681a21b` |

## Reproduced blockers and minimum corrections

| Requirement | Exact observed result | Minimum correction |
| --- | --- | --- |
| §6. Bind the ratification decision in the attestation to the trusted record | Removing the attestation decision or setting it to `INVENTORY_REJECTED` produced zero verifier problems. The production CLI returned exit 0 and printed `ATTESTATION VERIFIED (FINAL_RELEASE_ATTESTATION)` for the contradictory decision. | Require the attestation's decision to equal the authenticated record's exact `INVENTORY_RATIFIED` decision. |
| §6. Bind the authorized contract and independent review source | A matching but nonexistent contract SHA of forty ones passed even when the synthetic record was contained in the pinned synthetic review history. A separately supplied implementation-controlled ref also passed when the ref file named that branch. Keeping the review ref independently pinned rejected the out-of-history record. | Compare the contract against the frozen, independently authorized revision or explicit approved successor. Establish the production review anchor independently of implementation-supplied reference files or ref overrides. Preserve a separate authority for disposable fixtures. |
| §§2 and 5. Enforce exact lane and outcome types | A Linux lane with `command` as an array and `exit_code` as JSON false passed. An attestation with boolean lifecycle counts, an environment without Python/OS/platform values, an empty-string profile value, and no Windows/Linux scope passed. | Enforce a nonempty string command, an integer zero exit code excluding booleans, exact integer lifecycle counts, and the named nonempty environment and scope fields. |

All adversarial controls used temporary repositories and synthetic evidence with no release authority. See [control source](independent_controls.py) and [raw output](independent-controls.log). The frozen suite was unchanged. Its passing controls exercise valid fixtures, empty mappings, selected disagreements and out-of-history records. The controls above exercise gaps in the same frozen specification.

## Independent results

- Retrieved the handoff and all six named evidence artifacts from the exact evidence commit. The evidence commit is the candidate's direct child. The candidate's stale handoff was excluded. The acceptance package was extracted from the frozen commit and every file passed its published SHA-256.
- The byte-exact suite reported **42/42** on the frozen candidate, including **28/28** from the nested original probe. It reported **37/42** on rejected candidate `849bd581119817e3ed6fbf370a387770a1aab0ef`, with the exact same 42 case IDs on both runs. The generator-existence branch records one case on either path and changes its expected outcome representation. The handoff's **36/41** was not reproduced. No original machine-readable 41-case report was among the supplied evidence, so its missing case and cause cannot be established. The independently run suite was byte-exact and generated all 42 cases without modification.
- **37/37** targeted pytest tests, **6/6** synthetic production CLI rehearsal, **17/17** mode separation, and **STARTUP VERIFIED** in a clean Python 3.11.18 environment with the declared runtime requirements. The startup probe rejected an inherited provider-related environment variable earlier, then passed under a clean process environment.
- Changed or missing mandatory source, refreshed inventory/test digests, and unavailable authoritative Git content rejected. LF and CRLF representations of identical mandatory source both passed. The frozen fixture verified generation and verification entry points, separate trusted candidate and ratification inputs, and an explicit base. Pre-measurement preflight passed and the same incomplete evidence rejected in final mode.
- Verified **698 unique nodes**, all **672 baseline IDs** and all **26 amendments**. Verified **56** committed test-file pins, **29** artifact identities, dependency identity, **135** tracked static runtime modules, and zero overlap with optional exclusions. Rebuilt the inventory byte for byte in a disposable candidate worktree.
- The inventory diff adds only the verifier's `consumed_by` entry for the manifest. It changes the canonical artifact-list digest because §6 hashes the complete artifact entries, including consumption metadata. The new digest is recorded above. Regenerating the manifest in a disposable worktree at `5b985d2` reproduced the exact manifest at `8e6e1db`. All 24 frozen document pins and manifest coverage classes verified.
- Frozen candidate tracked files remained unchanged. The targeted pytest run emitted untracked `build/mutation_matrix.json`. The output was moved outside the checkout and final porcelain status was empty. The inventory and manifest generation commands ran only in separate disposable worktrees.

## Reproduction commands

Run from the detached candidate with the declared Python 3.11 runtime requirements and verification dependencies. Use an external evidence output directory and the verified package from the frozen specification revision.

```sh
export PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python <frozen-spec>/acceptance_suite.py <external-output>/frozen.json
PYTHONPATH=.:<frozen-spec> python <evidence>/independent_controls.py
python <evidence>/inventory_checks.py
python scripts/production_rehearsal.py <external-output>/production.json
python scripts/mutation_battery_consolidated.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -p pytest_timeout \
  tests/test_release_attestation.py tests/test_attestation_mutation_battery.py \
  tests/test_manifest_reproducibility.py
env -i PATH="$PATH" HOME="$HOME" PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  OPENBLAS_NUM_THREADS=1 /absolute/path/to/python scripts/startup_verification.py
```

## Release disposition

REL-01 remains open. REL-03 exact-effect qualification and REL-04 platform qualification remain gated on an independently ratified replacement. The full Linux and Windows sweeps and final attestation verification were not executed. REL-02 retains its prior closure absent regression. DATA-01 and STR-01 remain scoped. DCA-01 remains suspended. SEM-01, REM-01, RES-01 and ADP-01 remain blocked from activation.
