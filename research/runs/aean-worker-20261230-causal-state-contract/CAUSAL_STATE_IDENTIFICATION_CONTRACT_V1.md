# AEAN causal state identification contract addendum v1

Date: 2026-12-30
Status: PAPER_FULL_TEXT_INSPECTED; IDENTIFICATION_CONTRACT_PROPOSED; NO_MODEL_OR_DATA_EXPERIMENT; NOT_TRAINED; NOT_QUALIFIED.
Parent master: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b
Repository ID: 1454963945
Frozen NAD gate: research/nad_delivery/DELIVERY_GATE.md @ 7eb4f715cfc493c440e3517c700758004dce0e37 (blob 118f134043a1a0dd9e0c3132e62a325977909641).
Prior worker checkpoint: research/swarm-aean/handoff-v1/research/fnl_handoff/LATEST.json (blob b35ef8b32f351e64a439080cd44111259ed64317).
Prior worker branch: research/swarm-aean/worker-20261229-observable-surface-audit.
This worker branch was created only after exact-base verification and a zero-result branch-name collision search.

## Bounded work unit and failure criteria

Selected task: derive an economic state-dependent intervention-identification contract from a fully inspected primary econometrics paper, then bind it to AEAN's observable-state/typed-decision interface and existing training pause.

This is a contract/readiness task, not an experiment. The neural-training pause and missing operator-approved observable schema/action catalog prohibit model optimization, synthetic training, and any claim of benchmark performance. A valid implementation test cannot be defined against an unapproved schema.

Future adapter/estimator work must fail if:
1. causal shock exogeneity / mean-zero innovation conditions are absent or contradicted;
2. the conditional mean is not linear in the intervention shock at each horizon with a state-dependent coefficient;
3. propagation is shock-dependent or changes with the intervention, or nonlinear shock response invalidates the coefficient representation;
4. the chosen state or any controls are not strictly pre-intervention / as-of eligible;
5. a linear state-interaction coefficient is reported as the response level/function without the additional exact-linearity condition;
6. flexible-state inference omits simultaneous/common-shock dependence or reports pointwise intervals as uniform bands;
7. the target lies outside support / is weakly identified, yet a causal or counterfactual answer is emitted rather than unknown/abstain;
8. entity/time-disjoint evaluation, leakage tests, or an identified intervention comparator are absent.

## Primary literature inspected

Joel M. David, Raffaella Giacomini, Xiyu Jiao, Weining Wang, “Causal State-Dependent Local Projections,” arXiv:2605.05404v3, manuscript dated 7 September 2026; arXiv first public date 6 May 2026. Full text and online appendix inspected (CEMFI-hosted PDF, 6,170 extracted lines), not abstract-only.
- arXiv: https://arxiv.org/abs/2605.05404
- arXiv DOI: 10.48550/arXiv.2605.05404
- IFS DOI: 10.1920/wp.ifs.2026.5426
- Federal Reserve Bank of Chicago WP 2026-18 DOI: 10.21033/wp-2026-18
- Peer-review status: inspected records identify working-paper / discussion-paper versions; peer-reviewed journal publication not established. Do not label peer reviewed.
- Exact claims inspected: shock exogeneity alone does not identify a causal state-response function. A sufficient semiparametric condition is conditional-mean linearity in the shock with unrestricted state-dependent coefficient and otherwise unrestricted additive component, combined with causal shock-exogeneity and martingale-difference shock conditions. Stable propagation is required. Standard linear-interaction LP coefficients generally recover a weighted projection/average of local derivatives, not the response levels. Cubic B-spline sieve estimation is used for flexible state dependence; the authors derive pointwise and uniform inference for micro-macro panels with state-varying convergence rates. They report finite-sample undercoverage of uniform bands in short panels and improvement with longer time dimension. The empirical firm-level Compustat data require subscription; monetary policy shock series and replication code are stated to be made public.
- Limitations relevant to AEAN: sufficient conditions, not a universal identification result; excludes general nonlinear-in-shock effects and shock-dependent propagation; no generic mechanism discovery or arbitrary counterfactual guarantee; short-panel finite-sample undercoverage; firm data subscription means no unrestricted empirical replication from the paper alone. Empirical application is a macro shock / firm heterogeneity setting, not proof of broad stakeholder-aware economic planning.
- Licenses: no explicit reuse license for manuscript/code/data established from inspected paper records. Compustat is subscription-only. Treat paper text as rights-held; cite/paraphrase only, do not redistribute. No code, model weights or dataset rows acquired.
- Reproducibility requirements: pinned shock series and code versions; licensed firm panel; predetermined state construction; shock exogeneity and MDS checks; horizon-specific functional-form tests; spline/basis selection performed on training/validation only; dependence-aware pointwise and uniform inference; sufficiently long T; entity/time holdout; frozen intervention support and endpoint definition.

## Architecture hypothesis and design consequences

H-AEAN-STATE-01 (proposed): AEAN must represent state-dependent causal response as a separate typed object with an identification certificate, not infer it from a predictive state embedding or a generic epistemic scalar. For each horizon, expose (a) state definition and as-of timestamp, (b) shock/action identifier and support, (c) pre-intervention controls, (d) identification assumptions/status, (e) response function or interval, (f) uncertainty type (pointwise vs simultaneous/uniform), and (g) explicit unknown/abstain reason.

This does not prescribe a neural backbone. It strengthens the interface shared by K3/EFM, ridge, sieve/pooled ERM and rules/VoI controls. An estimator family should only be considered after the identification gate; architecture comparisons must use the same observable information, target and admissible support.

H-AEAN-STATE-01 is falsified if, on an authorized identified benchmark, the typed certificate cannot distinguish the admissible linear/stable-propagation case from nonlinear-shock and shock-dependent-propagation cases, or if unsupported interventions are not rejected. It is also rejected as a useful architecture addition if it adds no decision-relevant calibration/abstention benefit over a deterministic rules/VoI controller.

## Proposed preregistration for an authorized future test (not executed)

- Data: only a dataset with documented dataset-specific license, ethics clearance, operator authorization and independent reviewer signoff. Current EconCausal snapshot is CC BY-NC 4.0 for data; this does not authorize commercial use. Compustat is subscription-only. Neither was downloaded.
- Splits: chronological train/validation/test, entity-disjoint outer test; all preprocessing and spline/basis selection fit on train/validation only. No overlapping-horizon leakage across split boundaries; enforce embargo at least the maximum forecast horizon.
- Matched-information arms: (1) pooled/ridge linear state interaction; (2) rules/VoI identification gate + abstention; (3) spline sieve state-dependent LP with dependence-aware uncertainty; (4) context-conditioned MLP only if separately authorized; (5) existing K3/EFM typed head only after its real adapter contract is recovered. No extra future information in any arm.
- Primary outcomes: intervention-response error against identified ground truth, interval coverage/width, unsupported-intervention false-confidence rate, and decision regret. Predictive MAE is secondary.
- Negative controls / leakage: future-state permutation, post-intervention variable injection, within-entity label shuffle, action-ID permutation, split-boundary horizon audit, and an intervention-support violation arm. Each must trigger the expected degradation or abstention.
- Failure gate: any false confident causal claim outside support; any leakage test that fails to detect injected future information; nonfinite output without row-local abstention; simultaneous interval undercoverage beyond frozen tolerance; or no incremental decision-regret/calibration benefit versus the strongest statistical/rules baseline. Exact numerical thresholds must be frozen from the actual authorized task and sample size before opening test.
- Resource protocol when authorized: one CPU thread, process RSS target <1 GiB, fixed seeds, stage-level wall/RSS logs, CPU-only, no paid compute.

## Findings and disposition

This paper materially narrows AEAN's causal-state claims: a learned state representation is not itself an identification argument. In particular, a context-conditioned state model cannot turn an observational association into an intervention effect when shock-dependent propagation or nonlinear shock response violates the sufficient conditions. The right architecture behavior is typed unknown/abstain, not a confident rollout.

No ARC-0046 recovery is claimed. The prior handoff records the one targeted 2026-12-28 search as zero matches; raw incremental results, frozen contract, split/seed provenance, frozen-weight GRU identity, and ridge/reservoir/MLP convergence warnings remain missing. The known raw path awi_mech_v5.json at b90700f52a8305b11cae3053de0afe1bc1782e25 returned 404 on this run as the single targeted recovery attempt. Do not reconstruct ARC-0046 from registry summaries.

No neural training, optimization, dataset acquisition, model inference, repository test execution, or architecture qualification occurred. The only substantive execution in this cycle was full-text paper inspection and contract derivation. This is not a replacement for the missing model/adapter runtime test.

## Blockers and alternatives

External/governance blockers:
- operator-approved observable economic schema and action catalog;
- exact authoritative Devin adapter contract / branch identity;
- positive prospective identifiability preflight;
- dataset-specific license and ethics decisions (CAUSEE/PSED unresolved in prior checkpoint);
- operator and independent reviewer signoff;
- FinNLI two reviewers plus adjudicator;
- 500/20 gate.

Within-authority alternatives considered:
A. Build a generic adapter against an invented schema and test it. Rejected: would manufacture a contract and duplicate the already audited path-level gap without operator authority.
B. Freeze an identification-aware interface contract and preregister falsifiers without touching model weights/data. Selected: preserves governance and yields a reviewable next engineering specification.

## Exact resume action

Coordinator/operator: provide the approved observable schema/action catalog and identify the authoritative Devin adapter contract. Then create the minimal schema/provenance/as-of/mask/unknown-mechanism/identification-status adapter against that contract, run actual repository tests on a pinned CPU checkout, and keep all model training paused until positive preflight plus operator/reviewer authorization. ARC-0046 remains a separate unresolved evidence recovery item.
