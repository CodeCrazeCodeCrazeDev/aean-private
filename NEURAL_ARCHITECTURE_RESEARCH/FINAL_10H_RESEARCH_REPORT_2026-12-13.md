# Final 10-hour autonomous research report — 2026-12-13

Mission status: `RESEARCH_IN_PROGRESS` — **not** `SUPERIOR_ARCHITECTURE_QUALIFIED`.
Qualification: `NO_QUALIFIED_ARCHITECTURE`.
Activation: `BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`.
Production: unchanged. Neural training: inactive except bounded synthetic diagnostic controls. Additional spending: `$0` `[REPO]`.

Branch: `devin/research-swarm-jepa-controls`
Final research checkpoint: `104c9fc67beb98cfed4b4714e02405a387bca101` `[MEASURED]`

## 1. Execution time and mode

- Autonomous research initialization commit: `e27eb3c` at 2026-12-13 12:02:21 +0300 `[MEASURED]`.
- Final research commit before this report: `104c9fc` at 2026-12-13 22:36:31 +0300 `[MEASURED]`.
- Commit-window duration: approximately **10 h 34 min**. The nominal 10-hour checkpoint was therefore exceeded by about 34 minutes while closing the endpoint-retirement decision and the cheap residual gate; no attempt is made to hide that overrun `[MEASURED]`.
- Measured runtime inside the principal experiment artifacts: approximately **5,444 s = 90.7 min = 1.51 h** `[MEASURED]`. This excludes code implementation, analysis, documentation, validation, waiting/session overhead and the long-running experiments' surrounding orchestration time.
- Execution mode: one parent Devin session plus **5 completed read-only research-scout subagents** (`7b414e78`, `4fa27f57`, `7e7665d8`, `9b17744c`, `136d515d`). Implementation and execution remained parent-coordinated and mostly sequential because of shared mutable repository state, 4 CPUs and low RAM. No logical worker is represented as independent qualification `[REPO]+[MEASURED]`.

## 2. Experiments and audits completed

All are synthetic/methodological unless explicitly stated otherwise. None counts toward the frozen 500-decision/20-venture real-evidence gate.

| Experiment/audit | Verdict/outcome | Wall | Artifact sha256 |
|---|---:|---:|---|
| `permutation-inference-audit-v1` | large synthetic ToM wins stable under exact inference; three collapse labels unstable | 0.96s | `c4bb0567aecf34fc17de4778b31508d5f7261d610c9a8b8fdd3a7d7f980c03e2` |
| `action-divergence-effective-sample-v1` | `BROAD_OR_MIXED_SUPPORT`; sparse-frequency hypothesis rejected, but effect mass concentrated in PRICE aggression | 0.05s | `c71a8121dc01c0eeb46c075016009705cf67485f1004da5d040493fb12ba4ba3` |
| `model-free-bandit-control-v1` | `MODEL_FREE_INSUFFICIENT`; guarded bandit did not reproduce the ranker survival edge | 31.57s | `c5023b6bb4661101df3f6788510fbbf8c3330409d1615dbf64b0ac1f999b1dec` |
| `price-horizon-endpoint-audit-v1` | `MIXED_OR_INCONCLUSIVE_PRICE_ENDPOINT`; shifted-ToM price-hike advantage persists through 72 months rather than reversing | 6.40s | `f46beae6d2982e1a93487dc7d2316895db47b32882565c583dca5535e4c80bd3` |
| `tom-price-response-sensitivity-v1` | `MIXED_RESPONSE_SENSITIVITY`; fixed-policy 72-month return edge collapsed from +40.73 legacy to -5.54/-0.34 under controls | 4.30s | `5c167aafff6acf2298750065bd231025884b065d1be578f15895ca3070506059` |
| `defer-spec-jitter-v1` | formal `INCONCLUSIVE_OR_MIXED`; shifted-ToM survival edge robust across tested jitter cells | 3535.42s | `b9b8ab7fcf8539dd78c97b608ee7b0987aef7c8b8688b5bf953937115cc72227` |
| `ranker-tom-response-ablation-v1` | `RANKER_TOM_EDGE_ROBUST_TO_RESPONSE`; survival edge persists under response controls, return gap collapses | 1806.48s | `086f129cb9f38287e81093b175bfe13fefbbd6a55fb6b2750731f75226d341e1` |
| `cash-headroom-endpoint-natural-distribution-audit-v0` | endpoint not worth a full matrix under natural proposal distribution | 13.51s | `104d1c2224004a3eaa59e9b09c8b8978ef2f46c129826be02f9a6a7a28461c2e` |
| `continuous-cash-residual-headroom-audit-v1` | `NO_CHEAP_ONE_STEP_SEQUENCE_MEMORY_HEADROOM_DETECTED` | 1.20s | `7cb87d69702373f68a8ddd3b6393e84733a39d16aa0de3ccace049696419ff00` |

Additional plumbing artifacts: cash-ordering smoke (19.87s, sha256 `0316691c51f22a6e1e4e47c026ffb83ff78eedc3916ca78ec511355a7a236235`) and cash-headroom smoke (24.27s, sha256 `0f7101d7b1e5fe4fe2cf895f444d1bdfbfea1f5ebc73715afdfbb326ef13a5fc`). These are not scientific verdicts `[MEASURED]`.

## 3. Architectural discoveries and current candidate ranking

### Ranking by current evidence

1. **Evidence-first deterministic operating system + statistical/mechanism controls** — strongest current direction. It is not a superior neural architecture, but it remains the only defensible foundation for decision evidence `[REPO]`.
2. **Neuro-symbolic structured mechanism constructor** — strongest narrow synthetic mechanism result: exact settlement-lag detection, large cash-prediction improvement and modest safety/headroom decision value. It is domain/mechanism-specific and not independently qualified `[MEASURED]`.
3. **Learned ranker/sequence decision arm (`trt_w06_defer`)** — synthetic shifted-ToM survival adaptation survived jitter and direct competitor-response ablation, but valuation gains are mostly artifact-sensitive and the simulator's pricing semantics are invalid. Not qualified and not evidence of economic intelligence `[MEASURED]`.
4. **Compact recurrent/GRU implicit constructor** — rejected for settlement-lag construction at tested CPU budgets; the new residual gate found no cheap one-step sequence-memory headroom after exact accounting `[MEASURED]`.
5. **JEPA-style input-integrity representation** — deprioritized because simple schema/KNN/PCA controls were sufficient or JEPA showed no detection-power advantage in the prior screens `[MEASURED]`.
6. **Diagonal state-space recurrence for exact-bin hidden lag** — rejected within the bounded exact-bin screen; exact-bin endpoints are now known to be quantization-fragile `[MEASURED]`.
7. **Constrained model-free bandit** — insufficient to reproduce the measured synthetic ranker edge, but scientifically valuable as a simple control `[MEASURED]`.

No candidate is approved as a superior architecture.

## 4. Rejected or bounded hypotheses

- Sparse-frequency divergence hypothesis: rejected; divergence was broad, but the effect mechanism remained price-concentrated `[MEASURED]`.
- Model-free sufficiency: rejected under the declared guarded control `[MEASURED]`.
- “The shifted-ToM edge is merely exact-spec overfitting”: rejected within the tested jitter family `[MEASURED]`.
- “The entire ranker survival edge is caused by the recursive competitor PRICE response”: rejected; survival remained +0.264/+0.319 under controls versus +0.389 legacy `[MEASURED]`.
- Cash-trough pairwise action ordering as a mechanism endpoint: rejected as a measurement design before full execution because of trivial monotonicity and equal-cost near-ties `[MEASURED]`.
- Natural maximum-safe-spend frontier as a mechanism endpoint: rejected before full execution because of D=6 WAIT censoring, hard-gate saturation and oracle stochastic-identifiability defects `[MEASURED]+[REPO]`.
- Cheap one-step settlement sequence-memory headroom: not supported; continuous constructor residuals are near-zero median and history-ridge correction does not generalize `[MEASURED]`.

## 5. Unexpected scientific findings

1. **Survival and valuation separated.** The frozen ranker's synthetic survival edge was robust to response correction, while almost all valuation improvement vanished. These are different claims and must not be compressed into “the ranker works” `[MEASURED]`.
2. **The pricing environment is structurally invalid.** Every literal competitor `C_PRICE` parameter currently causes a price hike under `price * (0.6 + p)`; no competitor can cut price. The founder/planner action grid is hike-only, aggregate churn is price-insensitive while citizen churn is price-sensitive, and recursive competitors predict PRICE before observation `[REPO]`.
3. **The apparent robustness is real but bounded.** The shifted-ToM survival edge did not collapse under tested spec jitter; the problem is not simple exact-spec fragility. It is more plausibly robust exploitation/adaptation inside a misspecified simulator family `[MEASURED]`.
4. **Decision endpoints can be trivial even when they sound decision-relevant.** Cash-trough ordering collapses into immediate-spend ordering; hard runway gates and WAIT-censoring dominate safe-spend frontiers `[MEASURED]`.
5. **Quantization created the illusion of residual headroom.** Exact-bin/bin-center cash evaluation has a floor around 0.079–0.081 raw cash units even for a perfect bin oracle, while continuous true-lag accounting achieves MAE 0.0221/0.0187 at D=3/D=6 `[MEASURED]`.

## 6. Research judgment improvements

The main judgment changes recorded in `RESEARCH_TASTE_JOURNAL.md` are:

- Evaluate endpoint validity before architecture complexity.
- Treat simple controls as scientific instruments, not formalities.
- Separate prediction quality, decision value and simulator exploitation.
- Inspect the action space before interpreting behavioral preferences.
- Do not endpoint-mine after a measurement design fails; retire it transparently.
- Distinguish quantization error, accounting error and multistep environmental uncertainty.
- Abandon sunk-cost experiments when feasibility analysis shows low information gain.

## 7. Verification and repository state

Latest focused verification before the final research commit:

- **20 passed in 15.44s** for continuous-cash, mechanism-ordering, mechanism-headroom, research-swarm registry and dependency-graph tests `[MEASURED]`.
- Validators green: `research_swarm_registry.py validate`, `research_dependency_graph.py validate`, `bottleneck_architecture_registry.py validate` `[MEASURED]`.
- `git diff --check` clean before commits `[MEASURED]`.
- Full repository suite was **not** run in this final wave; no full-suite pass is claimed `[NOT RUN]`.

Research checkpoint commits since initialization: 16 commits, ending at `104c9fc67beb98cfed4b4714e02405a387bca101` `[MEASURED]`.

## 8. Resources consumed

- Additional spending: **$0** `[REPO]`.
- External actions: none `[REPO]`.
- Restricted data: none `[REPO]`.
- Real neural training: inactive; only small synthetic GRU plumbing/control usage inside diagnostics `[REPO]`.
- Measured experiment-artifact runtime: approximately **90.7 CPU-wall minutes** `[MEASURED]`.
- Hardware remained the constrained local CPU workstation; no paid compute or subscription was acquired `[REPO]`.

## 9. Unresolved blockers

- Dataset licensing and neural-training permissions remain pending `[REPO]`.
- Reviewer acceptances, conflict disclosures and independent written reviews remain zero `[REPO]`.
- ICPSR ticket `USERS-34416` is acknowledgment only `[USER]+[REPO]`.
- Verified eligible real decisions/ventures remain **0/500** and **0/20** `[REPO]`.
- Simulator pricing/churn/action-support defects remain unrepaired in the frozen legacy environment `[REPO]`.
- The four `tests/test_full_system_architecture.py` failures noted during evidence reconciliation were not repaired in this wave; they appeared to be pre-existing documentation/architecture-invariant drift rather than part of the endpoint experiments. This remains an open hygiene item `[REPO]`.

## 10. Highest-value next research action

**Predeclare and implement `econ-price-semantics-repair-v1` behind explicit new protocol flags, preserving the frozen legacy environment.** Minimum content:

1. Make competitor price cuts representable and distinguish hike/cut semantics.
2. Add planner/founder price-cut actions or explicitly document why they are out of scope.
3. Add a price-sensitive aggregate-churn control.
4. Re-run fixed-policy price horizon/response controls before any ranker re-evaluation.
5. Only after those controls are interpretable, consider whether any learned decision architecture deserves re-testing.

This is higher value than proposing another neural architecture because the current dominant bottleneck is **evaluation validity**, not model capacity `[REPO]+[MEASURED]`.

## 11. Bottom line

The mission did **not** qualify a superior architecture. It did produce meaningful negative and boundary evidence: the strongest synthetic ranker result is robust in narrow survival terms but economically untrustworthy; structured mechanism construction remains the most credible narrow mechanism line; sequence-memory reopening is not currently justified for settlement accounting; and further architecture search must first repair the simulator/evaluation endpoints that determine what the measurements mean.
