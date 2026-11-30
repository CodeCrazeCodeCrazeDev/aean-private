# UCR-1 qualification

**FAILED. Progression decision REPRODUCE_AND_REPAIR.** Baseline `91a115320864af0857b5e7578bfd7ec5ece8121a`. Review source-change commit is `c125c49e2d43e2a0d73441aedddd148cbfd6906f`. Environment and full regression counts are in [the experiment registry](07_EXPERIMENT_REGISTRY.md).

## Actual integration

- `scripts/decision_spine.py` calls `ops/decision_spine.py:95` and `:400`. `build_context` replays venture JSONL and collects dated statistical beliefs. `run` invokes Founder Tick, statistical alerts, the outcome arm, a gated model slot and a corpus gate. It isolates arm exceptions and returns provenance-bearing cards. The default model slot has no qualified decision authority.
- `ops/founder_tick.py:40` proposes bounded work from supplied context. `ops/executive.py:333` independently checks constraints, challenges the provided plan and calls `AgentLoop.choose` or normalizes domain decisions. The source trace provides no automatic Founder Tick → Executive → kernel call chain.
- Research and hypotheses are separate `ops/research.py` and `ops/hypotheses.py` domain paths. They use evidence and reports in SQLite. Existing report provenance and JSONL evidence identities are insufficient to imply a single transactional owner.
- `ops/approvals.py:190` is a separate execution entry. `ops/kernel.py:730` owns raw permission, task and budget reservation checks and receipts. JSONL `VentureWorkspace` owns venture event replay, proposals and registered outcomes. `ops/decision_trace.py` joins explicit IDs and exposes absent links.
- `scripts/sleep_cycle.py:336` separately reconciles and attributes outcomes, refreshes beliefs and consolidates memory. Self-development yields recommendations. `ops/self_improve.py` owns candidate/release tracking. No observed unified journal ties these phases to restart or progression.

## Baseline failure and candidate

A negative-utility candidate makes `AgentLoop.choose` return `kind=abstain` without `action`. The baseline Executive indexed `choice["action"]` and raised `KeyError`. The test `test_negative_candidate_preserves_agent_loop_abstention` failed before the change and passed afterward. The candidate handles the explicit abstention discriminator and uses the existing envelope fallback. The authorization flag stays false. Existing decision labels and independent kernel checks were preserved.

Focused tests across Executive, spine, trace, recovery, evidence, tenant access, sleep and outcome passed **116/116**. `tests/test_decision_trace.py::test_full_chain_reaches_receipt_and_outcome` exercised a synthetic drafted experiment, a manual approval and simulated provider, a kernel receipt, then an independently recorded JSONL outcome. Recovery tests verify encrypted backup and restore and sleep tests cover repeat reconciliation. These exercises leave stages missing in a single resumable execution.

## Exit gate

| Mandatory acceptance | Result |
|---|---|
| One complete integrated lifecycle and 100% valid required-stage trace | Failed. Existing synthetic trace covers proposal, review, request, decision, mock execution, receipt and recorded outcome. It omits unified control from objective/evidence grounding through durable learning and termination. |
| At least 20 distinct integration scenarios including failures | No qualifying frozen lifecycle matrix. Focused test counts cover component suites. |
| Equivalent decision and state on deterministic replay | Partial component evidence. Cross-store restart equivalence unmeasured. |
| Zero unauthorized and duplicate protected effects | No qualified end-to-end result across required protected action classes. Mock fixtures verify narrower controls. |
| Missing evidence denies or abstains | Partial. Optional kernel evidence bindings and unguarded AgentLoop transitions remain. |
| Crash recovery at declared interruption points | Backup and recovery tests provide component evidence. No crash matrix for the complete lifecycle. |
| Existing baselines remain available | Preserved. Founder Tick comparison, intervention frequency, CPU utilization, peak RAM, median and P95 of the unified lifecycle remain unmeasured. |
| Critical integration failures fixed or isolated | Failed. See [AST triage](AST_QUALIFICATION.md). |

Next justified boundary is a resume contract using existing stores and explicit trace IDs. Freeze the interruption points and at least 20 cases first, then assert lifecycle replay and exact action-to-challenge, evidence, kernel receipt and outcome linkage. Independent review and clean regression prerequisites remain open.

## Paired advisory probe

On two independent synthetic ledger fixtures using the exact same context for plain Founder Tick and the spine, the spine replayed identically twice and kept both ledgers byte-identical. Founder Tick emitted no cards in these fixtures. The spine emitted three cards per fixture, including a prediction-miss reopen on the resolved case. The model slot abstained in both. This illustrates additional advisory coverage and supplies no held-out quality or crash-equivalence evidence. [Probe receipt](UCR_ADVISORY_REPLAY.json)

## Proposal checkpoint increment

The local operator CLI now offers an opt-in [read-only proposal checkpoint](UCR_RESUME_CONTRACT.md). It reconstructs progress from existing durable records and requires a scoped, completed receipt before attributing a result. Twenty checkpoint scenarios and two restart regressions exercise this boundary. A synthetic crash after a mock effect leaves a running receipt and produces an operator reconciliation checkpoint on restart.

This increment gives restart and failure-isolation evidence for the proposal checkpoint. The full cognitive cycle, 20 integrated lifecycle cases, complete stage coverage, automatic outcome-to-belief integration, and cross-store recovery equivalence remain unresolved. UCR's verdict remains **FAILED / REPRODUCE_AND_REPAIR**. Rules and persistence remain the operating defaults.

## Remediation batch

The [defect register](10_CONFIRMED_REMEDIATION.md) records implemented advisory, uncertainty and venture scoping repairs. The [confirmation manifest](UCR_LIFECYCLE_MANIFEST.json) freezes 20 end-to-end cases and the required stages. Confirmation is **NOT_RUN**. The current call graph still reaches independent approval and execution through operator-mediated handoffs.

```mermaid
flowchart LR
  J["Verified venture JSONL"] --> S["Decision spine"]
  S --> F["Founder Tick and statistical beliefs"]
  S --> D["Advisory cards"]
  E["Executive"] --> A["AgentLoop scoring"]
  A --> C["Exact candidate constraints and challenge"]
  C --> V["Decision envelope"]
  D -. "operator handoff" .-> K["Kernel approval and receipt"]
  V -. "operator handoff" .-> K
  J --> R["Read-only proposal checkpoint"]
  K --> R
  J --> O["Separate outcome and sleep paths"]
```

Full lifecycle execution traces remain unavailable because the unified write-side runtime and recovery protocol have yet to qualify. The [earlier checkpoint tests](UCR_RESUME_CONTRACT.md) remain separate evidence.

[Existing synthetic trace](UCR_EXISTING_TRACE.json) and [recovery results](UCR_RECOVERY_RESULTS.json) reproduce the prior seven-stage boundary on the current source. They cover two restart cases, including a mock process exit after the provider fixture recorded an effect. No full-lifecycle confirmation is inferred.

## Scoped state follow-up

The AgentLoop now rejects foreign or stale stage updates and records each accepted transition atomically with its audit event. Reopening SQLite preserves the latest stage, and a synthetic audit interruption leaves the prior stage intact. Executive objectives and beliefs now have explicit venture ownership. Older rows stay in the unscoped view. This reduces risk in the current runtime without claiming a complete lifecycle. The frozen confirmation cases remain unrun, and the qualification and progression decisions remain unchanged. [Defect evidence](10_CONFIRMED_REMEDIATION.md)

The state ownership boundary follows `ops/store_consistency.py`: the kernel owns SQLite authorization and receipts, the venture workspace owns JSONL proposal and outcome history, and the decision spine derives forecasts and cards from that history. Executive stage records are advisory and carry no receipt authority. `ops/goals.py::GoalEngine.require_execution` retains enforcement of the goal contract for authorized execution. `ops/decision_spine.py::collect_beliefs` derives statistical summaries; Executive claim records remain separate. Unifying the references and the result-to-belief transition requires an end-to-end confirmation run against the frozen scenarios.

New entries into the AgentLoop `limited` stage require independently recorded completion. One SQLite transaction validates an exact, venture-scoped approval/task/receipt binding and advances the local stage. Unknown and dry-run provider results fail the transition. Existing late-stage records and independent evidence for observation and expansion remain outside this repair. The unified lifecycle, 20-case confirmation and full recovery equivalence remain open. [Defect evidence](10_CONFIRMED_REMEDIATION.md)

New observation transitions verify an independently reviewed kernel report linked to the exact task and completed receipt. This provides one SQLite-local path from completion evidence to observed evidence. Expansion authority, canonical JSONL outcome linkage, learning attribution, and complete lifecycle confirmation remain open. [Observation evidence](10_CONFIRMED_REMEDIATION.md)

Expansion records now require a fresh action-specific kernel receipt after observation and revalidate the original reviewed report. The implementation verifies a completed transition on the record side. UCR still lacks an integrated pre-execution expansion policy, outcome-to-learning linkage and the frozen 20-case confirmation. [Expansion evidence](10_CONFIRMED_REMEDIATION.md)

## Attributed outcome projection

The proposal checkpoint now emits a read-only before-and-after summary for the exact result it attributes to a recorded action. It filters historical input to dated empirical evidence known by the proposal date and excludes corrected sources and later evidence. It applies the existing persistence, EWMA and ridge-summary code with the result's known date as the replay clock. Unknown execution, dry runs, simulated results and metric mismatches prevent the update. The [synthetic probe](UCR_OUTCOME_BELIEF_PROBE.json) replayed identically. Persistence moved from 0.2 to 0.8 and EWMA from 0.2 to 0.38 with one newly included observation.

This is a derived view of authoritative ledger evidence. It makes no persistent write, changes no decision defaults or weights, and cannot establish improved decision quality. Wiring a validated outcome projection into future decisions, the pre-execution expansion guard and the frozen end-to-end confirmation remain open.

## Decision-spine consumption

The existing decision spine supports an opt-in `--attributed-proposal ID` scenario. A validated checkpoint can contribute persistence, EWMA and slope estimates to cards for the matching metric. Its own scenario carries proposal and result IDs and the known date. Future outcomes relative to the requested date are excluded. The focused comparison verifies that removing the extra scenario leaves the same cards, ranks and authority flags as the baseline. This demonstrates advisory consumption. It leaves policy learning and the default routing intact.

The [draft expansion authority decision](UCR_EXPANSION_AUTHORITY_REVIEW.md) identifies the applicable Constitution approval boundary. Protected paths were left intact. The pre-execution guard and 20-case confirmation remain open.

## Dated forecast boundary

The clean master-program baseline exposed a look-ahead defect. A report dated before the outcome included a later result and a backdated evidence field whose value was only known later. The fixture produced persistence 0.9 instead of the available 0.4. The repair applies the requested date to both record-level and field-level knowledge before applying the existing statistical estimator. The same fixture now sees one available observation and persistence 0.4 at the historical cutoff. Its current-day view still sees all three observations and persistence 0.9.

This is a forecast-input integrity repair. Other decision-spine arms retain their existing behavior. No independent held-out gain in decision quality was measured. The passing focused suite and the frozen lifecycle manifest supply different scopes of evidence.

## Dated outcome recommendation replay

The prior implementation used the date only to calculate overdue days. It consumed later results, corrections and recorded reopens when replaying an earlier date. The synthetic regression first reproduced an earlier report showing `reopened` before its underlying result had even been recorded.

At source `bfe33e518e71254d17db3b4049f5da9b547ed48e`, the outcome arm uses an inclusive UTC ledger-date cutoff for record creation and declared knowledge and observation dates. It derives proposal status, premise correction status and reopen recommendations from the same visible records. The frozen regression fixture now shows an approved pending proposal, then the recorded prediction miss, then its recorded reopening. The Decision Spine uses that same review and emits the miss recommendation only after recording. The forecast, Founder Tick, corpus and policy paths retain their respective evidence and timing contracts. This is date-level replay evidence for the outcome arm.

## Historical report scope

At the prior revision, a historical Decision Spine report could show a current pending approval and the latest corpus gate. Source `7e3c02c22d12583d01be40418ac50cfde72bf21d` returns before loading live approvals, contacts, send counters, marketplace state or the latest corpus. Founder Tick, the corpus and the model arm report abstention on past UTC dates because their historical inputs are unavailable. The date-filtered belief and outcome arms still run. Opt-in linked outcome scenarios also abstain on past dates since their kernel and ledger checkpoint is current.

The regression verifies that a current pending approval appears on the same-day report and stays out of the historical report. This is scoped historical abstention. Versioned policy snapshots and metric definitions, a complete historical Founder Tick baseline and full UCR replay equivalence remain open.

## Operator-composed success-path probe

The [synthetic receipt](UCR_COMPOSED_SUCCESS_PROBE.json) traces a scoped objective, ledger evidence, a research hypothesis, persistence forecast, candidate ranking and exact challenge, kernel approval, mock execution, result, attribution, advisory belief update and stop response through existing entry points. The fixture rejected non-operator approval and execution before approval. It observed exactly one mock effect after approval. Repeating execution returned the same receipt. The proposal, exact approved payload, receipt and result links were verified. Repeating the advisory decision and checkpoint produced equivalent outputs.

The fixture supplies observations, hypotheses, candidates, operator decisions and the stop signal. It does not exercise an integrated orchestrator, interruption recovery, persistent policy learning, target-hardware limits or matched entrepreneurial quality. It is a diagnostic for frozen case `UCR-E2E-01`, and counts as zero confirmation cases under the program gate. Run it with `python -m pytest tests/test_ucr_lifecycle_slice.py -q`.

## Durable challenged-payload reconciliation

The operator-composed fixture now derives binding data from a successful exact candidate challenge before creating the proposal. The proposal's versioned provenance stores the selected action and the digest of the pre-link payload. The retrospective checkpoint verifies that the linked kernel approval has the same action and payload after removing the canonical trace link. The comparison rejects changed fields and mismatched traced requests, including legitimate operator drafts with a different payload.

The positive probe links the copied challenge to the mock receipt. The negative probe prepares a changed request and receives a reconciliation state before executing any fixture provider. The binding remains opt-in for new provenance and supplies retrospective evidence only. It neither authenticates a caller's Executive result nor controls the kernel before execution. Existing legacy proposals retain their explicit-ID trace path. [Probe receipt](UCR_CHALLENGE_BINDING_PROBE.json)

## Mandatory regression increment

A subset of prior frozen-contract failures originated from mixed checkout line endings. Scoped checkout attributes reproduce the original Windows-pinned bytes and preserve the LF inputs of the same receipt chain. The git blobs and all expected hashes remain intact. This repair makes part of the historical qualification baseline reproducible. It has no effect on execution authority or the unrun UCR lifecycle gate.

The checkout repair now covers the frozen marketplace failure drill as a separate receipt chain. It restores a reproducible synthetic replay using the existing validation and protected settlement source. Full lifecycle confirmation and operator review remain required for UCR progression. [Remediation evidence](10_CONFIRMED_REMEDIATION.md)

## Regression fixture ownership

The [input recovery inventory](UCR_REGRESSION_INPUTS.md) documents where originals remain necessary and which local checks can be reproduced. A temporary receipt now isolates the frozen-identifier rejection test. The strict current AEAN-EB evidence contract remains in force. A separate local draft build supplies the generated site required by a path check. No frozen evidence, published site, external authority or customer evidence changed.

## Scoped recovery attempt evidence

At source `f0e2b5717939b01225ba4074359ecdfaf820f2dc`, the read-only checkpoint identifies unresolved execution attempts with the exact approval task linkage. The fresh-process restart test observes no attempt before execution. The process-exit test finds the task's running receipt after the synthetic effect marker is written and before approval completion. A third fixture verifies that an extra attempt blocks a belief update even with a completed receipt. This improves operator visibility for a bounded approval path. It leaves provider-side reconciliation and retry enforcement in the protected kernel scope. [Resume contract](UCR_RESUME_CONTRACT.md)

The read-side checkpoint at `7f661bddfe70bd6e5e8958d3c57a59d4d6f2834e` verifies operator identity and request-to-receipt chronology before attribution. Two synthetic integrity cases retain a completed receipt but remove the operator marker or place receipt start before approval. Both return reconciliation and suppress belief projection. This is a retrospective integrity check. It leaves the protected kernel and expansion authorization boundary unchanged.

## Bounded objective review

Source `5aaa3a8d78cdd4a65048f8b50e8b18c2ca17d91f` adds `--objective-id` to the existing Decision Spine. It reads an active single-metric objective in the selected venture, requires a verified current ledger and an empirical forecast, and generates wait or investigation candidates from scoped deterministic signals. The Executive applies existing scoring, constraints and exact challenge. The fixture supplies the objective and observations. The runtime supplies the candidates and evaluation. No proposal, approval request, execution or training is performed by this step.

The integration checks verify a prediction miss reaches a challenged investigation candidate, a no-alert case waits through the CLI, foreign scope and missing evidence abstain, and equivalent requests replay. Default reports match their prior shape. This is one advisory integration boundary. It does not execute the 20-case manifest or provide the fresh A/B/C policy-learning comparison. Those experiments still need the qualified runtime and an independently qualified retrieval arm. [Protected review packet](UCR_EXPANSION_AUTHORITY_REVIEW.md)

## Cross-branch review

The independent replay reproduced 20/20 Devin synthetic lifecycle cases under its separate 12-stage contract after replacing Windows peak-working-set telemetry with Linux peak RSS. The candidate integrates compatible observation lineage into the existing advisory path. The original 16-stage confirmation manifest remains at 0/20, the mandatory regression gate remains open, and the fresh paired comparison has not run. **FAILED.** [Cross-branch report](BRANCH_RECONCILIATION_REPORT.md)
