# AEAN evidence-chain protections

The [2 November version-hardening follow-up](EVIDENCE_VERSION_HARDENING.md)
documents additional source-review fingerprints, complete premise snapshots,
research freshness checks, privacy fixes and held-out evaluation isolation.

This update preserves the working components and closes gaps between evidence, decisions and execution. It does not establish real entrepreneurial ability. No owner consent, real customer outcomes, training, deployment, messages or spending were created by this work.

## What was already present when this work began

The initial focused run passed 424 tests. Existing working-tree changes already supplied the original audit fixes: perception missing-value handling and origin IDs; memory invalidation and summary clearance; reversible hypothesis status; combined business stress scenarios and conservative allocation; binned simulation calibration; explicit external-goal approval; unique self-prediction realization; isolated adversarial probes; source-overlap checks; terminated-worker checks; kernel execution receipts, atomic reservations, expiry and idempotency; research search-attempt/origin records; and frozen self-improvement contracts with local rollback pointers. Those components were retained.

## Connected safeguards added in this update

| Area | Enforced behaviour |
|---|---|
| Research | Empirical support requires a currently reviewed, intact, owned report. Explicitly labelling a simulation link `real_world` cannot turn it into empirical evidence. Synthesis includes reports linked to its contract, keeping unrelated findings out. Origin attribution stays provenance, separate from verification. |
| Perception | Fusion checks freshness at read time and returns unknown when no usable source weight remains. An observed zero remains a real value. |
| Memory | Raw/summary navigation, related records, historical beliefs, decay/integrity diagnostics and aggregate views share ownership and clearance checks. Corrections invalidate registered derivative chains; deletion purges those registered derivatives. |
| Hypotheses | Optional original source IDs prevent the same source from increasing a hypothesis twice. Input ranges are validated. These numerical updates remain heuristics, not calibrated truth probabilities. |
| Entrepreneurship | Reported operating prohibitions reach the shared decision policy. Commercial release additionally requires dated capacity, available time, lead validity and contact constraints; missing or expired information blocks it. Labour assumptions remain explicit opportunity-cost inputs. |
| Simulation | Invalid probabilities and nonboolean outcome labels are refused; an outcome cannot silently relabel an already assessed counterfactual. Existing combined economic stress checks and binned calibration remain in place. |
| Goals | A reviewed execution contract also freezes the objective. Changing the objective, metric or deadline invalidates the old execution context. Guardrails and the spending limit are checked against actual submitted arguments. |
| Self Model | Measurements can be filtered by evidence basis. A synthetic success history leaves observed capability unmeasured. Recorded cost remains unknown if any relevant cost is missing. |
| Adversarial Fabric | Existing isolated probes and source-overlap checks are preserved and included in regression validation. Test data is not inserted into the real observation stream. |
| Executive Core | The kernel checks current Executive hard constraints immediately before admitting a callable. Missing required numeric fields cannot silently mean zero. |
| Self Improve Loop | Review must follow canary measurements and is bound to the exact results. Later changes require re-review. Release review and rollback reject a different scope. Freeze cannot follow measured results. Rollback is a local version-pointer operation, not a deployed-code rollback claim. |
| Hive | Dependency existence is checked; unfinished dependencies block assignment. Blackboard updates are serialized, version checks occur under the write lock, and scoped reads refuse a mixed legacy database. |
| Kernel | Evidence-bound tasks recheck report versions, artifact snapshots, memory dependencies, ownership, expiry, goal contracts, dependencies and permissions. A stopped venture or cancelled task cannot run. Repeated keys do not repeat the callable. Failed calls retain uncertain cost reservations until explicit reconciliation. Cancellation during an admitted call is recorded honestly. |

## Evidence-bound execution interface

Use `Operator.bind_task_evidence(task_id, venture_id, memory_ids=[...], report_ids=[...], expires_at=...)` before the first execution attempt. The binding is immutable: changed evidence requires a new reviewed task. It does not grant permissions. A referenced report must be observed/reported, independently reviewed in the runtime's registry, and intact; simulation/inference cannot satisfy this empirical dependency check.

`execute_tool` checks the binding before invoking the supplied callable. The existing `goal_id`, `field_trial_id` and `commercial_offer_id` task payload routes also retain their separate current-state checks. There is no automatic inference of dependencies for arbitrary legacy tasks: callers must register the evidence their action relies on. The synthetic demo shows the supported path.

Failed tool calls keep their estimated cost reserved because a missing receipt does not prove nothing was spent. `reconcile_tool_receipt(receipt_id, venture_id, actual_cost=..., source=...)` records an operator's checked cost, releases that reservation and leaves the failed task nonexecutable. It does not repeat or reverse an external action.

## Real commercial preparation

New case inputs include `operating_constraints` with exactly:

- `available_minutes`: explicit nonnegative minutes available for this bounded case.
- `delivery_capacity`: explicit remaining capacity for the case.
- `qualified_leads` and `contact_allowed`: literal booleans.
- `source`: the dated record supporting these reports.
- `observed_at`: timestamp within the previous seven days.

Absence of a recognized prohibition in prose does not establish feasibility. Narrow phrase matching only blocks explicit prohibitions; arbitrary language interpretation remains limited. Corrections to the interview invalidate its frozen case.

`approve_offer(case_id, offer_id, review={"reviewer": ..., "source": ..., "seconds": ...})` requires actual, positive measured review time for field cases and rejects review beyond the case's declared capacity. Review is tied to the exact offer hash. These are operator attestations: a name and elapsed-seconds field do not establish that a human actually reviewed the source.

The commercial CLI now uses `approve --case <id> --offer <id> --data review.json`. Create input supports `review_capacity_minutes` (default 30) and `followup_days` (default 30 after the action deadline). A follow-up window cannot be marked complete early. Reports remain provisional until the declared window and reviewed follow-up evidence support a narrower conclusion. Authentic payment, refund, support and delivery observations can still be recorded after closure; they invalidate prior lessons instead of being hidden.

Old cases without explicit capacity or field-offer review remain readable, but cannot silently gain execution authority. Prepare a new reviewed case instead of changing a frozen snapshot. Database changes are additive; this work does not alter the existing real-owner journal or invent consent.

## Reproduction and interpretation

Run `python -m pytest tests/test_evidence_chain.py` with the repository's `AGENTS.md` environment settings. The integration test suite exercises correction/deletion cascades, privacy surfaces, review/hash changes, expired/cancelled execution, false simulation promotion, same-evidence idempotency across two connections, capacity limits, review capacity, delayed follow-up and rollback.

Run `python scripts/evidence_chain_demo.py --out <new-directory>` for an auditable fictional workflow:

goal → reported fixture evidence → reviewed report → memory conclusion → bound task → kernel-admitted local record → idempotent replay → source correction → blocked execution → deletion → synthetic-only capability record.

`scripts/commercial_demo.py` and `scripts/field_trial_demo.py` remain fictional companion demonstrations. Their source labels, observations, receipts and reviewers are fixtures. Actual human review effort and business benefit remain unmeasured.

## Limits that remain explicit

- Direct SQL access and arbitrary Python code share a trusted local process. These APIs are not an operating-system sandbox or authentication service. Runtime operator identity must remain outside untrusted workers; downloaded code must not run in that process.
- Several legacy component tables still require dedicated venture databases. The updates do not certify every legacy API for shared multi-tenant operation.
- Source hashes preserve identity and detect changes; they do not prove authenticity, causal explanations or source independence. Source lineage and review judgments require substantive checking.
- A local callable already admitted can finish after cancellation or revocation. AEAN records that fact; it cannot undo a real side effect. External adapters need their own idempotency and bounded-cost contracts. None are enabled by this update.
- Memory deletion covers registered dependencies, not unknown copies, filesystem exports, backups or another service. Dependency registration is essential.
- Self-improvement freezes case identifiers and local version references. It cannot prove an evaluator never saw a case or that supplied measurements are authentic. A local pointer rehearsal does not validate deploying or rolling back real code.
- Economic stress magnitudes, source quality, capability confidence and opportunity rankings remain assumptions/heuristics. Actual customer value requires a prospective, consenting-owner experiment with a genuine human comparison.
