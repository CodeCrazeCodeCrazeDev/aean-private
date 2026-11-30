# Confirmed defect remediation

Source batch `689533c9b523133ac2aa460644df6f8f38ada30e`. The change protects decisions about economic actions by requiring explicit inputs and keeping evidence scoped. The existing deterministic Executive and AgentLoop are the narrowest fit. The tests use only local fixtures. There is no change to provider trust, budgets, or release authority.

| Finding | State | Direct verification or open boundary |
|---|---|---|
| Unsupported hard constraints | Repaired | `tests/test_executive_decision_envelope.py::test_unsupported_and_malformed_hard_constraints_block`. Unsupported and malformed hard rules now deny. |
| Missing or non-finite utility input | Repaired for configured candidate classes | `tests/test_agent_loop_remediation.py::test_invalid_candidate_abstains`. Active candidates require a benefit and cost. Act also requires risk and irreversibility. Passive alternatives retain sparse estimates. |
| Adaptive compute suppression | Repaired | `test_high_risk_does_not_get_shallow_compute_with_zero_impact` and `test_compute_rejects_nonfinite_and_out_of_range_stakes`. Highest declared stake provides a floor and the maximum remains 48 simulations. |
| AgentLoop stage transitions | Partial repair | Venture and agent scope, explicit prior stage, mandatory note and atomic audit event verified. Entry into the limited stage requires independently recorded completion. Observation requires reviewed evidence. Expansion records require a fresh, post-observation kernel receipt and revalidate that evidence. Pre-execution integration remains open. |
| Cross-venture prediction modification | Repaired in AgentLoop | `test_prediction_ownership_and_missing_error` verifies a foreign ID is rejected. Kernel research policy also applies for owned ventures. |
| Cross-venture episodic memory | Repaired in AgentLoop | `test_episodic_memory_only_returns_venture_events`. Episodic results narrow to event rows explicitly indexed to the venture. Ambiguous event entities are excluded. |
| Missing uncertainty error | Repaired in ranking | `test_prediction_ownership_and_missing_error`. The calibration fallback remains until a numeric error is available. |
| Exact selected candidate challenge | Repaired for Executive candidate branch | `test_challenge_uses_the_selected_candidate_and_its_constraints`. Challenge and hard constraints run on the selected normalized candidate. Other domain adapters retain their own routing. |
| Objective and belief ownership | Partial repair | Executive records use explicit venture ownership and existing tenant policy. Legacy rows stay unscoped. Reconciliation with other belief and goal authorities remains open. |
| Trusted callable registration | Open | Raw provider contract still requires independent hardening. |
| Mandatory protected-action idempotency | Open | Existing keyed paths remain narrower than protected-action coverage. |
| Required evidence and authorization bindings | Open | Existing checks and isolated tests are insufficient for all protected actions. |
| Cost bound before execution | Open | Provider-backed spending bounds remain unqualified. |
| Unknown external effects | Partial | Existing checkpoint surfaces reconciliation. Provider reconciliation and safe retry contracts remain open. |
| Cross-store consistency and restart | Partial | Master bridge and scoped checkpoint supply read-side evidence. Unified writes and crash equivalence remain open. |
| Statistical non-inferiority | Open | Earlier evidence and frozen evaluation contracts preserved. |

Independent review of these changes is pending. This batch provides no economic-effectiveness estimate and supplies no permission to invoke providers.

The first complete integration run exposed one marketplace candidate compatibility regression. Commit `7e3559a4d3c75040648bf1413cea082eb95ee701` explicitly admits the registered marketplace proposal kind while retaining the stricter score checks. The existing marketplace ranking and proposal test passed after this repair.

Five prior inference-parity failures shared a discrete-selection defect. Exact ties in Lightning Indexer's scores were resolved differently between the full causal rows and short cached prefixes. Commit `20dd1c5a7f1b6df43eabda384782a49fee96c672` consistently favors earlier positions for ties and adds a direct two-row regression. The three focused Loop Transformer files passed 88 tests. The reference selector now sorts its score row, so long-context efficiency still requires measurement. Frozen results, thresholds and model weights stayed intact.


## Venture state and transition follow-up

- `ae147977ff46d851b40b824197c525edc348ec5e` scopes stage reads to their venture and stage writes to the venture and originating agent. A repeated request naming an old stage cannot advance again. The state update and hash-chained event commit together. This deliberately changes the internal call contract: callers must supply `expected_stage` and a result note. The existing traversal test verifies every legal step and rejects each stale replay. New tests cover venture scope, missing note, rollback on an audit error and replay after a SQLite reconnect. The four focused files passed 306 tests. Result notes are assertions, so this patch leaves typed authority for commitment as an open gate.
- `d8bd15e646011766a437f5dfb5b9340a72652a31` adds nullable venture ownership to Executive objectives and beliefs in the existing SQLite tables. Existing records stay unassigned. The Executive's venture-scoped read and write calls use the existing independent research policies, and ResearchSystem passes the caller's principal through. Tests verify both legacy isolation and real tenant-policy denial. The five focused files passed 310 tests. The separate GoalEngine, statistical belief state, and global review tooling still require ownership reconciliation.


## Kernel completion evidence for the limited stage

Source `a0ce93c8a4524d0043521d9dead84edd49d28378` requires a completed kernel approval before the ladder records entry into `limited`. The existing approved payload carries `agent_action_stage_id`. The transition checks that the approval payload still matches its digest, that its task and successful receipt belong to the same venture and approval, and that the provider returned explicit completion without a dry-run flag. The lookup and stage update use one SQLite write transaction. No provider is called by the ladder.

The focused trace, operator, approvals and AgentLoop suite passed 305 tests. The traversal test rejects a note-only transition, an approved item without execution, and a completed item bound to another action. Two added cases deny an unknown outcome and a dry-run receipt. Existing stage rows were not migrated. The gate covers new transitions into `limited`. Independent evidence for planning, observation and expansion, and validation of older late-stage rows, remain open.

## Reviewed evidence for the observe stage

Source `1620f4e39410bdbb128f3bcc9e0fe7bd95314263` requires `observation_report_id` on entry into `observe`. The check retrieves the prior limited-stage approval from the transition audit event and revalidates the receipt. The report must be dated after execution, belong to that exact task and venture, and carry source artifacts. The existing evidence guard checks the current version and its supported review by a registered independent reviewer. The check uses the kernel research policy without committing standalone read audit events inside the stage transaction. The accepted transition records its report reference in the same transaction as the stage update.

The traversal fixture denies a missing report, an unreviewed report and a supported report for a different task. Commit `2f0f8e10ddb66817469c9ba16f3f92956670495d` adds a tenant-policy regression check for the transaction-preserving report read. The first full run found that the static tenant inventory requires direct guard calls. Commit `d94d586f9cbdc58ee4fcdf8fcc8d6ae9560f8abe` restored those calls and requires an open transaction for the new access path. The final focused suite passed 325 tests. Review establishes stored provenance and version integrity. Source authenticity, cross-store outcome ownership, and outcome-to-learning integration remain unverified.


## Expansion record verification

Source `119a737416792e58b3a2935e61eb380df9ec13f2` revalidates the recorded observation and requires a distinct completed kernel approval whose payload names the same action and targets `expand`. Request creation, approval and receipt completion must follow the recorded observation in that order. The stage update and evidence references commit together. The ladder continues to record progress only. It does not block a provider before execution. Existing provider authority checks and live defaults are intact.

The synthetic traversal rejects reuse of the limited approval, an expansion receipt obtained before observation, and an observation whose source version changed. It accepts a fresh, explicitly expansion-scoped receipt after the existing reviewed observation. The focused suite passed 339 tests. This verifies the recorded transition. An integrated pre-execution expansion policy and a complete lifecycle remain open.

The proposal checkpoint at `b96e660e691d295572042dd51bbd17758a25ae04` projects statistical belief changes from the exact admissible result. It requires an explicit completed provider result and validates outcome metric, empirical provenance and finite bounded values. The existing estimator processes only sourced pre-proposal history and that one result. The focused suite passed 74 tests. This derived view supplies attribution-to-belief evidence. It leaves live decision routing, persistent policy learning and cross-store write recovery unchanged.

The opt-in decision-spine path at `acb220105d5b928edb46b23b4ef52d954883f3fb` consumes the scoped outcome projection as an additional scenario on existing metric cards. Matching result references and known-date exclusion are verified. The focused suite passed 75 tests. Default cards, ordering and authority match the comparison baseline. A [draft authority decision](UCR_EXPANSION_AUTHORITY_REVIEW.md) documents the protected-path review required before enforcing expansion at execution.

## Frozen checkout-byte compatibility

Several original Gate A, business-strategy and software-selection hashes match their tracked content under CRLF checkout bytes. Other inputs in the same receipt graph match LF. This explains failures that a clean Linux checkout reported as content drift. The exact protocol blob at the original freeze commit `7a94659` still matches the repository's current normalized blob. Its CRLF checkout verifies against the original frozen digest.

Source `d692d50dfa8086849fcc1d102571b7f861283d84` adds narrowly scoped checkout attributes for the affected receipt chain. It does not change any tracked protocol, fixture, manifest, expected hash, source implementation or protected authority file. Fresh worktrees were created under both Git checkout profiles on Linux. This verifies checkout-byte compatibility under the two profiles. The target Windows runtime was not exercised.

Gate A's technical packet checks verify intact synthetic evidence. They grant no recruitment, payment, trial or other external permission. Operator review, participant consent and observed customer evidence retain their independent gates.

## Frozen marketplace Brain-outage replay

Source `6cb21271d6607b7c4a4dc925b0a4883e41215ae5` restores the checkout bytes expected by the existing marketplace receipt. The receipt pins six marketplace sources under CRLF and its replay script and test under LF. The Constitution explicitly normalizes line endings for protected pins. The protected settlement Git blob and its expected digest both remain intact.

A fresh checkout using `core.autocrlf=true` passed all 39 marketplace drill, settlement and Constitution tests. The bounded drill preserves the existing synthetic availability and authority claims. It supplies no new production independence or commercial authorization.
