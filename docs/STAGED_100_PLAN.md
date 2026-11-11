# AEAN — all 100 improvements, staged implementation

Date: 2026-11-08. Scope: local, zero new spending. No messages, deployment or new model training.

This inventory covers all 100 requested items. It does **not** say all 100 capabilities are complete. Existing working components are retained. A bounded implementation label means software exists with scoped checks; it does not establish general entrepreneurial ability.

Priority order: execution/privacy (stage 9), inputs (1), evidence/memory (2–3), business gates (7), evaluation (8), then reasoning/model/data/efficiency improvements (4–6, 10). Implementation and measurement remain separate. Human outcomes, independent withheld challenges, vision understanding and useful specialist experts cannot be created by changing a status flag.

Completed changes in this delivery: input/currency/period/correction fixes; source attribution limits; transitive correction/deletion helpers; payment-report semantics; ownership-scoped final-state verification; real interruption tests and conservative reconciliation; label-free matched adapter inputs; offline dataset preflight; model measurement tools; frozen review protocol and 20-task preparation command.

The existing 18 workflow fixtures and published labels are development data. The new 10 reserved tasks share families with development; their values remain unopened until deliberate evaluation, but they are not an independently authored generalization benchmark. Human review and a consenting-owner experiment remain required to measure business benefit.

Use `scripts/staged_workflow_eval.py prepare --out <new-directory>` to freeze 20 synthetic structured-review tasks and `run --out <directory>` to evaluate development only. It refuses changed task files or implementation. The resulting review page records real human time only when someone uses it. Do not enter estimated or invented human results.

Training preflight is an offline review tool, not a grant of authority or automatic trainer integration. No training was started. Additional model changes must pass the repository's frozen evaluation procedure before promotion. The earlier standalone AWI phase-one results remain separate.

## Stages and acceptance requirements

### Stage 1: Inputs

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 1. ★ Unknown-value handling: distinguish missing information from an observed zero. | yes | [ops/intake.py](../ops/intake.py), [ops/fact_extractor.py](../ops/fact_extractor.py) | Missing, refusal and zero stay distinct in typed answers; downstream score defaults are not measurements. |
| 2. Currency-aware parsing: preserve KES 1,200 without silently changing its meaning. | yes | [ops/intake.py](../ops/intake.py), [ops/fact_extractor.py](../ops/fact_extractor.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 3. Period-aware quantities: distinguish daily, weekly, monthly and annual figures. | yes | [ops/intake.py](../ops/intake.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 4. Correction tracking: recognize when a new answer replaces an earlier answer. | yes | [ops/intake.py](../ops/intake.py), [ops/fact_extractor.py](../ops/fact_extractor.py) | Inline corrections replace value and period/currency; original utterance is retained. |
| 5. Ambiguity detection: ask one focused question when different interpretations change the decision. | yes | [ops/input_understanding.py](../ops/input_understanding.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 6. Date resolution: interpret “last Friday” using the recorded date and timezone. | yes | [ops/input_understanding.py](../ops/input_understanding.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 7. Entity matching: distinguish owners, customers, businesses and similarly named products. | partial | [ops/input_understanding.py](../ops/input_understanding.py) | Unicode normalization and collision detection; no general entity resolution or cross-language aliases. |
| 8. Table understanding: preserve relationships between headings, rows, values and footnotes. | partial | [ops/input_understanding.py](../ops/input_understanding.py) | One contiguous Markdown table, escaped pipes, headers and footnotes; unsupported layouts need review. |
| 9. Multilingual input evaluation: test English, Kiswahili and mixed-language business descriptions. | partial | [ops/input_understanding.py](../ops/input_understanding.py), [tests/test_staged_inputs.py](../tests/test_staged_inputs.py) | Five synthetic language fixtures; vocabulary flagging is not translation or validated fluency. |
| 10. Input confidence: flag uncertain extraction before it becomes a supposed fact. | partial | [ops/fact_extractor.py](../ops/fact_extractor.py) | Rule confidence labels, not calibrated probabilities of extraction correctness. |

Regression starting point: [tests/test_staged_inputs.py](../tests/test_staged_inputs.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 2: Evidence and research

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 11. Claim-level evidence links: connect each factual claim to its supporting passage. | partial | [ops/input_understanding.py](../ops/input_understanding.py) | Passage overlap creates a review link, never evidence of truth. |
| 12. Original-source tracing: identify when several websites repeat one source. | partial | [ops/research.py](../ops/research.py) | Original-source assertions need operator checking; arbitrary provenance chains are not automatically resolved. |
| 13. Source independence checks: avoid treating copied reports as separate confirmations. | partial | [ops/research.py](../ops/research.py) | Source overlap is detectable; hidden dependence can remain unknown. |
| 14. Counterevidence search: deliberately investigate what would undermine a recommendation. | partial | [ops/research.py](../ops/research.py) | Counterevidence query/attack paths exist; complete search coverage is not established. |
| 15. Failed-search records: preserve what was searched and what was not found. | yes | [ops/web_research.py](../ops/web_research.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 16. ★ Evidence-support verification: check whether cited material actually supports the claim. | partial | [ops/knowledge_ops.py](../ops/knowledge_ops.py), [ops/evidence_review.py](../ops/evidence_review.py) | Exact statements establish attribution only; semantic paraphrases and causal claims require review. Structured typed facts have separate checks. |
| 17. Evidence freshness rules: expire information according to how quickly it changes. | yes | [ops/evidence_guard.py](../ops/evidence_guard.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 18. Coverage maps: show which important questions remain unanswered. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 19. Research stopping rules: stop searching when another search is unlikely to change the decision. | partial | [ops/knowledge_ops.py](../ops/knowledge_ops.py) | No-new-support heuristic alone is not a measured value-of-information stopping policy. |
| 20. Reproducible research records: retain queries, dates, source versions and extraction methods. | yes | [ops/web_research.py](../ops/web_research.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |

Regression starting point: [tests/test_evidence_versions.py](../tests/test_evidence_versions.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 3: Memory

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 21. Separate memory categories: keep observations, claims, hypotheses and outcomes distinct. | yes | [ops/memory.py](../ops/memory.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 22. Dependency maps: record which conclusions depend on which evidence. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 23. ★ Correction propagation: invalidate dependent conclusions when their evidence changes. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py), [ops/memory.py](../ops/memory.py) | Fixed transitive helper propagation; persistent memory also invalidates descendants and bound execution. |
| 24. Deletion propagation: remove sensitive derivatives as well as original records. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py), [ops/memory.py](../ops/memory.py) | Fixed multi-hop deletion including an already absent root; production backup erasure is outside this local check. |
| 25. Access-preserving summaries: summaries inherit restrictions from their underlying sources. | yes | [ops/memory.py](../ops/memory.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 26. Historical reconstruction: recover what AEAN knew when it made a decision. | partial | [ops/memory.py](../ops/memory.py) | Time-scoped record views exist; complete external-world historical reconstruction is unmeasured. |
| 27. Contradiction storage: retain disagreements instead of silently choosing one version. | yes | [ops/memory.py](../ops/memory.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 28. Memory consolidation checks: verify that compressed summaries preserve important qualifications. | partial | [ops/memory.py](../ops/memory.py) | Consolidation fidelity checks are narrow heuristics; semantic preservation on fresh material still needs review. |
| 29. Retrieval relevance evaluation: measure whether memory returns the evidence the task needs. | partial | [ops/memory.py](../ops/memory.py) | Retrieval scoring exists; broad independently labelled relevance benchmark remains outstanding. |
| 30. Memory usefulness tracking: retire misleading or consistently unhelpful procedures. | partial | [ops/memory.py](../ops/memory.py) | Procedure failure/deprecation fields exist; prospective usefulness remains unmeasured. |

Regression starting point: [tests/test_evidence_chain.py](../tests/test_evidence_chain.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 4: Reasoning

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 31. Competing explanations: maintain multiple plausible accounts of the same observation. | yes | [ops/research.py](../ops/research.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 32. “None fits” option: allow rejection of all current hypotheses. | yes | [ops/research.py](../ops/research.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 33. Explicit mechanisms: explain how a proposed cause could produce an outcome. | partial | [ops/research.py](../ops/research.py) | Mechanism and boundary records are incomplete explanations, not demonstrated causal discovery. |
| 34. Falsifiable predictions: state what future observation would contradict a hypothesis. | yes | [ops/research.py](../ops/research.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 35. Assumption registers: expose assumptions separately from established facts. | yes | [eval/borrowed_methods.py](../eval/borrowed_methods.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 36. Sensitivity analysis: identify which uncertain input most affects the recommendation. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 37. Counterfactual reasoning: compare what may happen with and without an intervention. | partial | [ops/simulate.py](../ops/simulate.py) | Paired counterfactual simulations are not observed treatment effects. |
| 38. Calibrated confidence: compare confidence levels with actual correctness. | partial | [ops/selfmodel.py](../ops/selfmodel.py), [eval/model_measurements.py](../eval/model_measurements.py) | Binned calibration and duplicate-outcome checks exist; no claim that current predictions are well calibrated. |
| 39. Selective abstention: decline conclusions when evidence falls below a defined threshold. | yes | [ops/selfmodel.py](../ops/selfmodel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 40. Reasoning-effort selection: use extra computation only where measured benefits justify it. | partial | [eval/borrowed_methods.py](../eval/borrowed_methods.py) | Effort sweep now requires verified outcomes; measured usefulness still needed. |

Regression starting point: [tests/test_operator.py](../tests/test_operator.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 5: Neural measurements

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 41. Versioned architecture profiles: record exactly which optional features a checkpoint uses. | yes | [aean/config.py](../aean/config.py), [aean/weights.py](../aean/weights.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 42. Tokenizer coverage checks: measure handling of local names, currencies and business vocabulary. | partial | [eval/model_measurements.py](../eval/model_measurements.py) | Tokenizer round-trip and token counts can be measured without training; not language competence. |
| 43. Structured numerical inputs: represent values together with units and periods. | yes | [ops/intake.py](../ops/intake.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 44. Document structure inputs: preserve sections, tables and source boundaries. | partial | [ops/input_understanding.py](../ops/input_understanding.py) | Table structure is preserved locally; not an end-to-end multimodal document encoder evaluation. |
| 45. Measured attention configurations: compare existing KDA/MLA options under matched conditions. | partial | [aean/attention.py](../aean/attention.py), [tests/test_k3_borrow_verify.py](../tests/test_k3_borrow_verify.py) | Numerical implementation comparisons exist; matched task-quality improvement remains unmeasured. |
| 46. Expert utilization monitoring: detect experts that receive too much or too little work. | yes | [aean/blocks.py](../aean/blocks.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 47. Expert specialization evaluation: test whether experts learn useful differences. | partial | [eval/model_measurements.py](../eval/model_measurements.py) | Routing/domain association diagnostic added; useful specialization needs held-out ablation. |
| 48. Prediction-head calibration: evaluate uncertainty and risk heads separately from action accuracy. | partial | [eval/model_measurements.py](../eval/model_measurements.py) | Per-head binary probability calibration harness added; real checkpoint prediction/outcome data still required. |
| 49. Vision alignment evaluation: test whether visual features support correct business-relevant answers. | gated | [eval/local_model_battery.py](../eval/local_model_battery.py) | Existing synthetic signal probe is not visual business comprehension; suitable labelled evaluation needed. |
| 50. Context degradation measurement: determine where accuracy falls as inputs become longer. | partial | [eval/model_measurements.py](../eval/model_measurements.py) | Matched context-length harness added; actual checkpoint accuracy curve still needs bounded evaluation. |

Regression starting point: [tests/test_staged_measurement.py](../tests/test_staged_measurement.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 6: Dataset preparation

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 51. Dataset provenance: record origin, permitted use and transformations for training examples. | partial | [training/data_hygiene.py](../training/data_hygiene.py), [training/corpus_gate.py](../training/corpus_gate.py) | Current reviewed file hashes, owner, license attestation, consent status and expiry are enforced in stage-0 language and three text/tokenizer scripts. Trajectory and teacher paths still need separate integration. |
| 52. Training-data deduplication: prevent repeated examples from dominating learning. | yes | [training/data_hygiene.py](../training/data_hygiene.py), [training/corpus_gate.py](../training/corpus_gate.py) | Normalized duplicates are excluded from the admitted corpus; repeated file paths are rejected. Paraphrase deduplication remains unclaimed. |
| 53. Evaluation contamination screening: keep benchmark answers out of training material. | partial | [training/data_hygiene.py](../training/data_hygiene.py), [training/corpus_gate.py](../training/corpus_gate.py) | Protected evaluation exact/phrase fingerprints are enforced before text or tokenizer training. Review does not establish complete semantic contamination detection. |
| 54. Difficulty-based curricula: progress from simple decisions to interacting constraints. | partial | [training/pipeline.py](../training/pipeline.py) | Stage machinery exists; no measured curriculum advantage. |
| 55. Realistic tool-failure examples: teach recovery from missing, delayed or invalid results. | partial | [eval/borrowed_methods.py](../eval/borrowed_methods.py) | Failure fixtures exist; model training on them has not been performed in this change. |
| 56. Abstention examples: include cases where “insufficient evidence” is the correct answer. | partial | [eval/workflow_eval.py](../eval/workflow_eval.py) | Abstention fixtures exist; no claim the model learned them. |
| 57. Correction-following examples: teach the model to revise decisions after changed facts. | partial | [tests/test_staged_inputs.py](../tests/test_staged_inputs.py) | Correction fixtures exist; no claim the model learned them. |
| 58. Selective teacher distillation: learn from independently checked teacher outputs. | gated | [training/data_hygiene.py](../training/data_hygiene.py) | Teacher preflight rejects self-review; no authorized verified teacher dataset or distillation run. |
| 59. Regression-aware adaptation: reject improvements that damage protected capabilities. | yes | [ops/self_improve.py](../ops/self_improve.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 60. Reproducible training records: preserve seeds, configuration, data versions and checkpoint history. | yes | [training/pipeline.py](../training/pipeline.py), [training/data_hygiene.py](../training/data_hygiene.py), [training/corpus_gate.py](../training/corpus_gate.py) | Data admission receipts and source hashes are saved with language/tokenizer metadata. No new training run performed. |

Regression starting point: [tests/test_staged_measurement.py](../tests/test_staged_measurement.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 7: Business decisions

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 61. Pain-frequency estimation: distinguish occasional inconvenience from a recurring problem. | partial | [ops/business_gates.py](../ops/business_gates.py) | Reported pain frequency is not validated customer pain. |
| 62. Buying-behaviour tracking: separate compliments and interest from actual commitments. | partial | [ops/business_gates.py](../ops/business_gates.py), [ops/commercial.py](../ops/commercial.py) | Fixed unpaid/invoice/LOI confusion; an interview report never becomes observed payment. |
| 63. Owner-capacity checks: account for available hours, staff and delivery limits. | yes | [ops/operating_constraints.py](../ops/operating_constraints.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 64. Opportunity-cost comparisons: consider what the owner gives up by running an experiment. | partial | [ops/commercial.py](../ops/commercial.py) | Actual owner opportunity costs require measurements and a chosen alternative. |
| 65. Customer segmentation: test whether different groups have different problems and responses. | partial | [ops/commercial.py](../ops/commercial.py) | Cohort machinery exists; effects across real segments are unmeasured. |
| 66. Delivery feasibility checks: verify that the proposed service can actually be provided. | partial | [ops/operating_constraints.py](../ops/operating_constraints.py) | Dated constraints and delivery reviews exist; an actual service has not been proven feasible here. |
| 67. Cash-timing analysis: track when money would arrive and when costs would occur. | partial | [ops/entrepreneur.py](../ops/entrepreneur.py) | Cash timing simulations exist; assumed collection schedules require outcome validation. |
| 68. Joint adverse scenarios: combine lower demand, higher costs and slower delivery. | partial | [ops/entrepreneur.py](../ops/entrepreneur.py) | Stress models exist; joint adverse-case coverage and calibration remain bounded. |
| 69. Delayed-outcome reviews: include refunds, cancellations, complaints and repeat business. | yes | [ops/field_trial.py](../ops/field_trial.py), [ops/commercial.py](../ops/commercial.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 70. Evidence-based kill/pivot rules: stop or change direction when predefined conditions occur. | yes | [ops/entrepreneur.py](../ops/entrepreneur.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |

Regression starting point: [tests/test_business_decisions.py](../tests/test_business_decisions.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 8: Evaluation

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 71. ★ Mandatory final-outcome verification: judge the resulting state, not a completion message. | yes | [eval/borrowed_methods.py](../eval/borrowed_methods.py), [eval/agent_eval.py](../eval/agent_eval.py) | Missing verification context blocks workflow completion; record selectors are ownership scoped. |
| 72. ★ Twenty complete evaluation tasks: ten development cases and ten genuinely withheld cases. | partial | [scripts/staged_workflow_eval.py](../scripts/staged_workflow_eval.py) | 20 synthetic review tasks prepared, 10 reserved; same-template families are not an independently authored unseen benchmark or full venture trials. |
| 73. Matched rules baseline: compare the model with simple rules using identical evidence. | yes | [eval/borrowed_methods.py](../eval/borrowed_methods.py) | Adapters get identical copies without answer labels; rules are not a human comparator. |
| 74. Matched human comparison: compare recommendations under the same information and constraints. | gated | [eval/review_contract.py](../eval/review_contract.py), [eval/review_measurements.py](../eval/review_measurements.py) | Frozen paired comparison plus timestamp/exposure integrity audit; actual human baseline records still absent. |
| 75. Human review-time measurement: record actual checking and correction minutes. | partial | [eval/workflow_pilot.py](../eval/workflow_pilot.py), [eval/review_contract.py](../eval/review_contract.py), [eval/review_measurements.py](../eval/review_measurements.py) | Timestamp and active-duration validation added. Empty measurements remain unknown. Existing review HTML is not a complete paired-baseline collector. |
| 76. Appropriate-abstention scoring: distinguish justified caution from unnecessary refusal. | yes | [eval/workflow_pilot.py](../eval/workflow_pilot.py), [eval/review_contract.py](../eval/review_contract.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 77. Unsupported-claim severity: distinguish harmless imprecision from consequential fabrication. | partial | [eval/review_contract.py](../eval/review_contract.py), [eval/review_measurements.py](../eval/review_measurements.py) | Development/reserved reports expose minor/material/critical unsupported claims; severity still needs human adjudication. |
| 78. Repeated-seed evaluation: measure variability instead of relying on one successful run. | yes | [scripts/canonical_verdict.py](../scripts/canonical_verdict.py) | Existing seeded protocols remain separate; repeated timing of a deterministic answer is not independent training. |
| 79. Failure categorization: separate extraction, reasoning, tool, permission and measurement failures. | yes | [ops/knowledge_ops.py](../ops/knowledge_ops.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 80. Predeclared acceptance criteria: freeze success thresholds before examining results. | yes | [eval/review_contract.py](../eval/review_contract.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |

Regression starting point: [tests/test_staged_measurement.py](../tests/test_staged_measurement.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 9: Execution reliability

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 81. Authority-independent execution: keep permissions outside the model’s control. | yes | [ops/kernel.py](../ops/kernel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 82. Venture isolation checks: prevent one business’s information from affecting another’s records. | yes | [ops/kernel.py](../ops/kernel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 83. Consent revalidation: check consent immediately before an applicable action. | yes | [ops/kernel.py](../ops/kernel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 84. Pre-action budget reservations: reserve authorized resources before committing an action. | yes | [ops/kernel.py](../ops/kernel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 85. Idempotent actions: ensure retries do not repeat bookings, writes or spending. | yes | [ops/kernel.py](../ops/kernel.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 86. Cancellation propagation: stop queued work and prevent terminated workers from writing. | yes | [ops/kernel.py](../ops/kernel.py), [ops/hive.py](../ops/hive.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 87. ★ Actual interruption-and-restart tests: recover without lost evidence or repeated actions. | yes | [tests/test_staged_restart.py](../tests/test_staged_restart.py), [ops/kernel.py](../ops/kernel.py) | Actual subprocess exits tested during effect and after receipt commit; not a physical power-loss or distributed exactly-once guarantee. |
| 88. Uncertain-action reconciliation: investigate whether an interrupted action succeeded before retrying. | yes | [ops/kernel.py](../ops/kernel.py) | Interrupted effects retain reservations; operator reconciliation required; late completion cannot double-charge. |
| 89. Validated tool inputs and outputs: reject malformed arguments and unusable results. | partial | [aean/toolcall.py](../aean/toolcall.py), [ops/kernel.py](../ops/kernel.py) | Generic dictionary receipt and registered schemas exist; each provider still needs its own semantic contract. |
| 90. Controlled change rollback: restore a known working version after a failed improvement. | yes | [ops/self_improve.py](../ops/self_improve.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |

Regression starting point: [tests/test_staged_restart.py](../tests/test_staged_restart.py). Tests are synthetic and scoped; see the run report for what was actually executed.

### Stage 10: Operator experience

| Item | Status | Implementation | Remaining scope / acceptance |
|---|---|---|---|
| 91. Task-level resource accounting: measure runtime, memory, tool calls and monetary cost. | partial | [ops/kernel.py](../ops/kernel.py), [eval/review_measurements.py](../eval/review_measurements.py) | Review audit separates actual review seconds, runtime and spending; per-task peak memory/energy remains incomplete. |
| 92. Bounded parallel work: add workers only when their contribution exceeds coordination effort. | partial | [ops/hive.py](../ops/hive.py) | Worker utility gate exists; measured coordination gains are still needed. |
| 93. Source-overlap detection between workers: identify duplicated research effort. | partial | [ops/hive.py](../ops/hive.py), [ops/research.py](../ops/research.py) | Worker provenance checks exist; correlated private sources may remain undetected. |
| 94. Safe cache invalidation: discard cached answers when evidence, ownership or permissions change. | yes | [ops/evidence_guard.py](../ops/evidence_guard.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 95. Measured low-precision inference: adopt compression only after checking quality and hardware benefit. | gated | [eval/local_model_battery.py](../eval/local_model_battery.py) | Do not enable compression without matched hardware quality and latency measurements. |
| 96. Checkpoint compatibility checks: prevent loading weights into an incompatible configuration. | yes | [aean/weights.py](../aean/weights.py), [training/pipeline.py](../training/pipeline.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 97. Decision review cards: show the recommendation, evidence, uncertainties and stop rule together. | yes | [scripts/venture_decision_report.py](../scripts/venture_decision_report.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 98. Actionable failure messages: explain what failed and the smallest useful next step. | partial | [ops/kernel.py](../ops/kernel.py) | Specific errors and recovery directions improved; operator usability is not yet measured. |
| 99. Capability boundaries: show what AEAN has measured, failed and never evaluated. | yes | [eval/capability_register.py](../eval/capability_register.py) | Existing bounded implementation retained. Regression checks do not establish general ability or customer benefit. |
| 100. End-to-end audit replay: reconstruct a decision from its goal through evidence, approval, action and outcome. | partial | [tests/test_audit_replay.py](../tests/test_audit_replay.py), [ops/kernel.py](../ops/kernel.py) | Local hash-chain and selected workflow replay exist; complete external-action replay requires actual provider receipts. |

Regression starting point: [tests/test_operator.py](../tests/test_operator.py). Tests are synthetic and scoped; see the run report for what was actually executed.


## 2026-11-09 continuation

The text-data gate is now integrated into stage-0 language training and the language/tokenizer scripts. They no longer collect venture data by wildcard. See [training data gate](TRAINING_DATA_GATE.md). Trajectory and teacher trainers remain outside this text-only integration.

Actual paired-review logs now have timing, exposure-order and split-by-split severity checks. See [review measurements](PAIRED_REVIEW_MEASUREMENTS.md). No model training or human measurements were fabricated. The machine-readable inventory records the updated item scopes; older stage descriptions above are historical.
