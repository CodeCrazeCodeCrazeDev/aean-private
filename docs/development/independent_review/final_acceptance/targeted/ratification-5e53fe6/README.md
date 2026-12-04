# INVENTORY_REJECTED — 5e53fe6

Clean Linux collection reproduced **698 unique IDs**, including all **672** baseline IDs, **18** exact-effect cases and **8** attestation cases. The sorted list independently hashes to `5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf`. The test-tree diff adds only the two proposed test files. All 126 declared static modules were reproduced, and the manifest verifier passed. The inventory remains ineligible for ratification for these reasons.

1. **Nonportable and stale pins.** Forty-four of 56 test-file pins differ from the clean checkout. The raw hash of the requirements file differs as well and matches the declared pin only after CRLF conversion. Use one documented canonical LF hash policy across both platforms. Verify all pins against the corrected commit, including any test pin that matches neither byte representation.
2. **Wrong manifest blob.** The inventory names `39dd6f324496b5b732d5884ed02233a1e533f58f` as the manifest producing blob. The frozen candidate contains `d51c2ef85ba47938b32b128b06402cd5a3cea6e7`. Omit the in-tree producing blob for the circular manifest entry and resolve its actual candidate blob and digest in the detached attestation. Keep the inventory's restoration policy explicit.
3. **Incomplete fixture and startup inventory.** Mandatory Gate A tests directly read five tracked inputs absent from the 17-artifact list. The machine evidence names their exact paths and blobs. Inventory those and audit the remaining mandatory fixture reads. Replace the nonexistent `scripts.startup_verification` entry with the exact supported startup command or declared test node IDs. Checkout availability does not make omitted files independently attestable.

The Windows and Linux mandatory sweeps remain pending ratification. The later detached attestation's absence was not a rejection criterion. No superseded sweep was used.

Reproduce collection and checks from the exact candidate worktree with the declared Python 3.11 pytest environment using `PYTHONPATH=. python /path/to/verify_inventory.py`.

[Decision](ratification.json) · [Raw verification](verification.json)
