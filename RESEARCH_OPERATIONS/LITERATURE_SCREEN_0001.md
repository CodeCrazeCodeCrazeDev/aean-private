# Literature screen 0001 — architecture and economic world models

Date: 2026-12-16
Status: DESK REVIEW ONLY; no implementation, training or qualification.
Research base: NAD checkpoint 847562c927f82dcc7d6105e3490226602a2a6bdb.
Budget: $0.

## Executive finding

The most defensible direction is not a larger generic Transformer. The literature supports investigating structured state estimation, factored memory, explicit innovation/residual channels and multi-horizon forecasting. It does not establish that any of these methods will outperform persistence, EWMA, ridge or the existing accounting constructors on AEAN's actual economic endpoints.

Two research hypotheses should be kept distinct:

- **Architecture A — Factored Probabilistic Economic State Space (FPESS):** typed entity/state factors, graph-structured interactions, a probabilistic transition model, explicit observation/noise model and innovation-based state correction. Causal/intervention modules must remain separate and require identification assumptions.
- **Architecture B — Dual-State Residual-Memory Dynamics (DSRMD):** a compact recurrent encoder with separate primary-dynamics and residual-memory states, a direct multi-horizon decoder, and calibrated predictive distributions. It must be challenged by linear and structured statistical baselines before any neural claim.

These are desk-derived hypotheses, not approved or trained candidates. Candidate A/B in the existing registry must not be silently renamed or replaced; any future candidate registration requires an explicit review and immutable new IDs.

## Paper 1 — FACTS: A Factored State-Space Framework for World Modelling

Li Nanbo, Firas Laakom, Yucheng Xu, Wenyi Wang, Jürgen Schmidhuber. ICLR 2025.
- Conference page: https://proceedings.iclr.cc/paper_files/paper/2025/hash/ac58b418745b3e5f10c80110c963969f-Abstract-Conference.html
- OpenReview PDF: https://openreview.net/attachment?id=dmCGjPFVhF&name=pdf

Reported idea: graph-structured memory with learned routing and selective state-space propagation, targeting spatial-temporal dependencies and permutation-invariant memory representations.

AEAN relevance:
- The factored-memory idea maps to entities, ventures, suppliers, customers, products, markets and their relationships.
- It may offer a more natural representation than flattening every entity and event into one sequence.
- The graph/factor structure gives a principled place to represent local state and cross-entity coupling separately.

Risks and falsifiers:
- Permutation invariance is only correct for exchangeable entities; time, role, causal order and identity must not be erased.
- Learned routing over sparse or poorly identified relationships can overfit.
- The paper's reported benchmark results do not establish economic causal validity or performance on AEAN data.
- Test whether a simple graph/state-space constructor and factor model match the learned graph memory before considering neural complexity.

Disposition: HIGH-RELEVANCE DESIGN INPUT; not a direct implementation mandate.

## Paper 2 — KOSS: Kalman-Optimal Selective State Spaces for Long-Term Sequence Modeling

Lei Wang, Xin Tan, Mingwei Wang, Ying Zhang. Information Sciences 745 (2026), 123421.
- DOI: https://doi.org/10.1016/j.ins.2026.123421
- arXiv preprint: https://arxiv.org/abs/2512.16723

Reported idea: state selection is formulated around latent uncertainty minimization, using an innovation-modulated Kalman gain that depends on both current input and latent context. The paper reports selective-copying and long-horizon forecasting results.

AEAN relevance:
- An explicit uncertainty/innovation channel could help separate surprising observations from ordinary state evolution.
- It gives a principled alternative to arbitrary learned gates.
- It may be useful in the economic state estimator, especially when observations are noisy, delayed or irregular.

Risks and falsifiers:
- A Kalman gain is optimal only under its modeling assumptions; nonlinear, non-Gaussian, regime-switching economic data may violate them.
- Spectral differentiation and segment-wise parallel scan may add complexity with no value on a short CPU workload.
- Benchmark improvements in the paper are not evidence of causal effects or decision value.
- Compare against a conventional Kalman filter, local-level/state-space models, EWMA and learned-input-only gates.

Disposition: HIGH-RELEVANCE MECHANISM HYPOTHESIS; test the simple Kalman/innovation control before implementing neural KOSS.

## Paper 3 — StateFlow: Dual-State Recurrent Modeling for Long-Horizon Time Series Forecasting

Haroon Gharwi, Yue Dai, Kai Shu. arXiv:2607.00197 (30 June 2026).
- Paper: https://arxiv.org/abs/2607.00197

Reported idea: a recurrent backbone maintains a primary hidden-state trajectory and a distinct residual-memory trajectory driven by one-step prediction errors. A chunk-based decoder maps these two trajectories directly to future horizons. The paper describes a two-stage training procedure.

AEAN relevance:
- It directly motivates separating baseline dynamics from structured forecast residuals.
- It could be an economical recurrent alternative to attention for multistep economic forecasting.
- It is a concrete architecture family to compare against compact GRU/SSM and structured predictors if an identifiable multistep residual bottleneck emerges.

Risks and falsifiers:
- The paper's two-stage procedure requires training, which is not authorized for AEAN now.
- Residual memory can simply memorize noise or leakage if residuals are not strictly out-of-sample.
- Channel-independent modeling may miss cross-entity spillovers and market-network interactions.
- AEAN's existing continuous-cash screen found no cheap one-step sequence-memory headroom. StateFlow is not permission to reopen that endpoint; a genuinely distinct, predeclared multistep endpoint is required.
- Compare against direct multi-horizon ridge, VAR/state-space, accounting constructors and persistence.

Disposition: MEDIUM-HIGH RELEVANCE; conditional future challenger only after endpoint identifiability.

## Paper 4 — Causal Models for Longitudinal and Panel Data: A Survey

Dmitry Arkhangelsky and Guido Imbens. The Econometrics Journal 27(3), 2024, C1–C61.
- DOI: https://doi.org/10.1093/ectj/utae014
- Article: https://academic.oup.com/ectj/article/27/3/C1/7701402

Reported scope: causal estimation with longitudinal/panel data, treatment-effect heterogeneity, few treated units, assignment structures, difference-in-differences, factor models and synthetic controls.

AEAN relevance:
- The economic world model must distinguish observational transition prediction from intervention effects.
- Entity and time structure, treatment assignment, pre-action covariates and treatment-effect heterogeneity are core data requirements.
- The paper supports an econometric identification layer outside the neural predictor.

Risks and falsifiers:
- Neural counterfactual generation cannot repair absent treatment assignment or untestable confounding assumptions.
- Few treated units and heterogeneous effects can make high-dimensional neural models less identifiable, not more.
- A forecasting model's accuracy must never be presented as causal identification.

Disposition: FOUNDATIONAL FOR CAUSAL GOVERNANCE; not a neural architecture recipe.

## Paper 5 — Forecasting with Panel Data: Estimation Uncertainty versus Parameter Heterogeneity

M. Hashem Pesaran, Andreas Pick, Allan Timmermann. Quantitative Economics (2026).
- DOI: https://doi.org/10.3982/QE2589

Relevance: this work explicitly addresses the distinction between parameter heterogeneity and estimation uncertainty in panel forecasting. That distinction is directly relevant to AEAN's multi-entity economic world model: a model must not confuse genuine entity-specific dynamics with uncertainty caused by limited observations.

Disposition: RELEVANT ECONOMETRIC BASELINE; full-text review required before any detailed implementation claim.

## Proposed architecture synthesis (hypotheses only)

### A. FPESS — Factored Probabilistic Economic State Space

Observation layer:
- Timestamped, provenance-bound entity observations with observed/estimated/predicted status.
- Explicit missingness, reporting delay, censoring and measurement uncertainty.

State layer:
- Per-entity latent state plus a sparse typed interaction graph.
- Deterministic accounting identities and known constraints remain explicit, not learned.
- Separate global, sector, entity and relationship state factors.

Transition layer:
- Simple state-space transition as mandatory baseline.
- Optional nonlinear residual transition only when a held-out residual bottleneck is demonstrated.
- Innovation/uncertainty correction inspired by Kalman filtering; do not assume Gaussianity without diagnostics.

Inference/output:
- Predictive distribution, calibrated uncertainty, missingness and data-quality flags.
- Forecast, causal effect and decision-value outputs are separate types.

Falsifier:
- If factorized linear/state-space models and accounting constructors match neural predictions or decision rankings within uncertainty, reject the neural state-transition component.

### B. DSRMD — Dual-State Residual-Memory Dynamics

Encoder:
- Small recurrent primary state for trend/regime/level dynamics.
- Separate residual-memory state updated from strictly out-of-sample one-step innovations.
- Explicit time-gap and missing-observation handling.

Decoder:
- Direct multi-horizon decoder, not recursive rollout alone.
- Horizon-specific uncertainty and quantile/distribution outputs.
- Cross-entity coupling only through an explicit sparse mechanism, not implicit flattening.

Controls:
- Persistence, EWMA, ridge/lag features, VAR/state-space, accounting constructors, GRU, SSM and a small MLP.
- Equal data, split and resource budgets; disclose per-arm compute.

Falsifier:
- If residual memory does not beat the best simple control on a frozen identifiable multihorizon endpoint across fresh seeds and shifts, reject it.

## Research decision

Do not implement either synthesis yet. First:
1. Review the full methods/appendices and code for FACTS, KOSS and StateFlow.
2. Map each mechanism to existing AEAN modules and identify duplication.
3. Define a prospective economic multihorizon endpoint with a clear estimand and identifiability argument; if none is possible with permitted evidence, stop.
4. Freeze contracts and independent review before any experiment.
5. Keep training suspended until separate authorization.

Current status remains `NO_QUALIFIED_ARCHITECTURE`, `BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`, training `SUSPENDED`.
