# Failure and remediation register

| Finding | Reproduction and classification | Disposition |
| --- | --- | --- |
| Sparse cache parity on Devin tip | Five of 45 tests fail, covering loop passes, embedding norm, tied LM head and indexer gating. Raw top-k can order tied causal scores differently when full prefill includes masked future positions. | Replacing only LightningIndexer with the review baseline implementation produced 45/45 on a detached scratch worktree. The correction already exists at `20dd1c5a7f1b6df43eabda384782a49fee96c672` on the selected branch. No model change required there. |
| Historical baselines absent | Stage-0, bakeoff, benchmark receipts and other inputs remain unavailable. | Use original approved artifacts with provenance. |
| Ranker row equality | Shared offline regression still exercises three scalar-head exact batch-equality failures. | Keep assertions and benchmark results. Existing diagnostic is under `docs/development/RANKER_SCALAR_PROBE.json`. |
| Profile harness assumed full prefill output | Loop prefill returned a single last-position row. | Corrected the diagnostic to compare the final prefill row and single decode row for both routes. |

## Ranker scalar-head follow-up

The three identical-row failures reproduced with PyTorch 2.14.1 CPU. Replacing only the value, reward and uncertainty linear forward methods in memory with a row-wise multiply and reduction passed all 11 existing core-component tests, including both ranker training checks. The stock implementation passed eight.

Both tracked GRU checkpoints loaded strictly with the existing parameter keys. In 32 synthetic states per checkpoint, the stock implementation returned unequal outputs for every repeated-row batch. The row-wise alternative returned equal outputs for all 64 batches. Shallow PUCT with persistence selected the same action and escalation disposition in all 64 paired cases. Score vectors changed in 62 cases and the maximum absolute difference was 4.53e-7. This comparison is a numerical diagnostic. It does not test long search trajectories, decision quality, or all deployed backends.

Keep the candidate isolated. The small score changes matter to frozen trajectories, and the relevant historical replay artifacts remain unavailable. Mandatory regression and independent review remain open. See [machine evidence](EXPERIMENT_RESULTS.json).
