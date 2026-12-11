# UCR-1 qualification audit

Date: 2026-11-30
Base commit inspected: `4d52d04d58be553a4f536637f73cebd4e8552f0c` `[REPO]`
External audit baseline: `d59412b7f539b69845e685332a513acc19bbb973` `[USER]`
Branch: `devin/megaplan-v2` `[REPO]`
Environment: Python 3.11.15, Windows 10 19045, `torch 2.14.1+cpu`, CUDA unavailable, low-memory CPU workstation `[MEASURED]`

Evidence labels: `[MEASURED]` executed in this worktree, `[REPO]` source/artifact inspection, `[USER]` operator/audit claim, `[EST]` estimate, `[NOT RUN]` not executed.

## 1. Qualification verdict

UCR-1 is now a **bounded, receipted integration harness over existing deterministic components**. It is not a new operational brain, not a neural controller, and not production qualification.

Qualified by this package:

- One synthetic local lifecycle executes all 12 stages: observe → ground → understand → predict → generate alternatives → evaluate → challenge → authorize → execute → observe outcomes → learn → improve/terminate `[MEASURED]`.
- Every stage has a durable hash-chained receipt in the existing Kernel SQLite store `[MEASURED]`.
- Resume after a simulated receipt-tail crash is idempotent: venture JSONL and tool receipts are not duplicated `[MEASURED]`.
- The deterministic founder baseline is visible inside the integrated run as an advisory card; it does not execute `[MEASURED]`.
- Synthetic inputs/results remain labelled `simulated`; simulated-only evidence cannot silently become empirical premise or real outcome `[MEASURED]`.
- External actions remain zero; the runtime never grants itself execution authority `[MEASURED]`.
- Candidate promotion and default-controller changes remain disabled `[MEASURED]`.

Not qualified:

- Better entrepreneurial decisions than the deterministic baseline — no frozen held-out evaluation `[NOT RUN]`.
- Neural participation in this operating path — none `[REPO]`.
- Real-world customer competence — no real customer outcome `[REPO]`.
- Production security or autonomous external-action authority — deliberately false `[REPO]`.
- Atomic cross-store crash recovery or complete semantic reconciliation — still open `[REPO]`.
- Unified business-state ownership and canonical versioned forecast ownership — still open `[REPO]`.

## 2. Audit finding classification

| Finding | Classification | Package status | Reproduction |
|---|---|---|---|
| `ExecutiveCore.tick()` abstain handling | rejected as a current crash defect | `choice.get(...)` returns `abstain`, fail-closed | `test_audit_executive_abstention_is_fail_closed` `[MEASURED]` |
| Unsupported hard constraint silently passes | confirmed | hard constraints now fail closed; soft/advisory remains visible | `test_audit_unknown_hard_constraint_fails_closed`, `test_audit_unknown_soft_constraint_is_visible_not_silent` `[MEASURED]` |
| Severe single risk suppressed by product heuristic | confirmed | factor ≥0.8 escalates to deep compute independently of product | `test_audit_severe_single_factor_escalates_compute` `[MEASURED]` |
| `AgentLoop.advance()` substantive stage evidence missing | confirmed design gap | low-level ladder remains structural only; UCR provides stage receipts/idempotence but does not certify semantic gates globally | covered by UCR stage receipts; no global production claim `[REPO]` |
| `AgentLoop.observe_result()` venture isolation | confirmed and fixed | prediction updates filter by `venture_id`; foreign prediction cannot resolve | `test_audit_observe_result_is_scoped_and_rejects_nonfinite` `[MEASURED]` |
| `AgentLoop.memory()` global episodic leakage | confirmed and fixed | Kernel events gain a venture-ownership projection; episodic memory uses `events_for_venture` | `test_audit_agent_memory_is_venture_scoped` `[MEASURED]` |
| Missing numeric error interpreted as calibrated zero | confirmed and fixed | calibration now counts only non-null numeric errors; unresolved text outcomes keep the unproven-domain penalty | `test_audit_unmeasured_result_does_not_read_as_zero_error` `[MEASURED]` |
| Missing/non-finite action estimates | confirmed at raw API boundary | strict typed UCR contract requires all seven estimates; non-finite values fail; low-level AgentLoop keeps explicit legacy defaults | `test_action_contract_rejects_missing_and_nonfinite_estimates` `[MEASURED]` |
| Selected candidate lacked dedicated adversarial check | confirmed and fixed | Executive tick records `selected_adversarial` after choice | `test_audit_selected_candidate_gets_adversarial_review` `[MEASURED]` |
| Callable could be swapped under permitted tool name | confirmed at raw kernel API | `TrustedToolRegistry` binds name→callable and rejects impostor callables | `test_trusted_tool_registry_binds_identity_and_policies` `[MEASURED]` |
| Irreversible tool without idempotency | confirmed at raw kernel API | irreversible or idempotency-required tools fail before side effect | `test_trusted_tool_registry_requires_irreversible_idempotency` `[MEASURED]` |
| Required evidence binding by action class | confirmed as boundary gap | registry can require `evidence_binding`; Kernel `require_task_evidence` still performs the runtime check | `test_trusted_tool_registry_binds_identity_and_policies` `[MEASURED]` |
| Actual-cost overrun cannot be undone | confirmed limitation, unresolved | Kernel detects/reconciles after execution; no provider-side preauthorization exists | no claim of prevention; still operator/budget-gated `[REPO]` |
| “No significant loss” treated as non-inferiority | confirmed statistical gap | separate powered non-inferiority guard added; frozen eval protocol unchanged | `test_promotion_guard_requires_noninferiority_power` `[MEASURED]` |
| Kernel actual-cost detection | confirmed limitation | retained as a residual operator/provider-control blocker | `[REPO]` |
| Prompt injection through neural path | not exercised | no neural model participates in UCR-1; remote/local LLM calls are absent from the qualified path | `[NOT RUN]` |

## 3. Architecture before and after

### Before UCR-1

```mermaid
flowchart LR
  subgraph Existing operational spine
    VJ[Venture JSONL\naean/memory.py] --> FT[Founder Tick\nrecommendation cards]
    VJ --> OL[Outcome Loop\nproposal/result/outcome pairing]
    K[Kernel SQLite\nauthority + receipts] --> FT
    AL[AgentLoop\nadvisory utility ranking] --> EC[ExecutiveCore\nadvisory tick]
    RE[ResearchEngine] --> K
    HE[HypothesisEngine] --> K
    SI[SelfImproveLoop] --> K
  end
  subgraph Unconnected intelligence candidates
    NN[custom neural backbone / rankers]
    QW[retired Qwen route]
  end
  VJ -. bridge only .-> K
  NN -. not on venture path .-> FT
  QW -. retired .-> FT
```

The components existed, but no single durable cycle connected observation, research, forecasting, adversarial review, operator authorization, local execution, outcome closure and capability measurement `[REPO]`.

### After UCR-1

```mermaid
flowchart LR
  S[typed CycleSpec] --> O[observe\nVenture JSONL]
  O --> G[ground\nKernel artifact/report]
  G --> U[understand\nResearchEngine + HypothesisEngine]
  U --> P[predict\nJSONL proposal + Kernel prediction]
  P --> A[generate alternatives\naction-candidate contract]
  A --> E[evaluate\nAgentLoop + FounderTick baseline]
  E --> C[challenge\nExecutiveCore constraints/adversarial]
  C --> Z[authorize\noperator review only]
  Z --> X[execute\nTrustedToolRegistry -> Kernel.execute_tool]
  X --> R[observe outcomes\nJSONL simulated result]
  R --> L[learn\nprediction error + beliefs + posterior]
  L --> I[improve/terminate\nSelfImproveLoop capability measurement]
  O -. stage receipts .-> RR[ucr_runs + ucr_receipts]
  G -. receipts .-> RR
  U -. receipts .-> RR
  P -. receipts .-> RR
  A -. receipts .-> RR
  E -. receipts .-> RR
  C -. receipts .-> RR
  Z -. receipts .-> RR
  X -. receipts .-> RR
  R -. receipts .-> RR
  L -. receipts .-> RR
  I -. receipts .-> RR
```

Implementation: `ops/cognitive_runtime.py`; typed boundary: `ops/action_contract.py`; tool boundary: `ops/tool_registry.py`; statistical deployment guard: `eval/promotion_guard.py` `[REPO]`.

## 4. Actual runtime call graph

The qualified call graph is deliberately narrow:

```text
UnifiedCognitiveRuntime.run(spec)
  validate_cycle_spec
    -> validate_action_candidates
  observe
    -> VentureWorkspace.add_evidence
  ground
    -> Operator.store_artifact
    -> Operator.submit_report
    -> Operator.verify_report/commit_report (synthetic fixture only)
  understand
    -> ResearchEngine.open_contract/add_hypothesis/link_evidence
    -> HypothesisEngine.record_phenomenon/propose
  predict
    -> VentureWorkspace.draft_experiment
    -> AgentLoop.predict
  generate_alternatives
    -> action candidate receipt only
  evaluate
    -> AgentLoop.choose
    -> founder_tick.tick over LedgerView + a declared metric registry
  challenge
    -> ExecutiveCore.compile_goal
    -> ExecutiveCore.tick
    -> ExecutiveCore.adversarial_review(selected candidate)
  authorize
    -> VentureWorkspace.review_experiment (operator input)
    -> Operator.spawn_task (synthetic task)
  execute
    -> TrustedToolRegistry.execute
    -> Operator.execute_tool
    -> registered local synthetic_measure callable
  observe_outcomes
    -> VentureWorkspace.record_result(basis='simulated')
  learn
    -> AgentLoop.observe_result
    -> VentureWorkspace.outcome_review
    -> belief.summary.metric_stream/summarize
    -> HypothesisEngine.update_evidence(kind='simulation')
  improve_or_terminate
    -> SelfImproveLoop.record_capability
  replay
    -> recompute ucr_receipts hashes
```

Disconnected or still advisory paths:

- `scripts/venture_cycle.py`, `scripts/outcome_loop.py`, `scripts/sleep_cycle.py` remain independent operational entry points; they are not subsumed by UCR-1 `[REPO]`.
- `AgentLoop.advance()` remains a low-level structural ladder and has no substantive evidence contract of its own `[REPO]`.
- The neural backbone, PUCT and trained ranker checkpoints are not invoked by the qualified UCR path `[REPO]`.
- `ops/brain.py` local model slot is empty; remote LLM calls are disabled unless operator-configured and were not exercised `[REPO]`.
- There is no unified atomic commit across Kernel SQLite and venture JSONL `[REPO]`.

## 5. Backbone and loop integration diagram

```mermaid
flowchart TB
  subgraph Deterministic qualified path
    Evd[Evidence + provenance] --> FS[FounderTick baseline]
    Evd --> RS[Research/Hypothesis]
    RS --> AL[AgentLoop ranking]
    AL --> EX[ExecutiveCore challenge]
    FS --> OR[Operator review]
    EX --> OR
    OR --> KR[Kernel authority + receipts]
    KR --> Out[Measured outcome]
    Out --> BL[Belief/prediction-error update]
  end
  subgraph Research-only neural inventory
    CB[custom backbone source]
    RK[trained economy ranker checkpoints]
    NB[Nanbeige route]
    QW[retired Qwen route]
  end
  CB -. no path .-> AL
  RK -. no path .-> AL
  NB -. no snapshot/path .-> AL
  QW -. retired/no weights .-> AL
```

## 6. Regression and security test results

Latest focused UCR/security suite on the final changed source:

- `tests/test_cognitive_runtime.py` + `tests/test_ucr_audit_findings.py`: **20 passed in 36.56s** `[MEASURED]`.
- Demonstration command: `PYTHONPATH=. python scripts/ucr_cycle.py --out <empty-dir>` completed with 12 stage receipts, replay valid, 0 external actions, and identical 0.01 prediction error to the deterministic baseline `[MEASURED]`.
- Broader focused regression suite (`ucr` + cognitive runtime + operator + tenant + JSONL bridge + store consistency + outcome loop): **335 passed in 61.20s** `[MEASURED]` on the final changed source.

Security/reliability properties covered by synthetic fixtures:

- fail-closed unknown hard constraints and visible unsupported advisory constraints `[MEASURED]`;
- abstention cannot authorize action `[MEASURED]`;
- non-finite candidate scores, predictions and outcomes fail `[MEASURED]`;
- venture-scoped prediction updates and venture-scoped episodic memory `[MEASURED]`;
- trusted callable binding, duplicate execution idempotency, mandatory idempotency for irreversible tools, and optional evidence binding `[MEASURED]`;
- corrupted UCR receipts fail deterministic replay `[MEASURED]`;
- rejected operator review never executes and records no tool receipt `[MEASURED]`;
- advisory mode cannot self-verify evidence, cannot proceed, and cannot execute `[MEASURED]`;
- synthetic-only evidence requires explicit `allow_simulated_evidence`; result basis rejects `counterfactual`/`missing` as a measured outcome label `[MEASURED]`;
- resume after receipt-tail loss does not duplicate workspace events or tool receipts `[MEASURED]`.

Not established: prompt-injection resistance (no prompt/model in path), provider-side spend prevention, independent tamper-proof audit anchoring, production tenant isolation, and full-suite clean-commit verification `[NOT RUN]`.

## 7. Synthetic lifecycle and baseline comparison

Command:

```bash
PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  python scripts/ucr_cycle.py --out <empty-directory>
```

Measured output on this workstation `[MEASURED]`:

| Property | UCR-1 | Existing deterministic JSONL baseline |
|---|---:|---:|
| Stage receipts | 12 | 0 |
| Replay valid | true | n/a |
| Realized metric | 0.43 | 0.43 |
| Prediction | 0.42 | 0.42 |
| Absolute prediction error | 0.01 | 0.01 |
| External actions | 0 | 0 |
| Default policy changed | false | n/a |
| Intelligence improvement demonstrated | false | false |

Interpretation: this is structural equivalence plus integration traceability. It is **not** a benchmark of better entrepreneurial intelligence. UCR executes more components and produces a replayable receipt chain; it does not change the measured synthetic outcome `[MEASURED]`.

## 8. Neural/Qwen qualification

### Qwen source status

The active branch no longer contains `aean/qwen.py`, `scripts/qwen_snapshot.py`, `eval/qwen_provider.py`, or the Qwen test suite `[REPO]`. Commit `67a25f8` retired the Qwen program by operator decision `[REPO]`. `aean/hf_route.py` currently registers only `nanbeige4_1`; no `qwen3_5` route is active `[REPO]`. The only tracked Qwen source artifact is the historical benchmark `data/founder_bench_v1_qwen_colab.json` `[REPO]`.

### Local snapshot status

A Hugging Face cache entry exists at `~/.cache/huggingface/hub/models--Qwen--Qwen3.5-2B/snapshots/15852e8c16360a2fea060d615a32b45270f8a8fc` `[MEASURED]`.

Local files measured `[MEASURED]`:

| File | Bytes |
|---|---:|
| `config.json` | 2,908 |
| `tokenizer_config.json` | 16,709 |
| `vocab.json` | 6,722,759 |
| `merges.txt` | 3,353,259 |
| `chat_template.jinja` | 7,755 |
| `video_preprocessor_config.json` | 385 |
| Total | 10,103,815 |

Tokenizer metadata parses locally: `Qwen2Tokenizer`, 248,044 vocab entries, 247,587 merge lines, 33 added tokens `[MEASURED]`. Config declares `model_type=qwen3_5`, text hidden size 2048, 24 layers, 8 attention heads, 2 KV heads, vocab size 248,320, bf16 `[MEASURED]`.

No `*.safetensors`, `*.bin`, `*.gguf`, or `model.safetensors.index.json` exists in that snapshot; weight bytes measured 0 `[MEASURED]`. `data/qwen3_5_2b` is absent `[MEASURED]`. Therefore local Qwen inference is impossible and peak model RAM/latency were not measurable `[NOT RUN]`.

Historical remote benchmark artifact, not local evidence `[REPO]`:

- Linux, Python 3.13.16, `torch 2.14.1+cu130`, CUDA available, 136 LLM calls, 1,216.5 wall seconds.
- Qwen raw/hybrid: S1 0.125, S2 0.0833; S3 acceptable 1.0; S4 raw 0.0 / hybrid 0.2; S5 pass rate 0.0.
- External actions and real customer contact: 0.
- All declared founder-bench verdicts except S3 were fail.

### Trained decision-head inventory

- `aean/typed_decision.py` explicitly calls itself untrained machinery `[REPO]`.
- `data/typed_decision_rhi.json`: typed head held-out correct choice/verified success 0.667 versus rules 1.0; no promotion `[REPO]`.
- `data/typed_s1_falsification.json`: learned softmax held-out 1.0 versus rules 0.875 on n=24 with explicit low-power caveats; this is not a venture-controller qualification `[REPO]`.
- Forty-eight `.pt` checkpoints exist under `data/` `[MEASURED]`, including economy rankers (`canonical_ranker_*`, `ranker_defer_frozen.pt`, `ranker_ordering_*`) and LM research checkpoints. These are not Qwen/AEAN entrepreneurial decision-head weights and do not participate in the UCR operating path `[REPO]`.
- No trained Qwen decision-head checkpoint was found `[MEASURED]`.
- No neural call exists in the UCR call graph `[REPO]`.

## 9. Canonical ownership status

The package narrows integration without claiming canonical ownership closure.

| Record family | Current owner in UCR path | Status |
|---|---|---|
| observations | venture JSONL evidence + Kernel artifact/report projections | partial |
| evidence | venture JSONL authoritative event; Kernel artifact/report grounding records | partial but consistent |
| business state | no unified authoritative owner | **open** |
| hypotheses | Kernel research board + `hypotheses2` | partial; `hypotheses2` lacks direct venture column |
| forecasts | JSONL proposal prediction + Kernel prediction | derived/partial, no canonical versioned forecast owner |
| decisions | JSONL operator review + Kernel events | partial |
| experiments | JSONL proposal/task linkage + Kernel task | partial |
| outcomes | JSONL result/outcomes | authoritative local spine for this demo |
| capability measurements | Kernel `capabilities`/self-improvement records | partial |
| runtime receipts | Kernel `ucr_receipts` | qualified only for UCR-1 |

Structural guarantees still false:

- atomic cross-store writes `[REPO]`;
- complete semantic reconciliation `[REPO]`;
- unified business-state owner `[REPO]`;
- canonical versioned forecast owner `[REPO]`;
- complete observation/capability ownership `[REPO]`;
- production-qualified crash recovery `[REPO]`;
- external-action authority `[REPO]`.

## 10. Remaining limitations

1. UCR-1 is a synthetic integration harness, not a production operating loop `[REPO]`.
2. One lifecycle cannot compare intelligence; only structural equivalence was demonstrated `[MEASURED]`.
3. Candidate utility estimates remain supplied estimates; AgentLoop is not a learned/calibrated economic utility model `[REPO]`.
4. FounderTick remains the deterministic operating baseline and is advisory only `[REPO]`.
5. Actual provider-side spend cannot be prevented by post-execution Kernel reconciliation `[REPO]`.
6. Kernel hash chains are tamper-evident locally, not independently anchored tamper-proof audit logs `[REPO]`.
7. Research/hypothesis state still has incomplete venture ownership in some schemas `[REPO]`.
8. Cross-store crash consistency is idempotent only for the tested receipt-tail case; it is not atomic commit `[MEASURED]`/`[REPO]`.
9. Advisory mode supports workflow inspection but deliberately does not self-verify or execute `[MEASURED]`.
10. The broader moving worktree contains unrelated planner/backbone changes; this audit does not qualify them `[REPO]`.

## 11. Operator-dependent blockers to first real customer outcome

The next gate is still **S1/S2 real-world validation**, not more neural architecture:

1. Operator selects the real venture/sector and a consenting customer-discovery path `[USER]`/`[NOT RUN]`.
2. Operator supplies warm contacts with lawful basis/proof and fills `data/private/contacts.csv` `[USER]`/`[NOT RUN]`.
3. Operator completes Netlify `NETLIFY_SITE_ID` and reviews draft artifacts/outreach `[USER]`/`[NOT RUN]`.
4. Operator approves one bounded experiment with budget cap, stop rule, falsifier, permissions and predicted metric `[USER]`/`[NOT RUN]`.
5. Operator executes the approved adapter path; the agent still never sends/deploys `[USER]`/`[NOT RUN]`.
6. Record one dated real result with source, `known_at`, receipt and realized metric `[NOT RUN]`.
7. Compare that real result with the preregistered prediction, then revise strategy `[NOT RUN]`.
8. Independent/consented review remains required for privacy/data-protection and external review gates `[USER]`/`[NOT RUN]`.
9. A frozen held-out decision benchmark is required before any learned model becomes the default controller `[NOT RUN]`.
10. A canonical business-state owner and versioned forecast owner remain prerequisite architecture work before claiming unified cognitive state `[NOT RUN]`.

## 12. Bottom line

UCR-1 now demonstrates that the existing deterministic components can be connected into one bounded, resumable, receipted entrepreneurial cycle. It does **not** demonstrate neural intelligence, real-world entrepreneurial competence, recursive improvement, or a superior replacement for the deterministic rules+VoI baseline.

The honest next substantive gate remains the operator-dependent S1/S2 path to a real customer outcome. Architecture expansion remains unjustified.
