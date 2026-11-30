# Draft decision on expansion authority

**Pending operator review.** The Constitution pins `ops/kernel.py` and `ops/approvals.py`. The development protocol requires an operator-reviewed ADR before repinning. The published expansion transition at `8e97847` verifies records after execution. It cannot enforce eligibility before the provider runs.

The proposed boundary is within the kernel's reservation transaction, after tenant, task and permission validation and before the reservation is committed. For an explicitly expansion-scoped request, the kernel should validate the exact venture, action, observation, approved payload and current evidence version. The existing approval record and reviewed report should supply the authority and evidence references. The local ladder would continue to record progress. An advisory scenario would supply no authority.

Review should establish how to identify every applicable protected expansion without relying on an optional caller label. It should also define when revocation and evidence correction can still prevent an effect, and which provider outcomes require operator reconciliation. The proposed negative cases cover pre-observation execution, expired or foreign approval, edited evidence, duplicate execution, unknown effects and cross-venture action IDs. Simulated providers are sufficient for these tests. No live action is proposed.

The operator must review this enforcement scope and authorize the protected-path change and pin update before implementation. Implementation, qualification and automatic progression remain open.

## Operator review packet

**Decision requested.** Approve or reject this scoped change to `ops/approvals.py::Approvals.execute` and `ops/kernel.py::Operator.execute_tool` and the corresponding two digest updates in `audit/aean_constitution_v1.json`. The implementation must add a reviewed entry to `docs/AEAN_ARCHITECTURAL_DECISIONS.md`. Existing protected paths and hashes remain intact until authorization. This packet does not request deployment, live execution, or a new capability promotion.

### Scope and enforcement

| Boundary | Proposed acceptance contract |
|---|---|
| Protected class | For the initial release, any existing `EXECUTE_KINDS` provider operation on the AgentLoop expansion path must carry a persisted, venture-owned expansion binding from the reviewed approval. Other tool paths retain their existing restrictions. The AgentLoop path must have no unclassified fallback to a generic execution path. Qualification is limited to the covered path until every provider route is inventoried. |
| Approval task | `Approvals.execute` establishes the venture, action ID, target stage, exact action kind, frozen argument digest, approval ID, observation report ID and version references on the reservation task. A mutable call argument or optional tag supplies no authority on its own. |
| Observation | The action must have reached observe after the scoped limited receipt. Recheck the report ID, evidence context digest, independently supported review, unchanged source artifacts and nonretracted outcome under the reservation lock. |
| Kernel payload and provider | `execute_tool` verifies tenant, task ownership, held approval and grant, expiry, request digest, classified provider identity and approved argument equality before allowing one invocation. Unsupported provider bounds or missing identity deny execution. The existing operator authority remains independent. |
| Revocation | Recheck approval, permission and evidence during reservation. Expiry or withdrawal before invocation blocks invocation. Revocation after provider submission is recorded as a reconciliation case unless the provider confirms cancellation and no effect. A later durable effect cannot be erased by revocation. |
| Idempotency | Require a unique durable key for the approved scoped action, with its full request digest and stable reservation across process restarts. A retry with altered arguments is denied. A completed key returns its existing receipt. A running or unresolved key blocks repeat invocation pending reconciliation. |
| Failure and reconciliation | Persist the reservation before provider invocation. Distinguish denied, cancelled before submission, confirmed completion and unresolved effect. Return no completion credit for missing, interrupted, ambiguous or dry-run outcomes. Only existing independently authorized reconciliation may close unknown effects. |
| Pin and release review | Present the exact two code diffs, new ADR, two old and new digests and negative-test evidence to the operator before merging. Preserve all frozen benchmark and evidence files. |

### Required mock-provider negatives

- Deny expansion with no persisted class binding, a foreign venture/action, mismatched action kind, edited payload or mismatched approval ID.
- Deny expansion before observation, with the wrong report or version, missing source artifacts or review, corrected evidence, or an observation from a different task.
- Deny expired, revoked, replaced or cancelled authorization before provider invocation. Verify a controlled post-submission uncertainty exchange leaves an unresolved receipt.
- Deny unregistered or mismatched provider identity and unbounded costs.
- Prove concurrent calls with one key permit at most one effect. Deny key reuse with different arguments.
- Inject interruption before reserve, after reserve and after synthetic submission. Verify replay blocks unknown effects and safely returns a confirmed receipt.
- Verify the legacy scoped non-expansion flows, dry-run reporting, tenant checks, audit integrity, existing caps and Constitution pin checks remain effective.

**Approval to record.** An operator decision must name the two protected files and Constitution pin updates, accept the initial protected class and test scope, and explicitly authorize this local implementation for review. Ambiguity about class coverage or provider guarantees leaves live expansion disabled for the proposed route.
