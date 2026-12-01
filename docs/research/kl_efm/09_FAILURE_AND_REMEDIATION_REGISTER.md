# Failure and remediation register

| Finding | Reproduction and classification | Disposition |
| --- | --- | --- |
| Sparse cache parity on Devin tip | Five of 45 tests fail, covering loop passes, embedding norm, tied LM head and indexer gating. Raw top-k can order tied causal scores differently when full prefill includes masked future positions. | Replacing only LightningIndexer with the review baseline implementation produced 45/45 on a detached scratch worktree. The correction already exists at `20dd1c5a7f1b6df43eabda384782a49fee96c672` on the selected branch. No model change required there. |
| Historical baselines absent | Stage-0, bakeoff, benchmark receipts and other inputs remain unavailable. | Use original approved artifacts with provenance. |
| Ranker row equality | Shared offline regression still exercises three scalar-head exact batch-equality failures. | Keep assertions and benchmark results. Existing diagnostic is under `docs/development/RANKER_SCALAR_PROBE.json`. |
| Profile harness assumed full prefill output | Loop prefill returned a single last-position row. | Corrected the diagnostic to compare the final prefill row and single decode row for both routes. |
