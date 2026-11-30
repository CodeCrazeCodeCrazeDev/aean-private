# AST-1 qualification

**NOT_RUN. Progression ineligible while UCR fails.** Debt investigation is against `91a115320864af0857b5e7578bfd7ec5ece8121a`, with fixes assessed at `c125c49e2d43e2a0d73441aedddd148cbfd6906f`. Master comparisons use `d59412b7f539b69845e685332a513acc19bbb973`.

| Finding | Classification | Basis and remaining work |
|---|---|---|
| Executive abstention | Confirmed, repaired in candidate | Baseline reproduces KeyError and dedicated test passes on candidate. |
| Unsupported hard constraints | Confirmed, synthetic | `ops/executive.py:123–173` accepts unsupported `cost >= 5` and allows a conflicting proposal. Specify a versioned grammar and revalidate already-stored hard rules. |
| Missing or non-finite scoring values | Confirmed, synthetic | `ops/agent_loop.py:60–106` substitutes zero for missing inputs and propagates NaN. Validate required finite inputs before ranking. |
| Adaptive compute suppression | Confirmed, synthetic behavior | `ops/executive.py:176` returns shallow with risk, uncertainty and irreversibility at 1 and impact at 0. Whether this produces downstream missed detections is unmeasured. |
| Stage evidence | Confirmed, synthetic | `ops/agent_loop.py:122` advances to plan with no evidence. Later transitions share the same update. Require scoped per-transition receipts before qualification. |
| Prediction isolation | Confirmed by source | `ops/agent_loop.py:160` updates by ID alone. Tenant-facing integration reach remains unmeasured. |
| Episodic event isolation | Confirmed by source | `ops/agent_loop.py:195` reads the global last 20 events. Semantic and procedural reads use venture scope. |
| Missing prediction error | Confirmed, synthetic | A qualitative result with no numeric error lowers penalty from 0.2 to 0.0. Distinguish absent numeric evidence from an exact forecast. |
| Exact selected-candidate challenge | Confirmed, synthetic | `ops/executive.py:361` challenges caller-supplied plan before selection. Bind it to the normalized selected payload and make challenge outcome part of the decision. |
| Objective and belief ownership | Partially confirmed | Executive active-objective query is global and its belief ledger differs from JSONL statistical summaries. Single-writer authority and migration semantics unproven. |
| Trusted callable binding | Confirmed by source | Raw `ops/kernel.py:730–837` checks tool name permissions and invokes caller-supplied `fn`; the scope and guarantees of higher-level registries are narrower. Require identity and bound invocation for the protected entry points. |
| Mandatory idempotency | Partially confirmed | Optional key on raw gateway. `tests/test_evidence_chain.py::test_kernel_reservation_and_idempotency_across_connections` exercises the supplied-key path. Qualify compulsory keys by protected class and ambiguous-effect reconciliation. |
| Required evidence per protected class | Partially confirmed | `ops/kernel.py:781` validates evidence if supplied. Other domain-specific gates exist. Coverage for every protected class unproven. |
| Actual cost prevention | Confirmed | `ops/kernel.py:835–884` calls provider before actual-cost assessment. Existing synthetic customer workflow tests cover detecting overspend after invocation. A provider-enforced upper bound is required for external operations. |
| Revocation and cancellation in flight | Partially confirmed | Kernel rechecks before reserve and records completion following revocation or cancellation. Covered by evidence-chain and tenant-access tests in focused batch. Cannot infer prevention after the provider call begins. |
| Unknown external effects | Partially confirmed | `ops/kernel.py:841,890` holds reservations after exceptions and supports explicit reconciliation. Relevant failure and evidence tests exist. Complete restart/provider ambiguity matrix absent. |
| Cross-store consistency | Confirmed | Master `ops/store_bridge.py:258–334` explicitly reports no atomic cross-store commits. Feature branch retry and trace evidence does not establish what a reader sees mid-write. |
| Promotion without non-inferiority | Confirmed for canonical verdict | `scripts/canonical_verdict_v2.py:374–402` requires a significant win and allows other regimes with no significant loss. A versioned protected-metric CI rule with power and margins is missing from that benchmark. |

Thresholds remain zero unresolved critical and pilot high-severity findings, unauthorized protected executions, scoped cross-venture disclosures and duplicate effects. Also required are protected-class negative tests, bounded provider spend, unknown-effect retry denial, backup/restoration and restart demonstrations and regression pass. Focused tests verify some independent controls. [Full offline runs](07_EXPERIMENT_REGISTRY.md) failed. A per-class threat assessment, concurrent and corrupt-input failure injection, audit-chain replay and privacy review remain outstanding. No external action or live permission was used.

For the synthetic advisory findings, recreate `Operator(":memory:")` and `AgentLoop` against a new venture. Register `cost >= 5` as hard before checking a cost-0 proposal. Advance a newly created intent with an omitted result. Record one qualitative prediction outcome with both numeric values omitted, then compare its penalty before and after. Score a candidate with missing numeric fields and another with NaN progress. Evaluate compute depth for the risk/impact values shown above. These probes use only local Python/SQLite and never invoke a provider.

The [remediation register](10_CONFIRMED_REMEDIATION.md) supersedes the initial state for the repaired Executive and AgentLoop boundaries. Approval, provider, spending, idempotency and cross-store risks remain open. The governance subset passed after branch reconciliation. The whole offline suite still governs the regression verdict.

## Cross-branch review

The frozen Devin failure-injection harness independently passed 16/16 in its own checkout. Its kernel failed the Constitution protected-path drift check. That implementation was left out of the review branch. AST qualification for the candidate remains gated by UCR, protected-path operator review, and reconciled regression and failure-injection evidence. [Replay evidence](CROSS_BRANCH_REPLAY_RESULTS.json)
