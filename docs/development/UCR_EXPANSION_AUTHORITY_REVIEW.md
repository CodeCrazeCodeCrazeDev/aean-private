# Draft decision on expansion authority

**Pending operator review.** The Constitution pins `ops/kernel.py` and `ops/approvals.py`. The development protocol requires an operator-reviewed ADR before repinning. The published expansion transition at `8e97847` verifies records after execution. It cannot enforce eligibility before the provider runs.

The proposed boundary is within the kernel's reservation transaction, after tenant, task and permission validation and before the reservation is committed. For an explicitly expansion-scoped request, the kernel should validate the exact venture, action, observation, approved payload and current evidence version. The existing approval record and reviewed report should supply the authority and evidence references. The local ladder would continue to record progress. An advisory scenario would supply no authority.

Review should establish how to identify every applicable protected expansion without relying on an optional caller label. It should also define when revocation and evidence correction can still prevent an effect, and which provider outcomes require operator reconciliation. The proposed negative cases cover pre-observation execution, expired or foreign approval, edited evidence, duplicate execution, unknown effects and cross-venture action IDs. Simulated providers are sufficient for these tests. No live action is proposed.

The operator must review this enforcement scope and authorize the protected-path change and pin update before implementation. Implementation, qualification and automatic progression remain open.
