# AEAN cross-branch reconciliation

The candidate repairs observation lineage in the existing advisory stack. **UCR remains FAILED and AST remains gated.** Devin's independently reproduced synthetic evidence has value within its frozen scope. Codex's separate confirmation manifest remains at **0/20**.

## Source and ancestry

| Ref | Inspected tip |
| --- | --- |
| master | d59412b7f539b69845e685332a513acc19bbb973 |
| codex/mdp-remediation | b54cac7d21551b960f11dd8588a26749b3e4e11a |
| codex/master-intelligence-ucr | 7e5f09b29644c632fba8812d42a569ab5e257f2d |
| devin/mdp-implementation-ucr | 6c3eab6e320246b3ad2e3f52dbe69f0dffc2510d |
| Candidate source | ea0621cfa6dc4254193a4252f6d31aabf445725c |

Master shares base `2a270f7` with all three development branches. The master/development unique counts are 20/258, 20/283 and 20/412 respectively. Remediation is the direct ancestor of Codex UCR (0/25). Devin shares base `7ec53d3` with both Codex branches (27/181 and 52/181 respectively).

## Source reconciliation

| Area | Codex path and responsibility | Devin path and disposition |
| --- | --- | --- |
| Runtime control | `ops/decision_spine.py:run` gathers advisory arms and optionally calls the executive. `ops/agent_loop.py` maintains separate stage and outcome state. | `ops/cognitive_runtime.py:CognitiveRuntime.run` drives twelve resumable stages. The synthetic execution path depends on changed kernel and approval interfaces. Keep the replay evidence as research pending a reviewed port. |
| Decision and challenge | `ops/decision_spine.py:_review_objective` hands off scoped candidates. `ops/executive.py:tick` and `ops/decision_trace.py` bind the selected challenge to an advisory decision. | The same modules diverged. Fixture-driven ranking, evidence adjustment and explicit challenge overlap. Retain the Codex chronology and challenge bindings. |
| Authorization | `ops/kernel.py` and `ops/approvals.py` retain current independent authority. | Synthetic trusted registry, reservation and approval changes depend on protected code. Leave changes in the source branch for review. |
| Observation and state | Existing SQLite observations and read-only `ops/observation_adapter.py:project_observations`; separate venture JSONL. | Port the compatible context fields from `3f34006` and project them through the existing adapter. Single observation INSERT replaces the committed insert/update pair. Optional metadata conveys neither authority nor evidence validity. |
| State ownership | Existing bridge and projection owners remain. | `2895c6a` pairs bridge atomicity with a protected kernel batch API. Cross-store consistency stays unresolved. |
| Outcomes and learning | Dated outcome reader preserves decision-time cutoffs. | Runtime uses `_stage_observe_outcomes` and `_stage_learn` for supplied measurements and attribution. Four outcome-to-decision and four transfer predicates reproduced. |
| World model | Decision Spine's scenario and model arms remain advisory. Rules and persistence are operating defaults. | Branch claims partial world-model qualification. Its synthetic replay supplies the prediction and supplies later outcomes, so it cannot establish forecast skill or calibration. |
| Self-improvement | Existing self-improvement path remains distinct from advisory invocation. | Reported single measured cycle and synthetic recommendations do not satisfy independent review, rollback, or repeated improvement gates. |
| Benchmarks | Frozen Codex 16-stage lifecycle and existing R001–R100 register. | A separate 12-stage lifecycle contract and selected regression exclusions. Keep both protocol IDs and denominators. |

## Actual candidate call graph

Solid links describe the locally exercised observation path. Dashed links denote source-traced or separately invoked paths. The isolated Devin runner is shown separately. The observation adapter is a library projection with no production caller found under `ops/` or `scripts/`. The candidate does not feed its new fields into Decision Spine or the authority kernel.

```mermaid
flowchart TD
  PF["PerceptionFabric.observe"] --> OS["SQLite observations"]
  OS --> OA["project_observations: read-only"]
  Context["Decision Spine build_context"] -.-> Run["Decision Spine run"]
  Run -.-> F["Founder Tick and dated outcome arms"]
  Run -. opt-in .-> X["ExecutiveCore.tick"]
  X -.-> T["Exact advisory challenge binding"]
  T -. separately mediated .-> A["Human approval and independent kernel"]
  AL["AgentLoop and venture outcome records"] -. separate invocation .-> O["Attribution and calibration"]
  D["Devin: CognitiveRuntime.run"] -. separate checkout .-> S["Twelve synthetic receipt stages"]
  S -.-> Q["Synthetic provider and fixture outcome"]
```

## Devin transition analysis

| Receipt stage | Supplied input and automatic behavior |
| --- | --- |
| observe | Objective and evidence arrive in the spec. The runtime finds or appends the evidence to the existing venture workspace. |
| ground | It creates or locates artifact and report rows. Synthetic fixture verifier registration, verification and commit occur inside the runner. Supplied conflict flags can stop progress. |
| understand | The runtime opens a research contract, creates or retrieves a supplied hypothesis, and links evidence. |
| predict | It drafts an experiment and records the supplied predicted value. |
| generate_alternatives | It inventories supplied candidates and their kinds. |
| evaluate | The advisory executive scores the supplied candidates with the runtime's available belief source. |
| challenge | It challenges the selected candidate and produces decision linkage. |
| authorize | Operator review is fixture input. Synthetic authorization follows the independent kernel path. Advisory mode has no provider authorization. |
| execute | The local synthetic provider produces a receipt. |
| observe_outcomes | A measurement supplied in the spec is recorded as the outcome. |
| learn | It links prediction and outcome and records calibration or learning evidence. |
| improve_or_terminate | It records a recommendation or terminal classification. Automatic promotion is disabled. |

`CognitiveRuntime.run` and `replay` track stage receipts in SQLite, while venture events remain in JSONL. The success case produced 12 ordered receipts and one synthetic tool receipt. Component-level failure cases have case-specific predicates. The aggregate defaults missing trace/replay/external-effect detail fields to true, so the aggregate cannot establish that every case traversed all stage receipts or independently checked every invariant.

## Frozen contracts and replay

- Codex requires 16 named stages on the successful path, explicit outcome attribution, contract validity, equivalent scoped state and decision on replay, interruption reconciliation, and zero unauthorized or duplicate effects. It records Founder Tick paired quality, latency, CPU, RAM, intervention and regression.
- Devin counts twelve stages and compresses objective, decision, attribution and termination into other receipts. The successful path asserts trace/replay, synthetic receipt count and disabled external actions or automatic promotion. Recovery, concurrency and denied/unknown outcomes use scenario-specific predicates. It collects resource timing and intervention counts. It does not furnish a paired Founder Tick quality result for the original gate.
- Each protocol has 20 similarly themed cases. The [machine evidence](CROSS_BRANCH_REPLAY_RESULTS.json) retains both exact case lists, the thresholds and their manifest digests so wording and authority assumptions can be compared case by case. No manifest was edited.
- On Linux the unmodified Devin UCR script fails at `psutil.Process.memory_info().peak_wset`. The published replay wrapper supplies process peak RSS via `getrusage` while preserving the case runner and manifests. Lifecycle 20/20, evidence adjustment 13/13, outcome to decision 4/4, and transfer 4/4. AST ran unchanged, 16/16. Peak memory is a process high-water mark and applies to the replay process. It is not provider sizing evidence.

## Learning and transfer

Published evidence adjustment and transfer traces are synthetic. Confirmed declining outcomes can change an advisory recommendation under Devin's authored adjustment rule. The pooled feature can transfer coarse decline across metric families, where the per-metric arm refuses to transfer. The supplied negative cases include insufficient confirmations and no fabricated demotion with supporting outcomes. These tests establish bounded responsiveness of that rule. The fresh, independently frozen A/B/C comparison remains unexecuted. Decision regret, calibration, economic value, safety and full review cost for that comparison remain unmeasured. The IBR-1 reports remain on the pinned Devin source under `docs/research/intelligence_bottlenecks`.

## Regression and exclusions

Both development branches used one Linux CPU test command and one dependency environment. The only selection expression was `not live and not network`. Test membership differs by source revision. Branch-local fixture bytes were preserved. See the [machine evidence](CROSS_BRANCH_REPLAY_RESULTS.json) for each failure, setup error and skip reported by pytest, the separately claimed 88 exclusions, and candidate deltas.

The failures span absent authentic checkpoints and corpora, frozen hash or evidence drift, and numerical assertions. The missing-artifact tests require authentic recorded inputs. Pin and receipt drift requires byte-level source and fixture reconciliation. Numerical ranker and attention-cache failures require isolated parity reproduction. The reconciled candidate does not lower thresholds or replace artifacts. Related prior recovery instructions remain in [UCR regression inputs](UCR_REGRESSION_INPUTS.md).

## Progression and blockers

| Gate | Remaining requirement |
| --- | --- |
| UCR | Port one integrated runtime against the frozen Codex contract, execute its 20 cases with replay and crash equivalence, restore the mandatory baseline and run a fresh A/B/C comparison. |
| Protected runtime and AST | Operator must explicitly review the expansion-authority ADR and any required kernel/approval and Constitution pin changes. Validate exact approval and provider binding, revocation, duplicate handling, and unknown effects under the reconciled path. |
| Historical artifacts | The custodian must provide verifiable originals where unavailable. Preserve dependent failures until the repository can recover those exact inputs. |
| ECA | The operator owns pilot scope, consent and customer participation. Independent review and the measured customer outcome remain external prerequisites. |
| NBI, WMI, CSI, EEI | Their dependency gates are not met. Keep existing negative research evidence and operating baselines. |

**Decision: REPRODUCE_AND_REPAIR.** Continue UCR; AST and subsequent development qualification remain gated. See [the proposed protected-path review](UCR_EXPANSION_AUTHORITY_REVIEW.md).

### Matched offline regression results

| Checkout | Passed | Failed | Skipped | Setup errors |
| --- | ---: | ---: | ---: | ---: |
| Master | 1,762 | 46 | 2 | 4 |
| Codex remediation | 2,337 | 43 | 8 | 4 |
| Codex UCR | 2,368 | 22 | 8 | 4 |
| Devin UCR | 2,718 | 50 | 10 | 4 |
| Review candidate, clean worktree | 2,369 | 22 | 8 | 4 |

The review candidate adds one passing regression test. Its failed and setup-error test IDs exactly match the Codex UCR baseline. The focused observation, evidence and Decision Spine run passed all 53 tests.

### Regression reproduction notes

Devin's published 2,590-pass regression selected five exclusion paths and used a regenerated typed-S1 fixture. Reapplying those path exclusions on the current pinned Linux checkout produced **2,705 passed, 39 failed, 10 skipped and 28 deselected**. The reported green run therefore remains unverified in this environment. The protected-path failure and three scalar-ranker exact parity failures also reproduced in isolation. The candidate passed all 27 focused Constitution checks. No numerical assertion, pinned byte sequence or protected path was changed.

The first candidate regression used an older worktree that materialized some committed CRLF-attributed paths as LF. It reported 42 failures. For example, the selection pilot's protocol digest and multiple frozen Gate A dependencies disagreed with their pinned values. A fresh worktree with the baseline checkout profile removed that comparison confounder. Keep both runs so checkout-induced evidence drift remains visible.

### Next eligible learning comparison

Use a single frozen candidate policy and exact decision-time information cutoffs. Predeclare a disjoint evaluation set of ventures and metric families, and keep scoring and outcome labels inaccessible to the candidate during evaluation. Compare no new experience, attributable belief updates, and those updates plus qualified experience retrieval. The same supplied observations and authority limits apply to each paired case. Preserve decisions, missing predictions, unsupported actions, operator corrections, CPU time and review time. Compare paired regret and correctness with intervals by independent venture, report calibration and total review cost, and reject promotion on a protected-metric regression. Freeze the case list, loss definitions, and thresholds before inspecting any outcome. The existing Devin cases are exposed and ineligible as fresh confirmation.
