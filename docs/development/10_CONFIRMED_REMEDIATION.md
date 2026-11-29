# Confirmed defect remediation

Source batch `689533c9b523133ac2aa460644df6f8f38ada30e`. The change protects decisions about economic actions by requiring explicit inputs and keeping evidence scoped. The existing deterministic Executive and AgentLoop are the narrowest fit. The tests use only local fixtures. There is no change to provider trust, budgets, or release authority.

| Finding | State | Direct verification or open boundary |
|---|---|---|
| Unsupported hard constraints | Repaired | `tests/test_executive_decision_envelope.py::test_unsupported_and_malformed_hard_constraints_block`. Unsupported and malformed hard rules now deny. |
| Missing or non-finite utility input | Repaired for configured candidate classes | `tests/test_agent_loop_remediation.py::test_invalid_candidate_abstains`. Active candidates require a benefit and cost. Act also requires risk and irreversibility. Passive alternatives retain sparse estimates. |
| Adaptive compute suppression | Repaired | `test_high_risk_does_not_get_shallow_compute_with_zero_impact` and `test_compute_rejects_nonfinite_and_out_of_range_stakes`. Highest declared stake provides a floor and the maximum remains 48 simulations. |
| AgentLoop stage transitions | Open | Existing ladder still lacks typed evidence and a scoped transition guard. |
| Cross-venture prediction modification | Repaired in AgentLoop | `test_prediction_ownership_and_missing_error` verifies a foreign ID is rejected. Kernel research policy also applies for owned ventures. |
| Cross-venture episodic memory | Repaired in AgentLoop | `test_episodic_memory_only_returns_venture_events`. Episodic results narrow to event rows explicitly indexed to the venture. Ambiguous event entities are excluded. |
| Missing uncertainty error | Repaired in ranking | `test_prediction_ownership_and_missing_error`. The calibration fallback remains until a numeric error is available. |
| Exact selected candidate challenge | Repaired for Executive candidate branch | `test_challenge_uses_the_selected_candidate_and_its_constraints`. Challenge and hard constraints run on the selected normalized candidate. Other domain adapters retain their own routing. |
| Objective and belief ownership | Open | No migration or new authority. |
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
