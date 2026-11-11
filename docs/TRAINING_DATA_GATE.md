# Reviewed training inputs

Added 2026-11-09 for items 51–53 and 60 of the staged plan. No model training was performed while implementing this gate.

The language-model and tokenizer entry points previously collected local documents and venture ledgers by folder pattern. A local file is not automatically licensed for training, and a research/venture folder can contain restricted or evaluation material. They now require an explicit data-use review.

## Integrated entry points

- `training.pipeline.stage0_language(..., corpus_manifest=...)` validates external text before touching the model. A supplied `corpus_path` must be an admitted file in that manifest. Missing paths no longer silently select synthetic fallback data.
- `scripts/train_lm_baseline.py`, `scripts/train_text_lm.py` and `scripts/train_tokenizer.py` require `--corpus-review`. They no longer sweep venture folders into the corpus.
- The existing built-in synthetic stage-0 examples remain explicitly labelled synthetic. Zero steps report an unmeasured loss (`null`), not a fabricated loss of zero, and create no optimizer.
- Training/checkpoint metadata retains the data admission receipt and source hashes. This is data lineage, not a claim of model quality or an authorization grant.

## Review file contract

The review file is JSON, stored beside or above the explicitly listed data files. All paths are relative to its directory and must stay inside it after resolution. No wildcard, absolute path or parent-directory escape is accepted. Each file is limited to 2 MiB; a corpus is limited to 256 files and 16 MiB.

The top-level fields are:

| Field | Required content |
|---|---|
| `schema` | `aean-corpus-review-v1` |
| `venture_id` | One explicit owner identifier |
| `purposes` | `language`, `tokenizer`, or both, as actually reviewed |
| `files` | Explicit file records described below |
| `protected_evaluation` | A nonempty normalized-text/word-phrase fingerprint index |
| `review` | Operator review attestation, source reference, aware timestamps, expiry and payload hash |

Each file record includes `id`, `path`, full-byte `sha256`, `source`, `license`, `transformations`, `retrieved_at`, `valid_until`, `venture_id`, `training_use_allowed`, `consent_status` and `status`. The owner must match. Consent must be active or explicitly public/licensed, and the file must remain active. Time fields use timezone-aware ISO dates. Unknown permission, revoked consent, expired use or missing provenance blocks admission.

`protected_evaluation` is produced by `training.corpus_gate.protected_text_fingerprints` in the evaluation custodian's environment. Its fields are `method`, `width`, `exact` and `shingles`. The trainer only receives these fingerprints, not answer files. Normalized copies and matching contiguous word phrases are screened. This cannot detect every paraphrase. Hashes of short, guessable answers are not secrecy protection; protect the index itself.

The `review` object requires `by: "operator"`, `approved: true`, a nonempty `source` reference, `reviewed_at`, `valid_until`, and `payload_sha256`. The hash is `training.corpus_gate.digest` of the complete manifest **without** the `review` field. A code-generated hash does not constitute the human's review. The implementation does not generate approval or grant execution permission.

Changed file bytes or changed reviewed metadata invalidate the review. Normalized duplicate files are retained in the receipt but only one admitted copy feeds the trainer. Any other rejection fails the request rather than quietly using the remainder.

## Check without training

From the AEAN project root, with `PYTHONPATH=.`:

```text
python scripts/corpus_preflight.py <review.json> --purpose language --out <new-receipt.json>
```

This validates the data and writes a new receipt without displaying source text, creating a checkpoint or training. It refuses to overwrite an existing receipt. No review file for real customer data was invented in this delivery.

## Remaining boundaries

The review is an operator attestation, not a cryptographic identity proof. A payload hash detects accidental or unauthorized change relative to the record; someone who controls the review file can rewrite both. Filesystem protection and independent execution authorization must protect that boundary. The loader does not grant authority or determine legal rights.

Teacher/advisor training and trajectory-based world-model refresh are not yet integrated with this **text-only** gate. Their data formats and approval boundaries need separate work. Existing checkpoints are not retroactively certified, and source deletion cannot be claimed to erase information already learned by a model. Such checkpoints must be traced and separately reviewed for restriction or replacement.
