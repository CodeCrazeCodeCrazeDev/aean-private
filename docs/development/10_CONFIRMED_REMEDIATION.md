# Confirmed defect remediation

Source batch `689533c9b523133ac2aa460644df6f8f38ada30e`. The change protects decisions about economic actions by requiring explicit inputs and keeping evidence scoped. The existing deterministic Executive and AgentLoop are the narrowest fit. The tests use only local fixtures. There is no change to provider trust, budgets, or release authority.

| Finding | State | Direct verification or open boundary |
|---|---|---|
| Unsupported hard constraints | Repaired | `tests/test_executive_decision_envelope.py::test_unsupported_and_malformed_hard_constraints_block`. Unsupported and malformed hard rules now deny. |
| Missing or non-finite utility input | Repaired for configured candidate classes | `tests/test_agent_loop_remediation.py::test_invalid_candidate_abstains`. Active candidates require a benefit and cost. Act also requires risk and irreversibility. Passive alternatives retain sparse estimates. |
| Adaptive compute suppression | Repaired | `test_high_risk_does_not_get_shallow_compute_with_zero_impact` and `test_compute_rejects_nonfinite_and_out_of_range_stakes`. Highest declared stake provides a floor and the maximum remains 48 simulations. |
| AgentLoop stage transitions | Partial repair | Venture and agent scope, explicit prior stage, mandatory note and atomic audit event verified. Entry into the limited stage requires independently recorded completion. Outcome and expansion evidence remain open. |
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
