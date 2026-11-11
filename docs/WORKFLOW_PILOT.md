# Twenty-task AEAN workflow pilot

This is an offline, synthetic comparison of two **structured** workflows. It evaluates existing intake parsing and reference-only draft review against an opt-in evidence-first wrapper. It does not evaluate a trained generative model, all AEAN research gates, or real customer outcomes.

## What is compared

The current arm calls the existing `ops.intake.parse_answer`, including its USD default, then `ops.verifier.Verifier.audit_claims` without modifying either function. For review tasks, both arms receive an explicitly fictional operator draft. Some drafts contain deliberate mistakes: an irrelevant citation, conflicting records, a cancelled-booking count, or evidence belonging to another business.

The proposed arm uses the same intake parser with explicit currency, daily-period and correction handling. For draft review, it selects the requested fact from supplied structured evidence, checks venture ownership, availability date and active status, preserves reported versus observed provenance, and abstains on absent/conflicting evidence. It can correct a draft from an unambiguous supplied fact.

The synthetic evidence contains manually authored typed facts, available to both arms. Those annotations are not an automatic interpretation of arbitrary web prose. Their preparation effort is excluded from runtime/review proxies and must be measured before claiming a net labour saving. The private key determines whether a response is correct or unsupported; neither arm receives it. The existing full `ResearchEngine.synthesize` also has verification gates; the reference-only baseline must not be described as the full research engine.

The wrapper is in `ops/evidence_review.py`; it is not wired into production interviews or automatically deployed.

## Development and holdout

Run from `C:\Users\peterson\aean` with a new output directory:

```powershell
python -B scripts/evaluate_workflows.py --stage dev --output path/to/pilot
```

Inspect only the ten development tasks/results. Complete relevant mechanism tests before freezing:

```powershell
python -B -m pytest tests/test_workflow_pilot.py tests/test_research_observer.py tests/test_public_research.py tests/test_operator.py tests/test_customer_workflow.py -q -p no:cacheprovider
python -B scripts/evaluate_workflows.py --stage evaluate --output path/to/pilot
```

The second command checks that code matches the development run, writes `freeze.json`, then generates ten new held-out instances with a fresh random seed. It saves both arms' outputs before grading, checks that code hashes remain unchanged, and releases the held-out cases after scoring. A frozen directory cannot be reused for development/evaluation. Keep the original result, including failures; generate fresh instances for future work.

There is one case per known family in each split: currency/commas, daily payment, missing currency, explicit zero, corrected frequency, irrelevant citation, conflicting records, creator reporting, confirmed bookings and foreign-venture evidence. Instances have fresh values and some wording changes. Family templates and scoring rules are authored by the developer, so this is a procedural holdout within known families, not an independently blinded benchmark. Once released, the holdout is spent.

## Measures and decision rule

- **Correctness:** exact structured value, currency, period, provenance and valid source reference, or the expected clarification/abstention.
- **Unsupported claims:** emitted structured assertions not established by the synthetic evidence/key. A nonempty citation alone is insufficient.
- **Abstentions:** necessary and excessive, plus coverage on answerable tasks. An always-abstaining system cannot pass by avoiding every answer.
- **Completion time:** median warmed local runtime over 25 repeated, alternately ordered executions per task/arm. Initialization, model inference and human review are excluded. Repetitions improve timing stability, not the sample size.
- **Review effort:** source links to inspect and required corrections are automated proxies. Actual human review seconds remain `null` until a person uses the timed review sheet. Neither proxy nor runtime is labelled human labour.
- **Spending:** zero new spending. No network, model downloads, API calls, training or real customer data. The runner blocks Python socket connects and urllib requests while executing the arms; it is a local test guard, not a security sandbox for arbitrary untrusted code.

Before holdout generation, the technical rule is frozen: at least ten percentage points higher correctness, no increase in unsupported claims, no more than ten percentage points lower answerable coverage, no increase in excessive abstentions, and zero new spending. Actual human-review effort is a separate pending gate. Passing the small synthetic test does not establish production readiness or a commercial benefit.

## Results and timed review

The evaluator exports `Report.md`, `summary.json`, `results.csv`, raw outputs, all twenty task cards, freeze hashes and an event log. Deliberately difficult cases make the sample unsuitable for estimating real-traffic error rates.

Open `blind_review.html` locally for optional human review. It hides arm names and automated grades, shuffles the forty responses, measures active review time, supports pausing, and exports JSON. Keep `review_map.json`, scored results and the answer key away from a reviewer until they finish. This is an optional review tool, not a claim that an independent reviewer participated. Closing or reloading before export loses unsaved review records.

## Reply-time mechanism set

`eval/reply_time_cases.py` holds a separate, smaller set of twelve synthetic cases scoped to the `reply-time` venture. They exercise gates the pilot families do not: superseded/changed facts (a newer record's `supersedes` list), stale evidence (`valid_until` before the decision date), withdrawn records, missing units on structured facts, explicit zero versus absent answers, cross-venture evidence and intake corrections that replace quantity and unit together. Run it in a fresh output directory:

```powershell
python -B scripts/review_reply_time.py --output path/to/rt-review
python -B -m pytest tests/test_reply_time_review.py -q -p no:cacheprovider
```

The report's operator-work fields (`preparation_seconds`, `review_seconds`, `correction_seconds`, `corrections_made`) stay null until a person fills `operator_log_template.json` from a real review pass and reruns with `--operator-log`. Runtime is not a proxy for human effort.

`ops/workspace_review.py` bridges a real `VentureWorkspace` audit log into the same review path: evidence, result, outcomes and correction events become sources (corrections supersede their target); proposals, reviews and artifacts never do — a draft prediction cannot ground a claim. Facts labeled `simulated` or `counterfactual` are excluded from grounding. To ask a typed question of the real `reply-time` log:

```powershell
python -B scripts/review_workspace.py --workspace data/ventures/reply-time.jsonl --list
python -B scripts/review_workspace.py --workspace data/ventures/reply-time.jsonl --field responsiveness_mention_rate
```

The second command answers 0.55 with the result event's hash as citation; a question about `reply_rate` abstains because the log holds only an unrealized prediction. Free-text evidence claims are not typed facts, so they cannot ground a field answer — that limitation is visible in `--list` rather than hidden by paraphrase.

`ops/review_intake.ingest_reviews` now writes typed per-review coding fields (`responsiveness_mention`, `responsiveness_terms`, basis `inferred`, with the matched terms stored for operator audit), and `scripts/venture_cycle.py reviews --record-coding` appends one aggregate evidence event carrying `responsiveness_mention_rate`, `responsiveness_mentions`, `reviews_coded` and `coded_review_ids`. That aggregate is a groundable fact — the reviewer answers it with `epistemic='inferred'` and the coding event's hash as citation, and correctly refuses to merge it with a separately recorded result for the same metric.
