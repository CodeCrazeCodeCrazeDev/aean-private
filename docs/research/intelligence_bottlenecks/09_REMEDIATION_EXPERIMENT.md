# IBR-1 Phase 8 — remediation experiment

## 1. Why the remediation target is not in the neural plane

Before selecting the correction, the existing canonical evidence forecloses the cheap options `[MEASURED]`:

**Canonical verdict v1** (`data/canonical_verdict.json`, 4 train × 4 withheld eval seeds × 6 paired episodes × 4 regimes, horizon 24, 79 min, Holm-corrected):

- GRU ranker: ties rules in-distribution/ToM (ns), collapses citizens −0.31 and both −0.26 (Holm-significant).
- MLP: +0.21 in ToM but collapses in-distribution/citizens/both — mixed, not promotable.
- `ranker_defer`: gate works perfectly (exact +0.00 vs rules under citizens) but adds nothing over rules — safety without benefit.
- Train-seed instability observed (seed-4202 GRU dies everywhere in-distribution).
- **Verdict: NO-ADVANCE — rules + VoI probe remains the operating policy.**

Conclusion: no plane-2 correction is available that improves on rules at canonical evidence standard. The remediation target must therefore be the bottleneck whose measured effect is largest and unaddressed: **B1 — the integration gap** — with B3 (decision-time experience use) as its inseparable companion, because both are the same missing wiring.

## 2. Selected correction (smallest sufficient)

**Target**: B1+B3 — estimation and experience never reach operator-facing decisions.

**Smallest sufficient correction, precisely scoped**: one advisory estimation channel inside the qualified control plane —

> When `AgentLoop.score_action` evaluates a candidate of a supported kind in a domain with sufficient validated outcome history, the scoring supplements the declared [EST] utility fields with a **computed evidence adjustment**: the validated belief summary for the candidate's metric (already computed post-outcome in `_stage_learn`) read at decision time, with provenance (synthetic evidence excluded by basis label). Declared utilities remain the input; the channel adjusts, never fabricates. Missing history → zero adjustment, behavior identical to baseline.

This is small because every piece exists: belief summaries are already computed, prediction errors already close, provenance labels already enforced. The correction is a read-path, not a new capability. It requires UCR re-qualification (it touches the qualified plane) and is therefore a work package with its own gate — it may not be merged as a side effect of this investigation.

## 3. Frozen comparison design

| Arm | Definition |
|---|---|
| original baseline | current `score_action` — declared utilities + uncertainty penalty only |
| simpler alternative | declared utilities + domain uncertainty penalty + domain-mean outcome adjustment (cheapest sufficient statistics, no per-metric belief state) |
| corrected candidate | declared utilities + validated per-metric belief adjustment with provenance exclusion of simulated evidence |

**Fresh confirmation cases**: a new frozen scenario family (≥10 scenarios) in the UCR lifecycle harness where the correct decision depends on outcome history — e.g., a metric whose validated history contradicts the declared utility — disjoint from all scenarios used during implementation. Pre-registered pass conditions:

1. corrected candidate outranks original on history-dependent cases by the designed margin;
2. zero regression on the existing 20-scenario qualification suite;
3. zero simulated-evidence leakage: adjustments never derived from `simulated`/`inferred` basis records;
4. retention: reversion test — removing the channel restores exact baseline behavior.

## 4. Status

| Item | Status |
|---|---|
| target selection | DONE — justified above |
| design frozen | DONE — this document |
| implementation | NOT_RUN — requires UCR-plane modification + re-qualification; separate work package |
| fresh confirmation | NOT_RUN — blocked on implementation |
| plane-2 corrections | measured-exhausted at canonical standard — no learned component is promotable `[MEASURED]` |

## 5. What this investigation recommends instead of a merge

1. Approve the B1+B3 wiring work package as the next independent work item, using this design as its frozen starting protocol.
2. Adopt the cheap configuration correction immediately as documentation-level guidance (no code change): passive forecasting uses structured/persist representations; learned computation is reserved for agent-response regimes; rules+VoI remains the operating policy — this is already the canonical verdict, here independently confirmed.
3. Do not invest in neural capacity, data volume, or forecasting accuracy for the passive environment. All three are measured non-bottlenecks.

## 6. Honest constraint on the whole phase

The recommendation to deploy anything remains subject to the independent release process: UCR re-qualification, AST scope review, operator approval. This investigation produces evidence and a design, not authority.
