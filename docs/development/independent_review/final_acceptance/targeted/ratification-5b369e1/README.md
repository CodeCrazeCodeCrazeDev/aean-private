# AEAN 5b369e1 targeted independent review

**INVENTORY_REJECTED. V1.0 NO_GO.** The 698-node inventory itself reproduced, including all 672 original nodes and 26 additions. All test-file pins, the requirements identity, 29 declared artifacts, and 135 static modules verified. The manifest and isolated startup passed. The supporting generator and attestation tests passed 16/16 and the separate implementation mutation battery passed 24/24.

No supplied transfer package was visible. Both exact commits and the previous independent rejection were verified locally following an authenticated read-only Git fetch. Candidate measurement used a detached worktree plus disposable copies from that worktree. The original candidate tree was clean after the generated startup output was relocated. No remote publication occurred.

## Remaining pre-sweep defects

- **Required evidence coverage is caller-selected.** Omitting the log map, a platform lane, document and evidence maps, or lane candidate provenance returned no rejection. Omitting or substituting ratification also returned no rejection. The synthetic preliminary record was accepted. Require an explicit final schema with required platform lanes, exact complete manifest and evidence coverage, independent ratification identity and lane commit/tree provenance. Reject preliminary records in final mode.
- **Content does not stay bound to the candidate.** The verifier rejects a wrong deferred blob, but accepts changed deferred working bytes when caller-provided hashes are refreshed and the authentic blob identifier is retained. Substitution of non-deferred fixture bytes passed without rehashing. Changing inventory or requirements and refreshing caller-controlled document hashes passed. Selecting a recognized binary method for a text entry passed. Derive expected coverage, policies, and digests from verified committed bytes. Verify every mandatory fixture and compare actual checkout content with those expected digests.
- **Wrong identity lookup directory.** The declared base checkout was pristine at the correct commit, but verification failed when the process ran from a different checkout. Resolve both source identity and artifact blobs against the supplied base.

Actual LF and CRLF checkout representations passed, and wrong blob, missing/malformed binding, missing declared log, wrong candidate, and node/dependency assertion changes were rejected. The prior defects were not carried forward as findings without reproduction.

Run `PYTHONPATH=. python /workspace/aean-offline-5b/probe.py` from the detached candidate. This uses synthetic records and disposable local checkouts only. The mandatory sweep and REL-03 qualification were gated on ratification. Final Windows and cross-platform evidence were not evaluated.
