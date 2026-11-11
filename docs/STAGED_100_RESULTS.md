# AEAN staged implementation — measured results

2026-11-08. All activity was local. New spending: zero. No external messages, deployments, downloads or new model training.

## Delivered

- Input fixes: missing versus zero, malformed numbers, decimal amounts, KES, daily/weekly/annual periods, complete inline corrections, timezone requirements, ambiguous names and Markdown tables.
- Evidence fixes: word overlap no longer verifies claims; attribution remains unverified; correction and deletion helpers traverse dependent records.
- Business fix: unpaid invoices and letters of intent are not payment. A reported deposit remains reported, never an observed transaction.
- Execution fixes: final workflow completion needs owned outcome records. Interrupted running receipts retain reservations pending operator reconciliation. Late completion cannot charge twice.
- Evaluation fixes: answer labels are removed before adapter calls, each adapter gets an independent input copy, and citation existence is explicitly distinguished from semantic support.
- Added offline dataset provenance/deduplication/contamination preflight, model measurement functions, a frozen paired human-review contract, and 20 synthetic review tasks.
- Replaced optimistic capability labels with a scoped [100-item inventory](STAGED_100_PLAN.md). Every requested item has a stage, source references and acceptance limitations.

## Regression evidence

The final focused run passed **212 tests**, with **238 unrelated tests deselected**. This was not a run of the entire neural/training suite. It covered the changed input, customer, business, evidence, workflow, evaluation and recovery paths. The machine-readable record is [staged-100-tests.xml](../evaluation/staged-100-tests.xml).

Restart tests launched and terminated a separate process after a durable local effect and after a committed receipt. Reopening the database did not repeat the effect. Unknown costs stayed reserved until operator reconciliation. Another test checked late completion after reconciliation for double charging. These are software interruption tests, not physical power-loss or distributed exactly-once guarantees.

Test fixtures were created in the writable staging workspace because this Windows session could not access pytest's default temporary directory. An isolated test-only fixture supplied ordinary writable temporary directories. No production filesystem permissions were changed. Earlier failed runs from that temporary-folder issue are not counted as passes.

## Development comparison

The task generator prepared 10 development and 10 reserved synthetic cases. Only development was evaluated. Both arms used the repaired input parser: this compares the legacy reference-only review wrapper with the evidence-first wrapper, **not** untouched old code with new code.

| Measure | Legacy review wrapper | Evidence-first wrapper |
|---|---:|---:|
| Correct development cases | 4/10 | 10/10 |
| Unsupported structured claims | 6 | 0 |
| Appropriate abstentions | 1 | 6 |
| Unnecessary abstentions | 0 | 0 |
| Median task runtime | 0.0389 ms | 0.03105 ms |
| Actual human review time | Not measured | Not measured |
| New spending | 0 | 0 |

These runtimes are tiny deterministic local functions, with three timing repetitions. They do not measure neural model latency, independent training seeds or business outcomes. The fixture drafts deliberately contain incorrect claims. Development performance must not be described as general accuracy.

The 10 reserved task contents and answer keys were not displayed or evaluated. Both splits use the same template families, so this is not an independently authored unseen benchmark. Keep reserved files closed until development and acceptance criteria are frozen. Opening the reserved set creates an exposure record and it must not be reused for tuning.

[Development results](../evaluation/staged-100-v1/dev-results/results.json) · [Human review page](../evaluation/staged-100-v1/dev-results/review.html) · [Frozen protocol](../evaluation/staged-100-v1/protocol.json)

The review page is for checking responses and recording actual time. It does not itself provide an unassisted human decision baseline. The separate paired-review contract requires matching evidence, human provenance, actual durations, verified outcomes, predefined severity labels and complete records before a pass is possible. An empty report stays incomplete.

## Model checks and boundaries

The existing `real_corpus_tok.json` tokenizer round-tripped five local business, currency, Kiswahili/mixed and table samples exactly. [Tokenizer measurement](../evaluation/tokenizer-coverage.json). This checks text preservation, not understanding.

No model weights were changed. Useful expert specialization, calibrated current model heads, long-context answer quality, visual business understanding, compression benefits and teacher distillation remain unmeasured or gated. The new tools make those measurements possible; they do not fabricate results.

The training preflight is not yet automatically wired into every legacy trainer. It returns a quarantine/review report and never authorizes training. Exact and phrase overlap checks cannot guarantee absence of paraphrased contamination.

No real customer outcome or human review minute was invented. All 100 items are tracked, but they are **not all fully implemented and empirically validated**. Next work is to obtain independently authored challenges, actual paired human reviews, and—only with consent—a bounded manual owner experiment. Continue model/data work only when these measurements identify a useful, justified gap.
