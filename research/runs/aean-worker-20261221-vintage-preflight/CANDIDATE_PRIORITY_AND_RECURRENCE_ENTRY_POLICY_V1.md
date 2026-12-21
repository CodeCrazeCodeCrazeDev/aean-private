# Candidate priority and recurrence-entry policy V1

**Effective decision:** 2026-12-21  
**Status:** Research-priority clarification only; no experiment or training authorization.  
**Source contract:** `NEURAL_ARCHITECTURE_RESEARCH/FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json`, blob `a153ba15de6b44f133e929e49dbf2ec0fc369d0e`, source commit `847562c927f82dcc7d6105e3490226602a2a6bdb`.

## 1. Portfolio decision

The two frozen candidates are retained without modifying their immutable experiment contracts:

1. **Primary candidate A:** `obsforecast-structured-world-model-v1` — structured probabilistic economic world model.
2. **Conditional challenger B:** `obsforecast-compact-recurrent-latent-v1` — compact recurrent latent-state model.

Candidate A receives research-priority status because the available evidence has not established useful sequence-memory headroom. Strong persistence, ridge and structural accounting controls have repeatedly matched or outperformed tested neural components in the limited synthetic/simulator scopes recovered so far. Candidate A is therefore the lower-complexity, more falsifiable starting point: explicit economic state transitions, accounting constraints, probabilistic forecasts, calibrated uncertainty, and optional neural residuals only when measured residual structure warrants them.

Candidate B is not an equal-priority parallel programme. It may enter a controlled comparison only after the recurrence-entry diagnostic below passes. This policy does not amend either candidate's frozen contract, predeclared acceptance criteria, compute limits or global authorization gates.

## 2. Candidate A research target

The primary research object is a structured probabilistic state-space/accounting model with:
- explicit, schema-bound economic state variables and units;
- explicit stock/flow identities and conservation/accounting constraints where applicable;
- point-in-time observation and revision handling before model input;
- probabilistic transition and observation models;
- horizon-specific predictive distributions and uncertainty decomposition;
- deterministic non-neural structural components as the default;
- an optional small residual learner only after out-of-sample residual tests demonstrate stable, decision-relevant nonlinear structure.

The model must not claim causal action effects, decision intelligence or production readiness. Its initial scope remains the frozen contract's observational forecasting task.

## 3. Recurrence-entry diagnostic — required before Candidate B

Recurrence must solve a demonstrated residual problem, not merely exploit longer input sequences. Before Candidate B is trained or admitted to a head-to-head model comparison, a separate preregistered diagnostic must establish all of the following on an authorized, schema-valid, point-in-time dataset:

1. **Valid endpoint:** continuous, non-saturated outcome with frozen units, horizon, censoring and decision relevance.
2. **Temporal availability:** every input is known by the forecast origin; revisions and reporting delays are replayed as-of that origin.
3. **Strong controls:** persistence, EWMA, ridge, linear/hierarchical state-space and the frozen structured Candidate A predictor are fitted/tuned only on training/validation partitions.
4. **Residual target:** Candidate A residuals are computed out-of-sample on a protected diagnostic partition. A temporal predictor must forecast these residuals, not reconstruct the original target through leakage.
5. **Incremental temporal information:** lagged history must add reproducible predictive information beyond current state and controls. Compare current-state-only, shuffled-history, reversed-history, truncated-history and valid-history controls.
6. **Entity and time separation:** zero entity overlap, chronological forward holdout, independent replication partition, and clustered uncertainty for repeated venture observations.
7. **Robustness:** the incremental effect survives source-vintage, reporting-delay, missingness, quantization, censoring and reasonable horizon sensitivity checks.
8. **Replication:** lower one-sided 95% confidence bound for incremental improvement over Candidate A plus best non-neural control is above zero on the preregistered proper probabilistic score, and effect direction replicates on fresh seeds/independent partition.

The diagnostic must preregister a minimum practically relevant effect before opening protected outcomes. A statistically detectable but negligible residual is insufficient. The frozen Candidate B contract's 5% relative proper-score improvement, calibration, no-regression and replication criteria remain mandatory for eventual promotion; this policy does not lower them.

### Automatic no-entry conditions

Candidate B does not enter if:
- Candidate A residuals are indistinguishable from noise or predictable only by persistence/ridge;
- shuffled or reversed histories match valid histories;
- gain disappears under entity-disjoint or chronological evaluation;
- apparent memory depends on exact-bin hidden-lag artifacts, missingness leakage, reporting delay, or a simulator-only privileged feature;
- endpoint validity, sample adequacy, identifiability or data permissions fail.

A failed diagnostic means **do not train Candidate B**. It does not trigger architecture expansion or unbounded hyperparameter search.

## 4. Candidate A qualification and neural residual rule

Candidate A itself remains untrained and unauthorized until all global gates pass. Once gates pass, the initial comparison should first qualify the structured non-neural probabilistic model against frozen controls. Only if its out-of-sample residual diagnostics show reproducible nonlinear structure should a small residual learner be proposed under a new preregistered contract. The residual learner must not replace accounting identities, point-in-time controls or uncertainty calibration.

The primary candidate must satisfy its existing frozen criteria: at least 5% relative improvement in primary proper score over the best non-neural baseline, a positive lower one-sided 95% clustered/bootstrap confidence bound, no more than 2% regression on simple/persistence-dominated fields, nominal interval coverage within 3 percentage points or an independently approved calibration procedure, and independent replication. Failure means reject Candidate A for the frozen scope; do not silently alter thresholds.

## 5. Shared hard gates — no training before all pass

- Operator-frozen observable schema, endpoint, target, horizon, units, action catalogue and contract digests.
- Current empirical identifiability preflight passes; no reliance on the historical synthetic hidden-lag audit as a substitute.
- Exact intended-use data permissions and licences, including storage, model training, derived weights, distribution and commercial-use rights as applicable.
- Privacy/confidentiality review and formal institutional ethics approval or exemption determination.
- Entity-disjoint chronological split manifest, point-in-time vintage controls, leakage and overlap audit.
- Current resource preflight and frozen compute budget; no paid compute.
- Independent reviewer and adjudicator acceptance, conflict disclosures, and preregistered evaluation plan.
- Explicit operator authorization for the exact experiment contract and dataset.

A pass licenses only the specific preregistered experiment. It does not authorize production use, broker execution, causal claims or subsequent experiments.

## 6. Resource and reproducibility controls

Retain the frozen contracts' initial-screen ceilings: maximum 8 CPU-hours, maximum 4 GB RAM, no paid compute. Candidate A and Candidate B comparisons must report parameter count, wall time, CPU time, peak memory and matched resource conditions. Stop at the budget even if incomplete. Use deterministic seeds and preserve immutable manifests, code commit, data/source digests, split manifests, environment lock and raw predictions/metrics.

## 7. Current disposition

- Candidate A: **PRIMARY RESEARCH CANDIDATE — NOT AUTHORIZED, NOT EXECUTED**.
- Candidate B: **CONDITIONAL CHALLENGER — RECURRENCE ENTRY NOT DEMONSTRATED, NOT AUTHORIZED, NOT EXECUTED**.
- Current empirical identifiability: `NOT_ASSESSABLE_ENDPOINT_INVALID`.
- Data/ethics/reviewer gates: unresolved.
- Full pinned checkout and committed test execution: unavailable.
- Neural training: **PROHIBITED UNTIL ALL SHARED GATES PASS**.
- Architecture qualification: `NO_QUALIFIED_ARCHITECTURE`.

No code, model weights, experiment thresholds, permissions, security controls or production systems are modified by this policy.
