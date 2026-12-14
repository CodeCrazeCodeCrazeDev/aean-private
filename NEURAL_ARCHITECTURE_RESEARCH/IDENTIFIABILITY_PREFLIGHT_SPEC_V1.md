# Identifiability Preflight Spec v1

Status: predeclared research methodology, retrospectively desk-checked but not yet prospectively validated. This spec does not authorize training, data collection, external action, production use or architecture qualification. It operationalizes the `identifiability_assessment_required` clauses already present in `FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json` without modifying those frozen contracts.

## Purpose

Before any future neural or latent-temporal architecture experiment, AEAN must produce an identifiability preflight report answering two separate questions:

1. **Predictive-state identifiability:** can information latent in observed history improve a decision-relevant forecast beyond the strongest explicit-state/statistical constructor?
2. **Interventional identifiability:** if the forecast is used for action evaluation, can the effect of action variation be separated from endogenous selection, absent exogenous variation and simulator/instrument artifacts?

A negative preflight is a successful scientific result: it prevents spending computation on an architecture question that cannot be resolved. A positive preflight licenses only the next controlled comparison; it is never evidence of superiority by itself.

## Definitions

Let `x_t` be the current observable state available to the decision system after the strongest declared accounting/mechanism constructor has run, let `H-_t` denote earlier history not represented in `x_t`, let `a` denote the action path being evaluated, and let `y_{t+h}` be a predeclared decision-relevant outcome at horizon `h`.

Incremental memory headroom exists only if, for some predeclared horizon and positive-measure states,

```
P(y_{t+h} | x_t, a, H-_t) != P(y_{t+h} | x_t, a)
```

and the difference is large enough to matter for the declared decision or proper-score endpoint. For interventional claims, association is insufficient: action variation must be independent of the confounders being corrected, or justified by a credible natural/randomized experiment design.

## Impossibility boundary

If the environment is fully observed and Markovian, and the explicit constructor represents the complete state transition without approximation error, then additional history cannot improve the conditional outcome distribution:

```
P(y_{t+h} | x_t, a, H-_t) = P(y_{t+h} | x_t, a)
```

In that case sequence memory, recurrence, attention over history, JEPA-style latent prediction and every other history encoder have no predictive headroom beyond noise fitting. This is not a claim that latent memory is impossible in partially observed economic systems. It is a boundary condition: when the observed-state sufficient statistic is complete, searching for memory is provably futile.

This equality is rarely provable directly in real data. Operationally, a preflight may only find evidence **consistent with** the boundary: constructor residuals at or below a predeclared noise/quantization floor, no stable history dependence, and passed leakage/quantization controls. That supports rejection of a memory lane; it does not prove the universal negative. Because exact freedom from approximation error is almost never knowable, `FUTILE_FULLY_OBSERVED_STATE` requires a predeclared residual floor and is expected to be rare; most bounded negatives should use `NO_IDENTIFIABLE_HEADROOM`.

A history signal that appears to survive the boundary implies at least one of:

- omitted latent state or measurement error;
- non-Markovian dependence not captured by the constructor;
- incorrect constructor or approximation error;
- leakage, quantization, censoring or another measurement artifact;
- endogenous action selection rather than transferable intervention response;
- sampling noise or multiple-comparison false discovery.

The preflight must separate those explanations before licensing architecture search.

## Required endpoint-validity gates

All must pass before history-headroom analysis is interpretable:

1. **Decision relevance:** the target and horizon affect a feasible decision, uncertainty estimate, tail-risk estimate or action ordering. Loss reduction alone is insufficient.
2. **Non-saturation:** the endpoint is not dominated by a hard survival gate, binary saturation, censoring or a degenerate action set.
3. **Measurement-unit validity:** quantization/binning error must be smaller than the claimed signal or explicitly modeled. Exact-bin victories near a rounding-oracle floor are endpoint artifacts.
4. **Temporal provenance:** observation time, knowledge time and censoring/stop semantics must be explicit enough that future evidence cannot leak into training or evaluation.
5. **Action support:** the evaluated actions must be representable in the environment and decision policy; an impossible or unreachable action cannot support a decision-architecture claim.
6. **Environment semantics:** competitor responses, churn, valuation and other endpoint mechanisms must be declared as a sensitivity family when exact semantics are uncertain. A single simulator arm is a bound, not economics.
7. **Oracle identifiability:** the oracle or reference estimand must itself be defined. An oracle that knows future noise is not an attainable decision baseline.

## Positive predictive-headroom signature

A latent/sequence component may compete only when all of the following are demonstrated on entity-disjoint chronological partitions:

1. The strongest explicit-state constructor and simple statistical controls have been run under matched information and resource constraints.
2. Residuals from that constructor show reproducible dependence on earlier history beyond measurement noise, quantization and leakage controls.
3. The dependence persists out of sample across seeds/entities/time folds and survives a shuffled-history or placebo control.
4. The effect is multistep or otherwise not explained by one-step accounting correction alone.
5. Correcting the dependence would change a predeclared decision-relevant quantity, not merely reduce a convenient loss.
6. The required sample size, uncertainty and minimum effect threshold are adequate for the declared acceptance threshold **fixed before residuals are inspected**. The history-corrected predictor must beat the strongest available control, not only a weakened local control; if no quantitative decision-relevant effect threshold can be justified in advance, the correct status is `NOT_ASSESSABLE_INSUFFICIENT_DATA` or `NOT_DECISION_RELEVANT`, not a positive license.

The preferred evidence is an explicit mechanism or interpretable latent-state hypothesis. A bare nonlinear improvement is not enough to license architecture complexity.

## Interventional identifiability requirements

For action-effect or causal-decision claims, additionally require:

1. a preregistered estimand and analysis population;
2. a known or defensible assignment mechanism;
3. independent randomized variation, credible natural experiment, or explicit untestable-assumption disclosure;
4. delivery, attrition and post-treatment measurement definitions;
5. negative/placebo controls where feasible;
6. separation between same-simulator estimator consistency and independent causal truth.

If these are absent, the experiment may still be an observational forecasting contract, but it must not claim causal decision intelligence.

## Required report fields

A preflight report must include at least:

- `endpoint` and exact horizon/estimand;
- `synthetic_or_real` and, for simulations, `same_simulator` scope;
- `constructor_and_controls` actually compared;
- `primary_status` from the enum below;
- `failed_gates` or `not_assessable_reasons`;
- `status_test_evidence`: the numeric or boolean output of each applicable precedence test;
- `evidence_refs` with hashes or `missing` markers;
- `leakage_quantization_censoring_checks`;
- `decision_relevance_evidence`;
- `assignment_mechanism` when any action/causal claim is contemplated;
- `pre_inspection_thresholds` for effect size, uncertainty, noise/quantization floors and controls;
- `licensed_next_step` and `forbidden_next_steps`;
- `review_signoff` for any positive license.

## Status enum and deterministic precedence

Every preflight report must end in exactly one primary status, while `failed_gates` may list additional problems. Apply the following precedence in order. A status may be assigned only if every earlier applicable test fails, and the evidence for each test must appear in `status_test_evidence`.

1. `NOT_ASSESSABLE_ENDPOINT_INVALID` — endpoint semantics, timestamps, censoring, action support or measurement units prevent interpretation.
2. `NOT_ASSESSABLE_INSUFFICIENT_DATA` — statistical adequacy or partition support is insufficient for the declared threshold.
3. `EXOGENOUS_VARIATION_REQUIRED` — an action/causal claim is contemplated and there is no independent randomized or credible natural variation. Zero-variance or perfectly collinear assignment belongs here.
4. `UNIDENTIFIABLE_ENDOGENOUS_ASSIGNMENT` — variation exists, but selection-on-outcome or another endogenous assignment mechanism cannot be separated with the declared design.
5. `FUTILE_FULLY_OBSERVED_STATE` — constructor residuals are at or below a predeclared noise/quantization floor and evidence is consistent with the impossibility boundary in the declared scope.
6. `NO_IDENTIFIABLE_HEADROOM` — the endpoint is interpretable but history dependence is absent, unstable or not recoverable under the strongest controls.
7. `NOT_DECISION_RELEVANT` — predictive structure may exist, but measured behavioral divergence or downstream consequence cannot materially alter the declared decision surface.
8. `RECOVERABLE_EXPLICIT_LATENT_STATE` — latent structure is present and interpretable; structured constructors/state-space/probabilistic models may compete first.
9. `RECOVERABLE_NONLINEAR_TEMPORAL_HEADROOM` — multistep nonlinear temporal dependence survives explicit constructors and simple temporal controls; compact recurrent/latent models may compete.

Predictive-only forecasting contracts skip tests 3–4 but may not make causal or action-effect claims. Positive licenses derived from synthetic data license **synthetic comparisons only** and must carry `same_simulator` or sensitivity-family scope. No positive license becomes executable without reviewer/operator sign-off; a negative preflight may stop work without such sign-off because stopping does not consume evidence authority.

## Candidate-family licensing map

- **Structured probabilistic economic world model (Candidate A):** licensed only for `RECOVERABLE_EXPLICIT_LATENT_STATE` where interpretable economic state, uncertainty and counterfactual structure are central. It must compete against explicit constructors and statistical baselines first.
- **Compact recurrent latent-state model (Candidate B):** licensed only for `RECOVERABLE_NONLINEAR_TEMPORAL_HEADROOM`; recurrence must target dependence not represented by interpretable mechanisms, lag features or state-space controls.
- **Neither neural candidate:** required for endpoint-invalid, insufficient-data, futile, no-headroom, not-decision-relevant or unidentified-assignment statuses. The correct action is endpoint repair, evidence generation or research stop — not model tuning.
- **Causal experiment infrastructure:** required when assignment/confounding is the binding limitation; causal machinery is evidence-generation discipline, not a neural module.

## Desk-check consistency set

This table is a consistency check against already measured artifacts, not independent validation: the spec was written after these outcomes and could be post hoc. Future use must be prospective.

| Existing case | Required classification | Evidence anchor |
| --- | --- | --- |
| Hidden settlement-lag recovery before explicit construction | `RECOVERABLE_EXPLICIT_LATENT_STATE`; constructors licensed before recurrence; `same_simulator: true`, lag injected by construction | `data/awi_mech_v5.json`, sha256 `09ea28b697ecffa0b7dc8426d4808ca947e834a79ac38a330ec90b1691768836` |
| Continuous cash residual after constructor correction | `NO_IDENTIFIABLE_HEADROOM` within the bounded settlement-lag scope | `data/continuous_cash_residual_audit.json`, sha256 `7cb87d69702373f68a8ddd3b6393e84733a39d16aa0de3ccace049696419ff00` |
| Exact-bin cash/ranking endpoint dominated by quantization | `NOT_ASSESSABLE_ENDPOINT_INVALID` | continuous-cash quantization analysis in the same artifact |
| Fixed probe timing in v30 | `EXOGENOUS_VARIATION_REQUIRED` for zero-variance/perfectly collinear assignment; `UNIDENTIFIABLE_ENDOGENOUS_ASSIGNMENT` only if selection-on-outcome is separately shown | `data/awi_mech_v30_randomized_instrument.json`, sha256 `6e0c5a3ac2e054d138bda71b9246c43299a8abac1f293240282539d1874e108a` |
| Randomized probe timing in v30 | causal submodule consistency only within the same simulator; not independent causal truth and not architecture evidence | same v30 artifact; `same_simulator: true` |
| Whale-hedging decision surface | `NOT_DECISION_RELEVANT` in the measured bounded scope because whale-death deltas were exactly 0.0 across arms and oracle reward benefit was bounded near zero; if action divergence is exactly degenerate in a future design, classify endpoint invalid instead | `awi-dec-v20-whale-hedging-probe` records; `same_simulator: true` |
| Legacy pricing/ranker endpoint | `NOT_ASSESSABLE_ENDPOINT_INVALID` as single-arm economic evidence | `data/ranker_price_semantics_sensitivity.json`, sha256 `11853e22c27255a142bb86385a727b8d600b2acce74f228f0bac0d08f291dadf` |

## Falsification and version-control criteria

This spec must be revised under a new version, with the entire desk-check set reclassified, if any of the following occur. Silent patching voids the spec.

1. Its impossibility boundary would classify the pre-constructor hidden settlement-lag lane as futile even though lagged cash/revenue history recovered the hidden lag.
2. Its endpoint-validity screen fails to reject the exact-bin quantization endpoint or the legacy single-arm pricing endpoint.
3. Its causal screen classifies fixed probe timing in v30 as interventionally identified.
4. Its positive-headroom requirements classify the post-constructor continuous-cash null as sequence-memory headroom.
5. In the first prospective application, a preflight `NO_IDENTIFIABLE_HEADROOM` is contradicted by a preregistered simple positive control, or a preflight positive licenses training whose simple controls demonstrate the signal was leakage, quantization or endogeneity.
6. A shuffled-history, leaked-feature or otherwise artifact-positive synthetic case is classified as any `RECOVERABLE_*` status.

Criteria 1–4 are retrospective consistency checks over the artifacts used to design this version, not independent validation. Criterion 5 and future applications are the meaningful prospective falsification path.

## Explicit limitations

- This is a gate, not a universal theorem about economic systems.
- It does not solve measurement timestamp repair or stop-rule semantics; those are endpoint-validity prerequisites.
- It does not create evidence, authorize external collection, authorize training or alter the frozen 500/20 gate.
- The probability/information-style statements are decision aids, not directly estimated quantities; operational proxies and thresholds must be fixed per endpoint before residual inspection.
- The desk-check is retrospective consistency only. Prospective falsification is required before this spec can be trusted as a filter.
