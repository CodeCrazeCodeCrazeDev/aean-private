# AEAN competitive intelligence benchmark contract

Contract: `aean-nad-benchmark-contract-v1`
Status: synthetic interface tier implemented; controlled-environment and real-evidence tiers incomplete
Qualification status: `NO_QUALIFIED_ARCHITECTURE`

## 1. Purpose and non-claims

This contract separates three evidentiary tiers so a small neural win cannot be laundered into entrepreneurial-intelligence claims:

1. **NAD-S synthetic interface tier** — implementation and mechanism-screening only. Current executable artifact: `scripts/nad_micro_competition.py`, protocol `nad-micro-competition-v1`.
2. **NAD-C controlled-environment tier** — existing economy/AWI/founder simulators under frozen, predeclared endpoints. This tier is not satisfied by NAD-S.
3. **NAD-R real-evidence qualification tier** — licensed, consented, time-safe venture evidence with independent review. It remains blocked by external data/reviewer authorization and is not advanced by this contract.

No synthetic result qualifies an architecture, authorizes spending/messages/deployment, or releases the neural-training suspension.

## 2. Required benchmark dimensions

A complete AEAN architecture evaluation must report each dimension separately; no aggregate intelligence score may hide weak dimensions.

| Dimension | Minimum metric family | Tier |
|---|---|---|
| Economic prediction | per-field error/calibration by horizon | C/R |
| Mechanism inference | detection precision/recall and false-promotion controls | C |
| Business decision quality | paired survival/regret/runway violations versus rules | C/R |
| Entrepreneurial planning | action ordering, stop-rule compliance, deferred decisions | C/R |
| Capital allocation | realized regret and downside under budget constraints | C/R |
| Causal/counterfactual reasoning | paired branch error where identifiable; explicit non-identifiability otherwise | C/R |
| Long-horizon adaptation | post-shift recovery and degradation, not only average return | C/R |
| Uncertainty calibration | Brier/NLL/ECE and selective-risk curves | all |
| Abstention quality | defer rate versus loss avoided; OOD defer reliability | all |
| Efficiency | train/inference CPU time, memory, parameter count | all |

## 3. Competitive fairness requirements

Candidates must receive identical input information, train/validation/test partitions, seeds, training-compute budgets, hyperparameter budgets and evaluation code. Required controls are persistence/zero-mean, ridge/EWMA or the strongest existing statistical baseline, a full-window MLP, and the best previously qualified mechanism where applicable. Validation-only successive halving is required before expensive confirmation. Exact compute mismatches must be disclosed as Pareto comparisons, not hidden.

## 4. Leakage and evidence rules

- Training, validation and test datasets must be frozen before confirmatory experiments, with hashes and provenance recorded.
- Temporal splits require explicit embargo/purge windows; entity-level splitting is required for multi-venture data.
- `known_at`, source ID, acquisition time and evidence basis (`observed`, `reported_by_source`, `inferred`, `simulated`, `counterfactual`, `proxy`, `missing`) are mandatory fields.
- Synthetic fixtures and real venture records must never be mixed in one metric.
- Counterfactual simulator outcomes are diagnostic labels, not observed facts.

## 5. Initial Level-1 architecture portfolio

Implemented in `aean/nad/architectures.py` under the common tensor contract `(batch,time,input_dim) -> prediction/log_variance/latent`:

| Arm | Family | Role |
|---|---|---|
| `flat_mlp` | control | information-matched nonlinear control |
| `compact_transformer` | NAD-A | one-block causal attention prototype |
| `adaptive_recurrent` | NAD-C | GRU plus input-conditioned soft-depth iterative refinement |
| `diagonal_ssm` | NAD-B | bounded diagonal state-space recurrence |
| `structured_residual` | NAD-F | linear structural readout plus learned residual |

These implementations establish NAD-02/NAD-03/NAD-04/NAD-05 at micro scale only. JEPA and neural-symbolic arms remain unimplemented in this tier and must not be inferred from these rows.


## 5.1 Level-1 mathematical sketch and measured parameter counts

Common chassis: for history `x_1:T`, encoder `Eθ` produces latent `z`; after layer normalization, heads emit `ŷ = W_y z + b_y` and `log σ² = W_v z + b_v`. Training minimizes the constant-free heteroscedastic Gaussian negative log likelihood `0.5 * mean(((y-ŷ)^2 exp(-log σ²)) + log σ²)`. At `input_dim=4`, `seq_len=16`, `hidden=32`, `output_dim=1`, measured trainable counts are: `flat_mlp` 3266, `compact_transformer` 9346, `adaptive_recurrent` 8004, `diagonal_ssm` 450, `structured_residual` 3784.

- `flat_mlp`: `z = MLP(vec(x_1:T))`; the information-matched nonlinear control.
- `compact_transformer`: causal attention uses `Attention(q_t,K_1:t,V_1:t)` under an upper-triangular mask, followed by residual MLP; the final token state is read out.
- `adaptive_recurrent`: GRU state `h` and context `c=mean_t(o_t)`; bounded refinement computes `h_i=(1-g_i)h_{i-1}+g_i tanh(W[h_{i-1};c])`; input-conditioned weights `softmax(W_d c)` form a differentiable soft-depth mixture over refined states. This is not early halting or a compute-saving proof.
- `diagonal_ssm`: stable diagonal recurrence `h_t=a_t h_{t-1}+(1-a_t)u_t`, where `a_t=sigmoid(W_a x_t)` and `u_t=tanh(W_u x_t)`. It is only a bounded selective-memory proxy, not a full Mamba implementation.
- `structured_residual`: prediction `ŷ = W_b x_T + s r(z)` with explicit linear last-state readout, GRU residual `r(z)` and learned positive-initialized scale `s=0.1`; neural capacity is reserved for unexplained nonlinear dynamics.

These equations define micro-prototypes only. They do not establish mechanism superiority, economic/financial relevance, calibrated real-world uncertainty or qualification.

## 6. Acceptance and rejection rules

A candidate advances from NAD-S only if it:

1. trains reproducibly through the common interface across preregistered seeds;
2. beats simple baselines on validation in the mechanism cell for which it was designed;
3. preserves finite outputs and acceptable CPU/memory cost;
4. does not win only on the noise-control cell;
5. is then re-registered for NAD-C with a frozen endpoint, negative controls and failure criteria.

If no candidate satisfies those rules, report `NO_QUALIFIED_ARCHITECTURE`; do not retune the same failure without a new mechanistic justification.

## 7. Registry mapping

Existing registries remain authoritative; duplicate registries are not created merely to match external naming:

- Research state: `NEURAL_ARCHITECTURE_RESEARCH/RESEARCH_FRONTIER.json`
- Research taste: `NEURAL_ARCHITECTURE_RESEARCH/RESEARCH_TASTE_JOURNAL.md`
- Hypotheses: `NEURAL_ARCHITECTURE_RESEARCH/HYPOTHESIS_REGISTRY.json`
- Architectures: `NEURAL_ARCHITECTURE_RESEARCH/ARCHITECTURE_CANDIDATE_REGISTRY.json`
- Experiments: `NEURAL_ARCHITECTURE_RESEARCH/EXPERIMENT_MANIFEST.json`
- Decisions: `NEURAL_ARCHITECTURE_RESEARCH/RESEARCH_DECISION_LOG.jsonl`
- Failures: `NEURAL_ARCHITECTURE_RESEARCH/FAILED_HYPOTHESES.json`

## 8. Current blocking conditions for NAD-R

Real-evidence neural training remains blocked until dataset licensing/consent, independent review, time-safe provenance and operator authorization gates documented in `FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json` pass. This benchmark contract is preparation infrastructure, not authorization.
