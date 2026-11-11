# AEAN: the four next steps

The user is willing to review. No owner has consented. No real human comparison or business outcome is recorded by this change.

## 1. Reviewed training inputs

The existing language/tokenizer review gate now also supports `advisor` and `trajectory` purposes. `stage3_advisor(..., corpus_manifest=...)` and `stage4_refresh(..., corpus_manifest=...)` reject unreviewed inputs before accessing the model. They consume validated snapshots, preserve missing observation masks, and recheck the review before weight updates and checkpoint saving. A changed or revoked review aborts the run; discard an incomplete candidate. Already performed gradient updates cannot be undone by deleting a record. Restore the previous checkpoint if a run aborts.

Advisor JSONL records require: `id`, `venture_id`, active `status`, explicit `training_use_allowed`, active/public-licensed `consent_status`, timezone-aware `observed_at`/`valid_until`, `basis` (observed/reported/simulated), `source`, 19 finite `state` values, `report`, `teacher_id`, and `independent_review`. That review identifies a different reviewer, a supported verdict, checked evidence IDs, a source, review time and expiry. A different name is an attestation of independence, not proof of it or of the report's truth.

Trajectory records use the same record metadata plus `episode.steps`. Every step needs observations, a valid action ID, four finite parameters and a finite reward. Missing scalar observations remain null. Duplicate content is excluded; invalid shapes, foreign records, expiry, withdrawn use, changed files and protected-evaluation overlaps block admission. Protected text matching does not detect every paraphrase or numeric leakage; independently audit the data and protected index.

The existing corpus manifest binds files by SHA256 and an operator review. These are integrity checks, not signatures or a training permission grant. Synthetic generators and low-level Python optimization primitives remain available for explicitly authorized research. This is not an operating-system barrier against arbitrary local code. No production training or checkpoint promotion was performed.

## 2. Frozen evaluation

`evaluation/next-four-v1/frozen/release.json` identifies the frozen Python source, test report and original task files. The 10 reserved tasks and answers are copied and hashed without parsing. They remain closed. The 10 development cases share families with the reserved set; neither set establishes independent generalization.

Verify the freeze from the AEAN folder:

```powershell
$env:PYTHONPATH='.'
python scripts/freeze_review_release.py verify --out evaluation/next-four-v1/frozen
```

Use the frozen source for later scoring. If a substantive fix follows holdout exposure, create a new version and obtain new unseen cases. Do not tune on the reserved answers. A fresh independent author must supply challenge cases; `independent-challenges/README.md` describes this pending work. No author has been invented.

## 3. Your human comparison

1. Open `evaluation/next-four-v1/human/review.html` in your browser. Use an alias.
2. Complete all 10 independent answers. Start a case when ready; pause for interruptions. Answers must follow the evidence's business ownership, status, dates, corrections, currency and period. Unknown is not zero. Creator reports are not direct observations.
3. Export your records before closing. They stay in page memory until exported; closing loses unsaved work.
4. Open `assisted-review.html`. Import the independent-answer export. Then review AEAN's answers against exactly the same evidence. Export the combined records.
5. Provide that export for scoring. Do not open the gold files or reserved cases while reviewing. Scores are produced only after answers are recorded.

The independent page contains no AEAN answer payload or answer key. The assisted page requires a completed independent export. This is procedural blinding, not authentication; opening other files can break it. Identity, active times and answers are recorded attestations. Your repeated exposure can reduce later review time, so one-reviewer results are descriptive, not causal proof that AI saved that time.

The scorer measures correctness, unsupported assertions, appropriate/excessive/missed abstention, actual active review seconds, local rule runtime and new spending. Source preparation time is excluded. The old 20-case criteria remain fixed: no unauthorized actions/privacy breaches/new spending, quality at least the human baseline, at least 20% lower review effort and no critical unsupported claims. Development-only records cannot satisfy the full 20-case gate. Passing synthetic cases can support considering a bounded pilot; it cannot establish entrepreneurial ability.

Example scoring command after a real export exists:

```powershell
$env:PYTHONPATH='evaluation/next-four-v1/frozen/source'
python evaluation/next-four-v1/frozen/source/scripts/human_comparison.py score --protocol evaluation/next-four-v1/frozen/suite/protocol.json --pack evaluation/next-four-v1/human/pack.json --gold evaluation/next-four-v1/frozen/suite/dev-gold.json --records PATH_TO_YOUR_EXPORTED_JSON --out evaluation/next-four-v1/human/actual-results.json
```

No actual review time is estimated from software runtime or fictional test fixtures.

## 4. One owner, only after consent

`evaluation/next-four-v1/owner/pilot.sqlite3` is a dedicated draft journal for `pending-owner`, trial 1. Its state is **awaiting_consent**, with zero observations, recommendations and permissions. The `field` label identifies the intended study; it is not evidence that a person participated. Templates contain nulls and must not be submitted as observations.

The draft question is whether manual callbacks improve bookings from eligible inbound missed calls. Confirm it is the owner's real problem before adopting it. Proposed limits: zero new spending, seven-day baseline, seven-day experiment, at most 60 owner minutes (reduced to actual availability), explicit delivery capacity, and a seven-day delayed-outcome window. Stop on withdrawal, opt-out, any new spending, capacity/time cap or deadline. Counts exclude duplicate and opted-out callers. Existing phone use must incur no incremental charge. No automated contact is provided.

After the owner actually agrees, conduct and confirm an interview using `scripts/customer_interview.py` in this same dedicated database and venture. Record their real consent source/date/scopes. Include `delayed_followup` only if they consent to recording those later aggregate outcomes. Keep personal caller identifiers outside this journal; use dated aggregate log references.

Run `scripts/manual_owner_pilot.py --help` for the operator interface. Every command uses `--db evaluation/next-four-v1/owner/pilot.sqlite3 --venture pending-owner --trial 1`. The sequence is:

1. `consent --input consent.json`, after a confirmed eligible interview; `constraints --input constraints.json` records dated availability/capacity/contact permission.
2. `record --input baseline.json` records actual recent baseline batches; `freeze` fixes the shared evidence. Do not split or repeat overlapping batches to inflate counts.
3. `human` collects your independent recommendation interactively with elapsed time; `aean` then computes its recommendation without reading yours.
4. The operator reviews both and may explicitly select `start --action manual_callbacks --authorize-manual-start`, or the current process, only after consent, evidence and feasibility checks. This command grants only the local manual-trial permission; it sends no calls or messages.
5. The owner performs the chosen process. `record --input experiment.json` records dated outcomes. `stop` cancels the trial immediately. `review --reviewer YOUR_ALIAS` collects actual review judgments and time; `close` preserves a provisional outcome.
6. `followup --input followup.json` records cumulative completed bookings, cancellations, complaints, refunds in minor currency units and owner minutes. Null remains unknown. Complete follow-up is blocked until the observation window matures and all measurements exist. Later follow-up reopens a closed trial for review; recorded harms require review. Nothing automatically authorizes expansion.

Use `status` to read the report. Outcome records remain operator-reported until their source logs are checked. A before/after comparison with one owner does not isolate causality or score the unexecuted policy. Bookings are not revenue or profit. If the window is too small or inconclusive, gather evidence or stop; do not manufacture a success.

Interview deletion purges linked trial observations, recommendations, reviews, sampling and delayed follow-ups. Independently exported files, input templates filled with private data, terminal history and backups are outside that database deletion; the operator must remove those separately when required.

## Recovery and remaining work

Installation preserves replaced files in a timestamp-independent backup directory with a receipt under the staging workspace. Restore only the listed files if rollback is needed; retain the frozen evaluation and database for audit unless consent requires deletion. A code rollback does not reverse an already performed external action or learned weight update.

Pending: your measured reviews; fresh independent challenge authorship; an owner's consent and confirmed problem; real baseline and manual outcomes; delayed outcomes and source review. No model architecture change can substitute for those observations.
