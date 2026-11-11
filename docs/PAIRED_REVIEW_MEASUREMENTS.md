# Actual human review measurements

Added 2026-11-09 for items 74–77 and 91. No human review times or comparisons were invented.

The original frozen review contract and the 10 reserved task files remain unchanged. `eval.review_measurements.audit_reviews` adds a separate integrity report and split-by-split metrics; it does not rewrite the frozen thresholds.

Each human-unassisted and AEAN-assisted record must already satisfy the original contract: matching task/evidence hash, reviewer and source, actual review/runtime values, adjudicated correctness and abstention labels, verified outcome status, spending, unauthorized actions, privacy breaches and unsupported-claim severity.

For the new integrity audit, add timezone-aware `started_at` and `ended_at`. Active `review_seconds` cannot exceed the recorded interval. When one reviewer supplies both arms for the same task, their unassisted review must finish before their assisted review begins. Separate reviewers are preferable for limiting memory effects. Correctness cannot simultaneously be true when the response's abstention contradicts the expected abstention label.

Reports separately display development and reserved counts, correctness, minor/material/critical unsupported claims, appropriate/unnecessary/missed abstentions, actual review time, median runtime and spending. Empty groups remain unknown (`null`) where appropriate. A syntactically valid or historically passing comparison cannot be marked ready while measurement-integrity issues remain.

From the project root, with `PYTHONPATH=.`:

```text
python scripts/audit_human_reviews.py --protocol <protocol.json> --records <actual-records.json> --implementation-hash <evaluated-code-sha256> --out <new-audit.json>
```

The records file is an array of review objects, not estimated timings. The command refuses to overwrite an existing audit. Source logs and reviewer identity still need operator checking; timestamps and names are attestations, not independently authenticated human presence. The existing response-review HTML does not collect every field required by this paired baseline format; do not relabel that export as a complete paired comparison.
