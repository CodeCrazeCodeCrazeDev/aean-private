# INVENTORY_REJECTED — 6bbdd44

The replacement fixes the previous in-tree test and dependency pins and lists 29 artifacts. Collection matched 698 unique IDs, including all 672 baseline IDs and the 18 effect plus eight attestation additions. The sorted node hash and 135-module closure both reproduced. The manifest and clean isolated startup passed, as did all eight supporting generator tests. The objective pipeline test has identical committed blobs at both candidates; historical working-tree bytes were unavailable.

Two pre-sweep integrity checks fail:

1. **Wrong deferred blobs pass.** `scripts/verify_release_attestation.py:66–80` checks the digest and presence of each binding but ignores its Git blob field. The offline synthetic check changed only that field, separately for the manifest and remediation register. The verifier returned an empty rejection list both times. It rejected missing bindings, wrong digests, changed file content and a wrong candidate. Derive each expected blob from the attested candidate Git tree and require equality, with regression coverage for both deferred entries.
2. **Inventory identity still varies by checkout.** The handoff's `8116d9bd…` is the CRLF byte hash. The committed LF representation hashes to `f34be34c…`. The generator and verifier pin raw working-tree bytes for the inventory. Use the same canonical LF or exact committed-blob policy on both platforms and require the canonical pin to match both pristine checkouts. Keep raw evidence logs byte-exact.

The synthetic check can be reproduced using `PYTHONPATH=. python /path/to/check_deferred_binding.py` in the frozen candidate worktree. It writes only temporary copies and performs no acceptance sweep. The release/tool path did not change in this inventory replacement; release-control code did. The final detached attestation's absence is not a reason for rejection.

[Decision](ratification.json) · [Inventory evidence](verification.json) · [Deferred binding check](deferred_binding.json)
